"""Shoreline smoothing and length filtering."""
from __future__ import annotations

import numpy as np
from scipy.signal import savgol_filter
from shapely.geometry import LineString


def _odd(n: int) -> int:
    """Returns n if odd, else n+1."""
    return n if n % 2 == 1 else n + 1


def smooth_coords(
    coords: np.ndarray,
    window_m: float,
    resolution_m: float,
) -> np.ndarray:
    """Applies Savitzky-Golay smoothing to a (N, 2) coordinate array.

    Args:
        coords:       (N, 2) array of (x, y) geographic coordinates.
        window_m:     Smoothing scale in metres (from cfg.extraction.smoothing_m).
        resolution_m: Pixel size in metres (from sensor config).

    Returns:
        Smoothed (N, 2) array. Returns *coords* unchanged if too short to smooth.
    """
    window = _odd(max(5, int(round(window_m / resolution_m))))

    if len(coords) <= window:
        return coords

    smoothed = coords.copy().astype(np.float64)
    smoothed[:, 0] = savgol_filter(coords[:, 0], window_length=window, polyorder=3)
    smoothed[:, 1] = savgol_filter(coords[:, 1], window_length=window, polyorder=3)
    return smoothed


def filter_by_length(
    coords_list: list[np.ndarray],
    min_length_m: float,
) -> list[np.ndarray]:
    """Removes contours shorter than *min_length_m* metres.

    Length is computed as the sum of Euclidean distances between consecutive
    vertices — valid when coordinates are in a metric CRS (e.g. UTM).
    """
    out = []
    for coords in coords_list:
        if len(coords) < 2:
            continue
        diffs = np.diff(coords, axis=0)
        length = float(np.hypot(diffs[:, 0], diffs[:, 1]).sum())
        if length >= min_length_m:
            out.append(coords)
    return out


def to_linestrings(coords_list: list[np.ndarray]) -> list[LineString]:
    """Converts a list of (N, 2) coordinate arrays to Shapely LineStrings."""
    return [LineString(c) for c in coords_list if len(c) >= 2]
