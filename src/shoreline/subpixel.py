"""Sub-pixel shoreline contour extraction using marching squares.

skimage.measure.find_contours already performs sub-pixel linear interpolation
along each edge of the marching-squares grid, giving contour coordinates with
sub-pixel precision. This is a marching-squares / linear-interpolation
approach, NOT the Pardo-Pascual et al. (2012) MDF (marginal distribution
function over Canny edges) method — no code in this project implements MDF.
Pardo-Pascual is cited in the thesis as conceptual prior art for sub-pixel
shoreline extraction, not as the implemented algorithm.
"""
from __future__ import annotations

import numpy as np
import rasterio.transform
from skimage.measure import find_contours


def extract_contours(
    index: np.ndarray,
    threshold: float,
    cloud_mask: np.ndarray | None = None,
) -> list[np.ndarray]:
    """Extracts sub-pixel contours at *threshold* from a 2-D index array.

    Pixels flagged in *cloud_mask* are set to NaN before contouring so that
    marching squares does not trace edges across cloud-contaminated regions.

    Args:
        index:      2-D float array (H, W).
        threshold:  Water/land boundary value.
        cloud_mask: Optional bool (H, W); True = cloudy — set to NaN.

    Returns:
        List of (N, 2) float arrays with contour vertices in (row, col) order.
    """
    work = index.astype(np.float64)
    if cloud_mask is not None:
        work[cloud_mask] = np.nan

    return find_contours(work, level=threshold)


def contours_to_coords(
    contours: list[np.ndarray],
    transform: rasterio.transform.Affine,
) -> list[np.ndarray]:
    """Converts (row, col) pixel contours to (x, y) geographic coordinates.

    Args:
        contours:  Output of extract_contours — list of (N, 2) row/col arrays.
        transform: Rasterio affine transform of the source raster.

    Returns:
        List of (N, 2) float arrays with (x, y) coordinates in the raster's CRS.
    """
    geo = []
    for contour in contours:
        rows = contour[:, 0]
        cols = contour[:, 1]
        xs, ys = rasterio.transform.xy(transform, rows, cols, offset="ul")
        geo.append(np.column_stack([xs, ys]))
    return geo
