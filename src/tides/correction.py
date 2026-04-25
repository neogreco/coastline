"""Tidal bias correction for shoreline positions.

Physical model
--------------
At high tide (z_scene > z_ref) the waterline is pushed landward by
    dx = (z_scene - z_ref) / tan(beach_slope)
meters relative to the mean sea level (MSL) shoreline.  The correction
therefore displaces the observed shoreline *seaward* by that same dx so
that all dates are normalised to z_ref.

Sign convention
---------------
* ``dx > 0``  — correction is seaward  (high-tide observation)
* ``dx < 0``  — correction is landward (low-tide observation)

The seaward direction is defined as the ``seaward_side`` of the LineString
when traversed from its first to its last coordinate (default ``"left"``).
For Necochea the coast runs roughly west → east; the sea (Atlantic) is on
the left (north), so the default is correct.
"""
from __future__ import annotations

import math
import logging

import geopandas as gpd
from shapely.geometry import LineString, MultiLineString

log = logging.getLogger(__name__)


def tide_to_horizontal_dx(z_scene: float, z_ref: float, beach_slope: float) -> float:
    """Horizontal seaward displacement needed to normalise z_scene to z_ref.

    Parameters
    ----------
    z_scene:
        Tide height at the scene acquisition time (metres, relative to MSL).
    z_ref:
        Reference tide level (metres, typically 0.0 = MSL).
    beach_slope:
        Beach face slope (dimensionless, e.g. 0.025 for a 1:40 sandy beach).
        Must be positive.

    Returns
    -------
    float
        Horizontal displacement in metres.  Positive → seaward, negative → landward.
    """
    if beach_slope <= 0:
        raise ValueError(f"beach_slope must be positive, got {beach_slope}")
    return (z_scene - z_ref) / math.tan(beach_slope)


def _offset_linestring(line: LineString, distance: float, side: str) -> LineString:
    """Return a parallel-offset copy of *line*.

    Shapely 2.x ``offset_curve`` uses sign of *distance*:
    positive = left side, negative = right side (as you walk start → end).

    ``side="right"`` flips the sign so callers can always pass a positive *distance*
    and let *side* determine the direction.
    """
    if abs(distance) < 1e-9:
        return line

    signed = distance if side == "left" else -distance

    try:
        result = line.offset_curve(signed)
    except Exception as exc:
        log.warning("offset_curve failed (%s) — returning original geometry", exc)
        return line

    if result is None or result.is_empty:
        return line

    if result.geom_type == "MultiLineString":
        return max(result.geoms, key=lambda g: g.length)

    return result


def correct_shoreline(
    gdf: gpd.GeoDataFrame,
    dx: float,
    seaward_side: str = "left",
) -> gpd.GeoDataFrame:
    """Displace every shoreline geometry by *dx* metres in the cross-shore direction.

    Parameters
    ----------
    gdf:
        GeoDataFrame of shoreline LineStrings / MultiLineStrings.
    dx:
        Horizontal displacement (metres).  Positive → seaward (``seaward_side``).
    seaward_side:
        Which side of the line (as travelled start → end) faces the sea.
        ``"left"`` (default) is correct for Necochea (west→east traversal,
        Atlantic to the north).

    Returns
    -------
    gpd.GeoDataFrame
        New GeoDataFrame with corrected geometries; all other columns unchanged.
    """
    if abs(dx) < 1e-9:
        return gdf

    new_geoms = []
    for geom in gdf.geometry:
        if geom is None or geom.is_empty:
            new_geoms.append(geom)
            continue

        if geom.geom_type == "LineString":
            new_geoms.append(_offset_linestring(geom, abs(dx), seaward_side if dx >= 0 else ("right" if seaward_side == "left" else "left")))
        elif geom.geom_type == "MultiLineString":
            eff_side = seaward_side if dx >= 0 else ("right" if seaward_side == "left" else "left")
            parts = [_offset_linestring(g, abs(dx), eff_side) for g in geom.geoms]
            new_geoms.append(MultiLineString(parts))
        else:
            new_geoms.append(geom)

    result = gdf.copy()
    result = result.set_geometry(new_geoms, crs=gdf.crs)
    return result
