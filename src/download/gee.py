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


def _get_aoi_bad_dates(
    polygon: list,
    date_start: str,
    date_end: str,
    max_cloud_pct: float,
) -> set[str]:
    """Return dates (YYYY-MM-DD) where cloud cover OVER THE AOI exceeds the threshold.

    CoastSat's built-in filter uses the whole-tile CLOUDY_PIXEL_PERCENTAGE metadata,
    which can be 2% globally while 100% of the small AOI is under cloud.
    This function computes cloud fraction using QA60 restricted to the AOI geometry.
    """
    import ee

    aoi = ee.Geometry.Polygon([polygon])
    col = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterDate(date_start, date_end)
        .filterBounds(aoi)
    )

    def aoi_cloud_frac(img):
        qa60 = img.select("QA60")
        # Bit 10 = opaque cloud, bit 11 = cirrus cloud; unmask to 0 avoids null propagation.
        cloud = (
            qa60.bitwiseAnd(1 << 10).Or(qa60.bitwiseAnd(1 << 11))
            .unmask(0)
            .rename("cloud")
        )
        stats = cloud.reduceRegion(
            reducer=ee.Reducer.mean(),
            geometry=aoi,
            scale=60,
            maxPixels=1e7,
            bestEffort=True,
        )
        frac = ee.Number(stats.get("cloud")).multiply(100)
        date_str = ee.Date(img.get("system:time_start")).format("YYYY-MM-dd")
        return img.set("aoi_cloud_pct", frac).set("date_str", date_str)

    with_frac = col.map(aoi_cloud_frac)
    bad = with_frac.filter(ee.Filter.gt("aoi_cloud_pct", max_cloud_pct))
    bad_dates: list[str] = bad.aggregate_array("date_str").getInfo() or []
    log.info(
        "AOI cloud pre-filter: %d/%d scenes flagged (threshold=%.0f%%)",
        len(bad_dates),
        col.size().getInfo(),
        max_cloud_pct,
    )
    return set(bad_dates)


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
        # A scene rejected at the lowest threshold would also be rejected at
        # any laxer one, so this avoids letting cloudy scenes through when
        # multiple sensors with different cloud limits coexist.
        max_cloud_pct = min(
            (s.max_cloud_pct for s in cfg.sensors.values()), default=20
        )
        log.info("AOI cloud filter enabled — strictest threshold = %.0f%%", max_cloud_pct)
        bad_dates = _get_aoi_bad_dates(
            inputs["polygon"][0], cfg.period.start, cfg.period.end, max_cloud_pct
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
