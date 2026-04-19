"""Shoreline change metrics: NSM, EPR, LRR, SCE."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from shapely.geometry import LineString


def shoreline_position(transect: LineString, shoreline) -> float | None:
    """Distance from transect start to its intersection with a shoreline.

    Args:
        transect:  Transect LineString in a projected CRS.
        shoreline: Shoreline geometry (any shapely type).

    Returns:
        Distance in metres from the transect start point, or None if no
        intersection exists.
    """
    intersection = transect.intersection(shoreline)
    if intersection.is_empty:
        return None

    gt = intersection.geom_type
    if gt == "Point":
        pt = intersection
    elif gt == "MultiPoint":
        pt = intersection.geoms[0]
    elif gt in ("LineString", "MultiLineString"):
        pt = intersection.centroid
    elif gt == "GeometryCollection":
        non_empty = [g for g in intersection.geoms if not g.is_empty]
        if not non_empty:
            return None
        pt = non_empty[0].centroid
    else:
        pt = intersection.centroid

    return transect.project(pt)


def nsm(positions: np.ndarray) -> float:
    """Net Shoreline Movement: last − first (metres)."""
    return float(positions[-1] - positions[0])


def epr(positions: np.ndarray, dates: pd.DatetimeIndex) -> float:
    """End Point Rate: NSM / elapsed years (m/yr)."""
    dt_years = (dates[-1] - dates[0]).days / 365.25
    if dt_years < 1e-6:
        return float("nan")
    return nsm(positions) / dt_years


def lrr(positions: np.ndarray, dates: pd.DatetimeIndex) -> float:
    """Linear Regression Rate: slope of position vs time (m/yr)."""
    if len(positions) < 2:
        return float("nan")
    t_years = np.array([(d - dates[0]).days / 365.25 for d in dates])
    slope, *_ = stats.linregress(t_years, positions)
    return float(slope)


def sce(positions: np.ndarray) -> float:
    """Shoreline Change Envelope: max − min (metres)."""
    return float(positions.max() - positions.min())
