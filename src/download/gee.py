"""Satellite image download via Google Earth Engine, using CoastSat."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from src.config import PipelineConfig, load_aoi_polygon

log = logging.getLogger(__name__)

_SAT_MAP = {
    "landsat": ["L5", "L7", "L8", "L9"],
    "sentinel2": ["S2"],
}

# CoastSat writes image data to these subdirs; meta/ holds .txt files and is kept intact.
_DATA_SUBDIRS = ("ms", "swir", "mask")


def _site_name(cfg: PipelineConfig) -> str:
    return Path(cfg.aoi.geojson).stem.replace("_coast", "")


def build_coastsat_inputs(cfg: PipelineConfig, base_dir: Path) -> dict[str, Any]:
    """Builds the `inputs` dict consumed by `coastsat.SDS_download.retrieve_images`."""
    polygon = load_aoi_polygon(cfg, base_dir)
    sitename = _site_name(cfg)

    sat_list: list[str] = []
    for name in cfg.sensors:
        sat_list.extend(_SAT_MAP.get(name, []))

    inputs: dict = {
        "polygon": [polygon],
        "dates": [cfg.period.start, cfg.period.end],
        "sat_list": sat_list,
        "sitename": sitename,
        "filepath": str(base_dir / cfg.output_dir / "raw"),
        "landsat_collection": "C02",
    }
    if cfg.raw.get("download", {}).get("force_redownload", False):
        inputs["force_redownload"] = True
    return inputs


def build_coastsat_settings(cfg: PipelineConfig) -> dict[str, Any]:
    """CoastSat pipeline settings (cloud threshold, EPSG, etc.)."""
    max_cloud = max(
        (s.max_cloud_pct for s in cfg.sensors.values()), default=20
    ) / 100.0
    epsg_out = int(cfg.aoi.output_crs.replace("EPSG:", ""))
    return {
        "cloud_thresh": max_cloud,
        "dist_clouds": 300,
        "output_epsg": epsg_out,
        "check_detection": False,
        "adjust_detection": False,
        "save_figure": True,
        "min_beach_area": 4500,
        "min_length_sl": cfg.extraction.get("min_length_m", 200),
        "cloud_mask_issue": False,
        "sand_color": "default",
        "pan_off": not cfg.preprocess.get("pansharpening_L8_L9", True),
    }


# Cloud-mask source per collection: dispatcher for _get_aoi_bad_dates.
# Each entry returns an ee.Image where pixel value = 1 if cloud/cirrus, 0 otherwise.
def _s2_cloud_mask(img):
    """QA60 (Sentinel-2): bit 10 = opaque cloud, bit 11 = cirrus."""
    import ee
    qa = img.select("QA60")
    return qa.bitwiseAnd(1 << 10).Or(qa.bitwiseAnd(1 << 11)).unmask(0)


def _landsat_c2_cloud_mask(img):
    """QA_PIXEL (Landsat Collection 2 L2): bits 1=dilated, 2=cirrus, 3=cloud, 4=shadow."""
    import ee
    qa = img.select("QA_PIXEL")
    return (
        qa.bitwiseAnd(1 << 1)        # dilated cloud
        .Or(qa.bitwiseAnd(1 << 2))   # cirrus (L8/L9)
        .Or(qa.bitwiseAnd(1 << 3))   # cloud
        .Or(qa.bitwiseAnd(1 << 4))   # cloud shadow
        .unmask(0)
    )


# (collection_id, scale_m, mask_fn, label)
_CLOUD_COLLECTIONS = [
    ("COPERNICUS/S2_SR_HARMONIZED", 60, _s2_cloud_mask,        "S2"),
    ("LANDSAT/LT05/C02/T1_L2",      30, _landsat_c2_cloud_mask, "L5"),
    ("LANDSAT/LE07/C02/T1_L2",      30, _landsat_c2_cloud_mask, "L7"),
    ("LANDSAT/LC08/C02/T1_L2",      30, _landsat_c2_cloud_mask, "L8"),
    ("LANDSAT/LC09/C02/T1_L2",      30, _landsat_c2_cloud_mask, "L9"),
]


def _cloud_per_date_for_collection(
    collection_id: str,
    aoi_geom,
    scale_m: int,
    mask_fn,
    date_start: str,
    date_end: str,
    label: str,
) -> dict[str, float]:
    """Run AOI cloud-fraction analysis on one EE collection.

    Returns {date: aoi_cloud_pct} for every scene; the temporal-sampling filter
    is applied downstream so we can pick the cleanest scene per period.
    """
    import ee

    col = (
        ee.ImageCollection(collection_id)
        .filterDate(date_start, date_end)
        .filterBounds(aoi_geom)
    )

    def aoi_cloud_frac(img):
        cloud = mask_fn(img).rename("cloud")
        stats = cloud.reduceRegion(
            reducer=ee.Reducer.mean(),
            geometry=aoi_geom,
            scale=scale_m,
            maxPixels=1e7,
            bestEffort=True,
        )
        frac = ee.Number(stats.get("cloud")).multiply(100)
        date_str = ee.Date(img.get("system:time_start")).format("YYYY-MM-dd")
        return img.set("aoi_cloud_pct", frac).set("date_str", date_str)

    with_frac = col.map(aoi_cloud_frac)
    dates: list[str]   = with_frac.aggregate_array("date_str").getInfo() or []
    fracs: list[float] = with_frac.aggregate_array("aoi_cloud_pct").getInfo() or []
    log.info("AOI cloud scan [%s]: %d scenes evaluated", label, len(dates))
    # Same date may appear multiple times (overlapping orbits/tiles); keep min
    out: dict[str, float] = {}
    for d, f in zip(dates, fracs):
        if d not in out or f < out[d]:
            out[d] = f
    return out


def _bucket_key(date_str: str, sampling: str) -> str:
    """Return the period bucket key for a given date & sampling cadence.

    Supported sampling: 'daily' | 'weekly' | 'monthly' | 'seasonal' | 'yearly' | 'all'.
    'all' disables temporal sampling (every valid date is kept).
    """
    from datetime import date as _date
    y_s, m_s, d_s = date_str.split("-")
    y, m, d = int(y_s), int(m_s), int(d_s)
    s = sampling.lower()
    if s in ("all", "none"):
        return date_str  # caller short-circuits before calling
    if s == "daily":
        return date_str
    if s == "weekly":
        iso = _date(y, m, d).isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    if s == "monthly":
        return f"{y:04d}-{m:02d}"
    if s == "seasonal":
        season = (m - 1) // 3 + 1     # 1=DJF/Q1, 2=MAM, 3=JJA, 4=SON
        return f"{y:04d}-Q{season}"
    if s == "yearly":
        return f"{y:04d}"
    raise ValueError(
        f"Unknown sampling '{sampling}'. "
        "Use one of: daily, weekly, monthly, seasonal, yearly, all."
    )


def _select_dates(
    cloud_per_date: dict[str, float],
    max_cloud_pct: float,
    sampling: str,
    label: str,
) -> set[str]:
    """Pick which dates to keep: pass cloud threshold + best per sampling bucket."""
    # 1. cloud threshold
    valid = {d: c for d, c in cloud_per_date.items() if c <= max_cloud_pct}
    if sampling.lower() in ("all", "none", "daily"):
        log.info("  [%s] %d/%d pass threshold (sampling=%s, no bucketing)",
                 label, len(valid), len(cloud_per_date), sampling)
        return set(valid)

    # 2. group by bucket; keep the date with min cloud_pct per bucket
    from collections import defaultdict
    buckets: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for d, c in valid.items():
        buckets[_bucket_key(d, sampling)].append((d, c))
    keep: set[str] = set()
    for items in buckets.values():
        best = min(items, key=lambda x: x[1])
        keep.add(best[0])
    log.info(
        "  [%s] %d/%d pass threshold; %d buckets (sampling=%s) → keep %d scenes",
        label, len(valid), len(cloud_per_date), len(buckets), sampling, len(keep),
    )
    return keep


# Map our sat_list codes back to the YAML sensor key (for sampling lookup).
_SENSOR_KEY = {
    "S2": "sentinel2",
    "L5": "landsat", "L7": "landsat", "L8": "landsat", "L9": "landsat",
}


def _get_aoi_bad_dates(
    polygon: list,
    date_start: str,
    date_end: str,
    max_cloud_pct: float,
    sensor_codes: list[str] | None,
    sampling_per_sensor: dict[str, str] | None = None,
) -> set[str]:
    """Return dates to DISCARD: those failing the cloud threshold OR not the
    cleanest scene of their sampling bucket (yearly/monthly/weekly/daily).

    sensor_codes filters which collections to check (e.g. ["S2"]).
    sampling_per_sensor maps YAML sensor key → cadence string. Defaults to "monthly".
    """
    import ee

    aoi_geom = ee.Geometry.Polygon([polygon])
    sampling_per_sensor = sampling_per_sensor or {}
    all_bad: set[str] = set()

    for coll_id, scale, mask_fn, label in _CLOUD_COLLECTIONS:
        if sensor_codes and label not in sensor_codes:
            continue
        try:
            cloud_dict = _cloud_per_date_for_collection(
                coll_id, aoi_geom, scale, mask_fn,
                date_start, date_end, label,
            )
            sensor_key = _SENSOR_KEY.get(label, "")
            sampling = sampling_per_sensor.get(sensor_key, "monthly")
            keep = _select_dates(cloud_dict, max_cloud_pct, sampling, label)
            all_bad |= (set(cloud_dict) - keep)
        except Exception as e:                                           # noqa: BLE001
            log.warning("Cloud filter failed for %s (%s): %s", label, coll_id, e)
    return all_bad


def _remove_cloud_contaminated(
    raw_dir: Path,
    site: str,
    sensor: str,
    bad_dates: set[str],
) -> int:
    """Delete image .tif files for cloud-contaminated dates; leave meta .txt files intact.

    CoastSat uses the meta .txt files to determine which scenes are already downloaded.
    Keeping them prevents re-downloading the same bad scenes on subsequent runs.
    """
    site_dir = raw_dir / site / sensor
    removed = 0
    for subdir in _DATA_SUBDIRS:
        data_dir = site_dir / subdir
        if not data_dir.exists():
            continue
        for f in sorted(data_dir.glob("*.tif")):
            date_prefix = "-".join(f.stem.split("-")[:3])  # YYYY-MM-DD
            if date_prefix in bad_dates:
                f.unlink()
                removed += 1
                log.debug("Removed cloud-contaminated file: %s", f.name)
    return removed


def download(cfg: PipelineConfig, base_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    """Runs the download. With `dry_run=True` only shows what would be requested from GEE."""
    inputs = build_coastsat_inputs(cfg, base_dir)
    settings = build_coastsat_settings(cfg)

    if dry_run:
        return {"inputs": inputs, "settings": settings, "downloaded": 0}

    try:
        from coastsat import SDS_download  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "CoastSat is not installed. See docs/install.md"
        ) from e

    import ee
    if not cfg.gee_project:
        raise ValueError(
            "gee_project not configured. "
            "Set it in the YAML (gee_project: 'my-project') "
            "or via the GEE_PROJECT environment variable."
        )
    ee.Initialize(project=cfg.gee_project)

    # Pre-identify cloud-contaminated dates over the AOI before downloading.
    # This step queries GEE (fast, no data transfer) to flag scenes where cloud
    # fraction over the specific AOI exceeds the threshold — even if the full tile
    # appears clean in the scene-level metadata used by CoastSat's own filter.
    aoi_cloud_filter = cfg.raw.get("download", {}).get("aoi_cloud_filter", False)
    bad_dates: set[str] = set()
    if aoi_cloud_filter:
        # Use the STRICTEST threshold across configured sensors (conservative).
        max_cloud_pct = min(
            (s.max_cloud_pct for s in cfg.sensors.values()), default=20
        )
        # Restrict cloud-filter collections to the sensors actually requested.
        active_codes = inputs["sat_list"]
        # Per-sensor temporal sampling cadence (yearly/monthly/weekly/daily/seasonal/all).
        sampling_per_sensor = {
            name: getattr(s, "sampling", "monthly")
            for name, s in cfg.sensors.items()
        }
        log.info("AOI cloud filter — threshold ≤ %.0f%% — sensors: %s — sampling: %s",
                 max_cloud_pct, active_codes, sampling_per_sensor)
        bad_dates = _get_aoi_bad_dates(
            inputs["polygon"][0], cfg.period.start, cfg.period.end,
            max_cloud_pct, sensor_codes=active_codes,
            sampling_per_sensor=sampling_per_sensor,
        )

    metadata = SDS_download.retrieve_images(inputs)

    # Post-download cleanup: remove image files for cloud-contaminated dates.
    # Meta .txt files are kept so CoastSat skips those dates on subsequent runs.
    if bad_dates:
        raw_dir = Path(inputs["filepath"])
        site = inputs["sitename"]
        for sensor_code in inputs["sat_list"]:
            removed = _remove_cloud_contaminated(raw_dir, site, sensor_code, bad_dates)
            if removed:
                log.info(
                    "%s/%s: removed %d cloud-contaminated files (meta kept for skip-on-rerun)",
                    site, sensor_code, removed,
                )

    return {"inputs": inputs, "settings": settings, "metadata": metadata}
