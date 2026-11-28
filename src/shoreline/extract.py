"""Shoreline extraction orchestrator."""
from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from shapely.geometry import LineString

from src.config import PipelineConfig
from src.indices.spectral import INDICES
from src.shoreline.smoothing import filter_by_length, smooth_coords, to_linestrings
from src.shoreline.subpixel import contours_to_coords, extract_contours
from src.shoreline.threshold import otsu_threshold

log = logging.getLogger(__name__)

# Band indices in CoastSat ms.tif
_BANDS = {"blue": 0, "green": 1, "red": 2, "nir": 3, "swir1": 4, "swir2": 5}


def _compute_index(data: np.ndarray, index_name: str) -> np.ndarray:
    """Computes a spectral index from a (bands, H, W) uint16 array."""
    scale = 10_000.0

    def b(name: str) -> np.ndarray:
        idx = _BANDS[name]
        if idx >= data.shape[0]:
            hint = (
                " (SWIR2 is not downloaded for Landsat by CoastSat — use NDWI or MNDWI instead)"
                if name == "swir2"
                else ""
            )
            raise ValueError(
                f"Index '{index_name}' requires band '{name}' (band {idx}) "
                f"but array only has {data.shape[0]} bands.{hint}"
            )
        return data[idx].astype(np.float32) / scale

    if index_name == "ndwi":
        return INDICES["ndwi"](b("green"), b("nir"))
    if index_name == "mndwi":
        return INDICES["mndwi"](b("green"), b("swir1"))
    if index_name == "aweinsh":
        return INDICES["aweinsh"](b("green"), b("nir"), b("swir1"), b("swir2"))

    raise ValueError(f"Unknown index '{index_name}'. Choose: ndwi, mndwi, aweinsh.")


def extract_shoreline(
    scene: dict,
    index: str,
    cfg: PipelineConfig,
    resolution_m: float | None = None,
) -> gpd.GeoDataFrame:
    """Extracts the shoreline from a preprocessed scene.

    Args:
        scene: Output of prepare_scene() — must contain:
               'array', 'cloud_mask', 'transform', 'crs'.
        index: Spectral index to use: "ndwi" | "mndwi" | "aweinsh".
        cfg:   Pipeline configuration (reads extraction and sensor settings).
        resolution_m: Pixel resolution of *this scene*, used to size the
               smoothing window. Callers iterating over a multi-sensor series
               (e.g. Landsat 30 m + Sentinel-2 10 m in the same run) MUST pass
               this explicitly — see src.run._resolution_for_sensor(). If
               omitted, falls back to the first sensor declared in
               cfg.sensors (wrong for every other sensor in a mixed run;
               see docs/plan_code_review_fixes.md P2-2) and logs a warning.

    Returns:
        GeoDataFrame with one row per contour segment, columns:
            geometry (LineString), index_name, threshold, length_m.
        CRS matches cfg.aoi.output_crs.
    """
    data        = scene["array"]
    cloud_mask  = scene["cloud_mask"]
    transform   = scene["transform"]
    crs         = scene.get("crs", cfg.aoi.working_crs)

    extraction_cfg = cfg.extraction
    min_length_m   = float(extraction_cfg.get("min_length_m", 200))
    smoothing_m    = float(extraction_cfg.get("smoothing_m", 20))
    if resolution_m is None:
        resolution_m = float(next(iter(cfg.sensors.values())).resolution_m)
        log.warning(
            "extract_shoreline: resolution_m not passed — defaulting to the "
            "first sensor in cfg.sensors (%.0f m). This is wrong for any "
            "other sensor in a multi-sensor run; pass resolution_m explicitly.",
            resolution_m,
        )

    # ── 1. Spectral index ────────────────────────────────────────────────────
    index_array = _compute_index(data, index)

    # ── 2. Otsu threshold on non-cloud pixels ────────────────────────────────
    threshold = otsu_threshold(index_array, mask=cloud_mask)
    log.info("Otsu threshold [%s]: %.4f", index, threshold)

    # ── 3. Sub-pixel contours ─────────────────────────────────────────────────
    pixel_contours = extract_contours(index_array, threshold, cloud_mask)
    log.info("Contours found: %d", len(pixel_contours))

    if not pixel_contours:
        log.warning("No contours extracted for index=%s", index)
        return gpd.GeoDataFrame(
            columns=["geometry", "index_name", "threshold", "length_m"],
            geometry="geometry",
            crs=cfg.aoi.output_crs,
        )

    # ── 4. Pixel → geographic coordinates ────────────────────────────────────
    geo_coords = contours_to_coords(pixel_contours, transform)

    # ── 5. Smooth + filter by minimum length ─────────────────────────────────
    smoothed  = [smooth_coords(c, smoothing_m, resolution_m) for c in geo_coords]
    filtered  = filter_by_length(smoothed, min_length_m)
    lines     = to_linestrings(filtered)

    log.info(
        "After smoothing/filtering: %d segments (min_length=%.0f m)",
        len(lines), min_length_m,
    )

    # ── 6. Reference shoreline filter ────────────────────────────────────────
    ref_path = extraction_cfg.get("reference_shoreline")
    if ref_path and lines:
        max_dist_m = float(extraction_cfg.get("max_dist_from_ref_m", 150))
        ref_gdf = gpd.read_file(Path(ref_path))
        if str(ref_gdf.crs) != str(crs):
            ref_gdf = ref_gdf.to_crs(crs)
        buffer_geom = ref_gdf.geometry.union_all().buffer(max_dist_m)

        clipped: list[LineString] = []
        for line in lines:
            part = line.intersection(buffer_geom)
            if part.is_empty:
                continue
            if part.geom_type == "LineString":
                if part.length >= min_length_m:
                    clipped.append(part)
            elif part.geom_type in ("MultiLineString", "GeometryCollection"):
                for g in part.geoms:
                    if g.geom_type == "LineString" and g.length >= min_length_m:
                        clipped.append(g)
        log.info(
            "After ref-shoreline filter (±%.0f m): %d → %d segments",
            max_dist_m, len(lines), len(clipped),
        )
        lines = clipped

    if not lines:
        return gpd.GeoDataFrame(
            columns=["geometry", "index_name", "threshold", "length_m"],
            geometry="geometry",
            crs=cfg.aoi.output_crs,
        )

    # ── 7. Build GeoDataFrame and reproject ──────────────────────────────────
    lengths = [line.length for line in lines]
    gdf = gpd.GeoDataFrame(
        {
            "index_name": index,
            "threshold":  round(threshold, 6),
            "length_m":   lengths,
        },
        geometry=lines,
        crs=crs,
    )

    if str(gdf.crs) != str(cfg.aoi.output_crs):
        gdf = gdf.to_crs(cfg.aoi.output_crs)

    return gdf
