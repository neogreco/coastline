"""Adaptive Otsu thresholding for water/land separation on spectral indices."""
from __future__ import annotations

import numpy as np
from skimage.filters import threshold_otsu


def otsu_threshold(index: np.ndarray, mask: np.ndarray | None = None) -> float:
    """Returns the Otsu threshold that best separates water from land.

    Args:
        index: 2-D float array of a spectral index (NDWI, MNDWI, AWEInsh …).
        mask:  Optional bool array (H, W); True = pixel to exclude (clouds, nodata).

    Returns:
        Scalar threshold t such that index > t → water, index ≤ t → land.

    Raises:
        ValueError: if fewer than 2 valid pixels remain after masking.
    """
    values = index.ravel()

    if mask is not None:
        values = values[~mask.ravel()]

    values = values[np.isfinite(values)]

    if values.size < 2:
        raise ValueError(
            f"Not enough valid pixels for Otsu thresholding ({values.size} found)."
        )

    return float(threshold_otsu(values))
