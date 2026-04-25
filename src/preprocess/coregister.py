"""Sub-pixel coregistration of multispectral scenes.

Uses phase cross-correlation (scikit-image) on the NIR band to estimate the
translational offset between a target scene and a reference image, then applies
the shift to all bands with sub-pixel accuracy via cubic spline interpolation.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import rasterio
from scipy.ndimage import shift as ndimage_shift
from skimage.registration import phase_cross_correlation

log = logging.getLogger(__name__)

# NIR band in CoastSat raw ms.tif: 0=Blue 1=Green 2=Red 3=NIR 4=s2cloudless
_REG_BAND = 3
# Sub-pixel precision: 1/upsample_factor pixels
_UPSAMPLE = 100


def estimate_shift(target: np.ndarray, reference: np.ndarray) -> tuple[float, float]:
    """Returns (row_shift, col_shift) to apply to *target* to align it with *reference*.

    Uses the NIR band for registration (highest land/water contrast, stable
    over time compared to visible bands).
    """
    shift, _, _ = phase_cross_correlation(
        reference[_REG_BAND].astype(np.float32),
        target[_REG_BAND].astype(np.float32),
        upsample_factor=_UPSAMPLE,
    )
    return float(shift[0]), float(shift[1])


def apply_shift(data: np.ndarray, row_shift: float, col_shift: float) -> np.ndarray:
    """Shifts all bands by (row_shift, col_shift) using cubic spline interpolation."""
    out = np.empty_like(data, dtype=np.float64)
    for b in range(data.shape[0]):
        ndimage_shift(
            data[b].astype(np.float64),
            shift=(row_shift, col_shift),
            output=out[b],
            order=3,
            mode="reflect",
        )
    return out


def coregister(ms_path: Path, reference_path: Path) -> tuple[np.ndarray, dict]:
    """Coregisters ms_path against reference_path at sub-pixel accuracy.

    Returns:
        corrected: ndarray (bands, H, W), same dtype as input, aligned to reference
        info:      dict with row_shift, col_shift, shift_magnitude_px
    """
    with rasterio.open(reference_path) as src:
        ref_data = src.read()

    with rasterio.open(ms_path) as src:
        target_data = src.read()

    row_shift, col_shift = estimate_shift(target_data, ref_data)
    magnitude = float(np.hypot(row_shift, col_shift))

    log.info(
        "Coregistration %s: shift=(%.2f px, %.2f px)  |Δ|=%.2f px",
        ms_path.name, row_shift, col_shift, magnitude,
    )

    corrected = apply_shift(target_data, row_shift, col_shift)
    max_val = float(np.iinfo(target_data.dtype).max)
    corrected = np.clip(corrected, 0, max_val).astype(target_data.dtype)

    return corrected, {
        "row_shift": row_shift,
        "col_shift": col_shift,
        "shift_magnitude_px": magnitude,
    }
