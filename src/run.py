"""Pipeline entry point.

Usage:
    python -m src.run --config config/pipeline.yaml
    python -m src.run --config config/pipeline.yaml --stage preprocess
    python -m src.run --config config/pipeline.yaml --dry-run
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_bounds

from src.config import PipelineConfig, load_config
from src.download.gee import download
from src.preprocess import filter_scenes, prepare_scene
from src.preprocess.cloud_mask import select_best_per_month
from src.shoreline import extract_shoreline
from src.superres import upsample_scenes
from src.tides import correct_shorelines
from src.changes import calculate_changes
from src.comparison import compare_indices
from src.validation import validate
from src.forecast import run_forecast

log = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)

# ── sensor / site helpers ─────────────────────────────────────────────────────

_SENSOR_CODES = {
    "sentinel2": ["S2"],
    "landsat":   ["L5", "L7", "L8", "L9"],   # bundled in pipeline.yaml
    "landsat5":  ["L5"],
    "landsat7":  ["L7"],
    "landsat8":  ["L8"],
    "landsat9":  ["L9"],
}


def _sensor_codes(name: str) -> list[str]:
    """Return the on-disk sensor code(s) for a YAML sensor name.

    The YAML key 'landsat' bundles L5/L7/L8/L9 into a single config block;
    this helper expands it back to the individual subdirectories CoastSat
    writes during download.
    """
    return list(_SENSOR_CODES.get(name, [name.upper()]))


def _sensor_code(name: str) -> str:
    """Back-compat: first code only. Prefer _sensor_codes() in new code."""
    codes = _sensor_codes(name)
    return codes[0] if codes else name.upper()


def _site_name(cfg: PipelineConfig) -> str:
    return Path(cfg.aoi.geojson).stem.replace("_coast", "")


def _sensor_code_from_stem(stem: str) -> str | None:
    """Extracts the on-disk sensor code (L5|L7|L8|L9|S2) from a CoastSat stem.

    Stems follow 'YYYY-MM-DD-HH-MM-SS_{SENSOR}_{tile}_{site}', e.g.
    '2013-04-13-13-41-27_L8_224087_necochea' → 'L8'.
    """
    parts = stem.split("_")
    return parts[1] if len(parts) > 1 else None


def _resolution_for_sensor(cfg: PipelineConfig, code: str | None) -> float | None:
    """Returns the configured resolution_m for an on-disk sensor code.

    Reverse-lookup of _sensor_codes(): finds which cfg.sensors[*] block
    declares this code and returns its resolution_m. Returns None if the
    code can't be matched (caller should fall back with a warning).
    """
    if code is None:
        return None
    for sensor_name, sensor_cfg in cfg.sensors.items():
        if code in _sensor_codes(sensor_name):
            return float(sensor_cfg.resolution_m)
    return None


# ── disk I/O helpers ──────────────────────────────────────────────────────────

def _save_scene(scene: dict, out_dir: Path, stem: str) -> None:
    """Saves preprocessed array, cloud mask, and metadata to out_dir/{stem}_*."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data      = scene["array"]
    cloud     = scene["cloud_mask"].astype(np.uint8)
    transform = scene["transform"]
    crs       = scene["crs"]
    bands, h, w = data.shape

    with rasterio.open(
        out_dir / f"{stem}_ms.tif", "w",
        driver="GTiff", height=h, width=w, count=bands,
        dtype=data.dtype, crs=crs, transform=transform,
    ) as dst:
        dst.write(data)

    with rasterio.open(
        out_dir / f"{stem}_cloud.tif", "w",
        driver="GTiff", height=h, width=w, count=1,
        dtype="uint8", crs=crs, transform=transform,
    ) as dst:
        dst.write(cloud[np.newaxis])

    meta_path = out_dir / f"{stem}_meta.json"
    meta_path.write_text(json.dumps(scene["metadata"], indent=2), encoding="utf-8")


