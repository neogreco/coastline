"""Perpendicular transect generation along a baseline shoreline."""
from __future__ import annotations

import logging

import geopandas as gpd
import numpy as np
from shapely.geometry import LineString, Point

from src.config import PipelineConfig

log = logging.getLogger(__name__)


def _assign_group(distance_m: float, groups: list[dict]) -> str:
    for g in groups:
        lo, hi = g["range_km"][0] * 1000, g["range_km"][1] * 1000
        if lo <= distance_m < hi:
            return g["name"]
    return "unassigned"


def generate_transects(
    baseline: LineString,
    cfg: PipelineConfig,
    crs: str | None = None,
) -> gpd.GeoDataFrame:
    """Generates perpendicular transects at regular intervals along a baseline.

    Transects follow DSAS sign convention: start = landward, end = seaward.
    This ensures positive EPR = accretion (shoreline moved seaward) and
    negative EPR = erosion (shoreline retreated landward).

    The seaward side is controlled by cfg.transects.seaward_side:
      "right" — seaward is to the right of the baseline travel direction
                (use for S-hemisphere south-facing coasts, e.g. Necochea W→E)
      "left"  — seaward is to the left of the baseline travel direction

    Args:
        baseline:  Baseline LineString in a projected CRS (metres).
        cfg:       Pipeline configuration (reads transects section).
        crs:       CRS string for the output GeoDataFrame (default: cfg.aoi.working_crs).

    Returns:
        GeoDataFrame with columns: transect_id, group, distance_m, geometry.
    """
    t_cfg        = cfg.transects
    spacing_m    = float(t_cfg.get("spacing_m", 50))
    length_m     = float(t_cfg.get("length_m", 500))
    groups       = t_cfg.get("groups", [])
    seaward_side = t_cfg.get("seaward_side", "right")
    out_crs      = crs or cfg.aoi.working_crs

    total     = baseline.length
    distances = np.arange(0.0, total, spacing_m)

    rows = []
    for i, d in enumerate(distances):
        pt = baseline.interpolate(d)

        d_ahead  = min(d + 1.0, total - 1e-6)
        pt_ahead = baseline.interpolate(d_ahead)
        dx = pt_ahead.x - pt.x
        dy = pt_ahead.y - pt.y
        norm = np.hypot(dx, dy)
        if norm < 1e-10:
            continue

        # Left-hand perpendicular unit vector (CCW rotation from travel direction)
        px, py = -dy / norm, dx / norm
        half   = length_m / 2.0

        # DSAS convention: start = landward, end = seaward
        # seaward_side="right": left-hand perp points landward → start = +perp, end = -perp
        # seaward_side="left":  left-hand perp points seaward  → start = -perp, end = +perp
        if seaward_side == "right":
            start = Point(pt.x + px * half, pt.y + py * half)
            end   = Point(pt.x - px * half, pt.y - py * half)
        else:
            start = Point(pt.x - px * half, pt.y - py * half)
            end   = Point(pt.x + px * half, pt.y + py * half)

        rows.append({
            "transect_id": i,
            "group":       _assign_group(float(d), groups),
            "distance_m":  float(d),
            "geometry":    LineString([start, end]),
        })

    log.info(
        "Generated %d transects (spacing=%.0f m, length=%.0f m, seaward_side=%s)",
        len(rows), spacing_m, length_m, seaward_side,
    )
    return gpd.GeoDataFrame(rows, crs=out_crs)
