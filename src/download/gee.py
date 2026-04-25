"""Satellite image download via Google Earth Engine, using CoastSat."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from src.config import PipelineConfig, load_aoi_polygon


_SAT_MAP = {
    "landsat": ["L5", "L7", "L8", "L9"],
    "sentinel2": ["S2"],
}


def build_coastsat_inputs(
    cfg: PipelineConfig,
    base_dir: Path,
    sitename: str = "necochea",
) -> dict[str, Any]:
    """Builds the `inputs` dict consumed by `coastsat.SDS_download.retrieve_images`."""
    polygon = load_aoi_polygon(cfg, base_dir)

    sat_list: list[str] = []
    for name in cfg.sensors:
        sat_list.extend(_SAT_MAP.get(name, []))

    inputs: dict = {
        "polygon": [polygon],
        "dates": [cfg.period.start, cfg.period.end],
        "sat_list": sat_list,
        "sitename": sitename,
        "filepath": str(base_dir / "data" / "raw"),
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

    metadata = SDS_download.retrieve_images(inputs)
    return {"inputs": inputs, "settings": settings, "metadata": metadata}