def _load_scene(ms_path: Path) -> dict:
    """Loads preprocessed scene dict from {stem}_ms.tif + {stem}_cloud.tif."""
    stem        = ms_path.stem.replace("_ms", "")
    cloud_path  = ms_path.parent / f"{stem}_cloud.tif"

    with rasterio.open(ms_path) as src:
        data      = src.read()
        transform = src.transform
        crs       = str(src.crs)

    if cloud_path.exists():
        with rasterio.open(cloud_path) as src:
            cloud_mask = src.read(1).astype(bool)
    else:
        cloud_mask = np.zeros(data.shape[1:], dtype=bool)

    return {"array": data, "cloud_mask": cloud_mask, "transform": transform, "crs": crs}


def _date_from_stem(stem: str) -> str:
    """Extracts YYYY-MM-DD from CoastSat stems like '2022-01-05-13-53-18_S2_21HUT_necochea'."""
    return stem[:10]


# ── stage: download ───────────────────────────────────────────────────────────

def _stage_download(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: download ──")
    res = download(cfg, base_dir, dry_run=dry_run)
    if dry_run:
        log.info("download plan:\n%s", json.dumps(res, indent=2, default=str))
    else:
        n = len(res.get("metadata", {}))
        log.info("downloaded %d images/folders", n)


# ── stage: preprocess ─────────────────────────────────────────────────────────

def _stage_preprocess(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: preprocess ──")
    data_dir = base_dir / cfg.output_dir
    raw_dir  = data_dir / "raw"
    qa_dir   = data_dir / "qa"
    out_dir  = data_dir / "processed" / "preprocessed"
    site     = _site_name(cfg)

    total_valid = total_rejected = 0

    for sensor_name, sensor_cfg in cfg.sensors.items():
        for code in _sensor_codes(sensor_name):
            max_cc = float(sensor_cfg.max_cloud_pct)

            log.info("cloud filter: %s/%s  threshold=%.0f%%", site, code, max_cc)
            valid, rejected = filter_scenes(
                raw_dir=raw_dir, site=site, sensor=code,
                max_cc=max_cc, qa_dir=qa_dir,
            )
            total_valid    += len(valid)
            total_rejected += len(rejected)
            log.info("[%s] %d valid, %d rejected", code, len(valid), len(rejected))

            if sensor_cfg.sampling == "monthly":
                qa_csv = qa_dir / "valid_scenes.csv"
                valid  = select_best_per_month(valid, qa_csv)

            if dry_run or not valid:
                continue

            # Use chronologically first scene as coregistration reference
            valid_sorted   = sorted(valid)
            reference_path = valid_sorted[0] if cfg.preprocess.get("coregistration") else None

            for ms_path in valid_sorted:
                stem = ms_path.stem.replace("_ms", "")
                out_ms = out_dir / f"{stem}_ms.tif"
                if out_ms.exists():
                    log.info("skip %s (already preprocessed)", stem)
                    continue

                log.info("prepare_scene: %s", stem)
                scene = prepare_scene(
                    ms_path, cfg,
                    reference_path=reference_path if ms_path != reference_path else None,
                    source_sensor=code,
                    target_sensor="S2",
                )
                _save_scene(scene, out_dir, stem)

    log.info("preprocess done: %d valid, %d rejected", total_valid, total_rejected)


# ── stage: superres ───────────────────────────────────────────────────────────

def _stage_superres(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: superres ──")
    sr_cfg = cfg.superresolution
    if not sr_cfg.get("enabled", False):
        log.info("superresolution disabled in config — nothing to do.")
        return

    data_dir = base_dir / cfg.output_dir
    pre_dir = data_dir / "processed" / "preprocessed"
    out_dir = data_dir / "processed" / "superres"
    model   = sr_cfg.get("model", "bicubic")
    factor  = int(sr_cfg.get("factor", 4))

    ms_files = sorted(pre_dir.glob("*_ms.tif"))
    log.info(
        "superres: model=%s  factor=%d×  scenes=%d  %s → %s",
        model, factor, len(ms_files), pre_dir, out_dir,
    )

    if dry_run:
        log.info("dry-run: would upsample %d scenes with model=%s", len(ms_files), model)
        return

    n = upsample_scenes(pre_dir, out_dir, cfg)
    log.info("superres stage done: %d scenes written to %s", n, out_dir)


# ── stage: shoreline ──────────────────────────────────────────────────────────

def _stage_shoreline(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: shoreline ──")
    data_dir   = base_dir / cfg.output_dir
    sr_enabled = cfg.superresolution.get("enabled", False)
    if sr_enabled:
        pre_dir = data_dir / "processed" / "superres"
        out_dir = data_dir / "processed" / "shorelines_sr"
        log.info("superresolution enabled — reading from %s, writing to %s", pre_dir, out_dir)
    else:
        pre_dir = data_dir / "processed" / "preprocessed"
        out_dir = data_dir / "processed" / "shorelines"
    indices  = cfg.indices.get("compute", [cfg.indices.get("primary", "mndwi")])

    ms_files = sorted(pre_dir.glob("*_ms.tif"))
    if not ms_files:
        log.warning("No preprocessed scenes found in %s — run preprocess first.", pre_dir)
        return

    log.info("extracting shorelines: %d scenes × %d indices %s", len(ms_files), len(indices), indices)

    for ms_path in ms_files:
        stem  = ms_path.stem.replace("_ms", "")
        scene = None                                  # load once, reuse for all indices

        sensor_code = _sensor_code_from_stem(stem)
        resolution_m = _resolution_for_sensor(cfg, sensor_code)
        if resolution_m is None:
            log.warning(
                "%s: could not resolve sensor code from stem — extract_shoreline "
                "will fall back to the first cfg.sensors entry (see P2-2)", stem,
            )

        for index in indices:
            out_path = out_dir / f"{stem}_{index}.geojson"
            if out_path.exists():
                continue

            if dry_run:
                log.info("dry-run: would extract %s [%s]", stem, index)
                continue

            if scene is None:
                scene = _load_scene(ms_path)
                log.debug("%s — %d bands loaded", ms_path.name, scene["array"].shape[0])

            try:
                gdf = extract_shoreline(scene, index, cfg, resolution_m=resolution_m)
            except Exception as exc:
                log.warning("%s [%s]: extraction failed — %s", stem, index, exc)
                continue

            if gdf.empty:
                log.warning("%s [%s]: no shoreline extracted", stem, index)
                continue

            out_path.parent.mkdir(parents=True, exist_ok=True)
            gdf.to_file(out_path, driver="GeoJSON")

        if scene is not None:
            log.info("extracted %s — indices: %s", stem, indices)

    log.info("shoreline stage done")


# ── stage: tide ───────────────────────────────────────────────────────────────

def _stage_tide(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: tide ──")
    tide_cfg = cfg.tide
    if not tide_cfg.get("enable", False):
        log.info("tide correction disabled in config — nothing to do.")
        return

    data_dir = base_dir / cfg.output_dir
    sl_dir  = data_dir / "processed" / "shorelines"
    out_dir = data_dir / "processed" / "shorelines_corrected"
    indices = cfg.indices.get("compute", [cfg.indices.get("primary", "mndwi")])

    geojsons = sorted(sl_dir.glob("*.geojson"))
    if not geojsons:
        log.warning("No shorelines found in %s — run shoreline first.", sl_dir)
        return

    log.info(
        "tide correction: source=%s  slope=%.4f  ref=%.2f m  files=%d",
        tide_cfg.get("source", "shn_csv"),
        float(tide_cfg.get("beach_slope", 0.025)),
        float(tide_cfg.get("reference_level_m", 0.0)),
        len(geojsons),
    )

    if dry_run:
        log.info("dry-run: would correct %d shoreline files", len(geojsons))
        return

    import geopandas as gpd
    from shapely.geometry import box

    # Derive AOI centroid for FES2014 queries
    aoi_centroid = None
    try:
        aoi_gdf = gpd.read_file(base_dir / cfg.aoi.geojson)
        c = aoi_gdf.to_crs("EPSG:4326").unary_union.centroid
        aoi_centroid = (c.y, c.x)
        log.info("AOI centroid: lat=%.4f lon=%.4f", *aoi_centroid)
    except Exception as exc:
        log.warning("Could not compute AOI centroid (%s) — using Necochea default", exc)

    # Process each index independently
    for index in indices:
        index_files = sorted(sl_dir.glob(f"*_{index}.geojson"))
        if not index_files:
            log.warning("No files for index '%s' — skipping", index)
            continue

        dated = [(f.stem.replace(f"_{index}", "")[:10], gpd.read_file(f)) for f in index_files]
        corrected = correct_shorelines(dated, cfg, aoi_centroid=aoi_centroid)

        out_dir.mkdir(parents=True, exist_ok=True)
        for (date_str, corr_gdf), orig_path in zip(corrected, index_files):
            out_path = out_dir / orig_path.name
            if not corr_gdf.empty:
                corr_gdf.to_file(out_path, driver="GeoJSON")

        log.info("tide correction done for index '%s': %d files → %s", index, len(index_files), out_dir)


# ── stage: changes ────────────────────────────────────────────────────────────

def _stage_changes(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: changes ──")
    data_dir     = base_dir / cfg.output_dir
    tide_enabled = cfg.tide.get("enable", False)
    sr_enabled   = cfg.superresolution.get("enabled", False)
    if tide_enabled:
        sl_dir = data_dir / "processed" / "shorelines_corrected"
        log.info("tide correction enabled — reading from %s", sl_dir)
    elif sr_enabled:
        sl_dir = data_dir / "processed" / "shorelines_sr"
        log.info("superresolution enabled — reading from %s", sl_dir)
    else:
        sl_dir = data_dir / "processed" / "shorelines"
    out_dir   = data_dir / "results"
    index     = cfg.indices.get("primary", "mndwi")

    geojsons  = sorted(sl_dir.glob(f"*_{index}.geojson"))
    if not geojsons:
        log.warning("No shorelines found in %s — run shoreline first.", sl_dir)
        return

    dated: list[tuple[str, gpd.GeoDataFrame]] = []
    for path in geojsons:
        date = _date_from_stem(path.stem)
        gdf  = gpd.read_file(path)
        dated.append((date, gdf))

    log.info("computing changes over %d shorelines", len(dated))

    baseline_gdf = None
    baseline_path_str = cfg.transects.get("baseline")
    if baseline_path_str:
        baseline_path = base_dir / baseline_path_str
        if baseline_path.exists():
            baseline_gdf = gpd.read_file(baseline_path)
            log.info(
                "Using manual baseline: %s (length=%.0f m)",
                baseline_path,
                baseline_gdf.geometry.length.sum(),
            )
        else:
            log.warning("transects.baseline path not found: %s — falling back to auto-baseline", baseline_path)

    if dry_run:
        log.info("dry-run: would run calculate_changes on %d dates", len(dated))
        return

    metrics_df, transects_gdf = calculate_changes(dated, cfg, baseline=baseline_gdf, output_dir=out_dir)
    log.info(
        "changes done: %d transects, metrics: %s",
        len(transects_gdf),
        [c for c in metrics_df.columns if c not in ("transect_id", "group", "n_obs")],
    )


# ── stage: compare ────────────────────────────────────────────────────────────

def _stage_compare(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: compare ──")
    data_dir   = base_dir / cfg.output_dir
    sr_enabled = cfg.superresolution.get("enabled", False)
    sl_dir = data_dir / "processed" / ("shorelines_sr" if sr_enabled else "shorelines")
    transects_path = data_dir / "results" / "transects.geojson"
    out_dir      = data_dir / "results"
    indices      = cfg.indices.get("compute", [cfg.indices.get("primary", "mndwi")])

    if len(indices) < 2:
        log.warning("Only one index configured (%s) — nothing to compare.", indices)
        return

    if not transects_path.exists():
        log.warning("transects.geojson not found — run changes first.")
        return

    transects_gdf = gpd.read_file(transects_path)
    crs           = str(transects_gdf.crs)

    log.info("comparing indices: %s over transects in %s", indices, transects_path)

    if dry_run:
        log.info("dry-run: would compare %s", indices)
        return

    positions_df, summary_df, per_transect_df = compare_indices(
        sl_dir, transects_gdf, indices, crs
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    positions_df.to_csv(out_dir / "comparison_positions.csv", index=False)
    summary_df.to_csv(out_dir / "comparison_summary.csv", index=False)
    per_transect_df.to_csv(out_dir / "comparison_per_transect.csv", index=False)

    log.info("compare done — summary:\n%s", summary_df.to_string(index=False))


# ── stage: validate ───────────────────────────────────────────────────────────

def _stage_validate(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: validate ──")
    data_dir     = base_dir / cfg.output_dir
    changes_path = data_dir / "results" / "changes.csv"
    qa_dir       = data_dir / "qa"

    if not changes_path.exists():
        log.warning("changes.csv not found at %s — run changes first.", changes_path)
        return

    metrics_df = pd.read_csv(changes_path)

    if dry_run:
        log.info("dry-run: would validate %d transects", len(metrics_df))
        return

    results = validate(metrics_df, cfg, output_dir=qa_dir)
    for r in results:
        log.info(
            "%s — RMSE=%.2f m/yr  mean_dist=%.2f m/yr",
            r["source"], r["RMSE"], r["mean_distance"],
        )


# ── stage: forecast ───────────────────────────────────────────────────────────

def _stage_forecast(cfg: PipelineConfig, base_dir: Path, dry_run: bool) -> None:
    log.info("── stage: forecast ──")
    if not cfg.forecast.get("enable", False):
        log.info("forecast disabled in config (forecast.enable) — skipping.")
        return

    data_dir = base_dir / cfg.output_dir

    if dry_run:
        log.info(
            "dry-run: would fit per-zone OLS trends from %s and project to %s",
            data_dir / "qa" / "erosion_timeseries.csv",
            cfg.forecast.get("target_year", "2050"),
        )
        return

    run_forecast(cfg, data_dir)


# ── main ──────────────────────────────────────────────────────────────────────

_STAGES = ["download", "preprocess", "superres", "shoreline", "tide", "changes", "compare", "validate", "forecast"]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Coastline analysis pipeline")
    p.add_argument("--config",  type=Path, default=Path("config/pipeline.yaml"))
    p.add_argument(
        "--stage",
        choices=_STAGES + ["all"],
        default="all",
    )
    p.add_argument("--dry-run", action="store_true",
                   help="Validate config and show plan without writing outputs or calling GEE")
    return p.parse_args()


def main() -> int:
    args     = parse_args()
    base_dir = args.config.resolve().parent.parent
    dry_run  = args.dry_run

    log.info("config:  %s", args.config)
    cfg = load_config(args.config)
    log.info("AOI:     %s | %s → %s", cfg.aoi.geojson, cfg.period.start, cfg.period.end)
    log.info("sensors: %s", list(cfg.sensors))
    log.info("index:   %s | stage: %s | dry_run: %s", cfg.indices.get("primary"), args.stage, dry_run)

    run = args.stage == "all"

    if run or args.stage == "download":
        _stage_download(cfg, base_dir, dry_run)

    if run or args.stage == "preprocess":
        _stage_preprocess(cfg, base_dir, dry_run)

    if run or args.stage == "superres":
        _stage_superres(cfg, base_dir, dry_run)

    if run or args.stage == "shoreline":
        _stage_shoreline(cfg, base_dir, dry_run)

    if run or args.stage == "tide":
        _stage_tide(cfg, base_dir, dry_run)

    if run or args.stage == "changes":
        _stage_changes(cfg, base_dir, dry_run)

    if run or args.stage == "compare":
        _stage_compare(cfg, base_dir, dry_run)

    if run or args.stage == "validate":
        _stage_validate(cfg, base_dir, dry_run)

    if run or args.stage == "forecast":
        _stage_forecast(cfg, base_dir, dry_run)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
