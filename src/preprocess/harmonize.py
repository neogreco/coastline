"""Radiometric inter-sensor harmonization (L8 ↔ S2).

Applies the linear cross-calibration coefficients from Roy et al. (2016) to
convert Landsat 8 OLI surface reflectance to Sentinel-2 MSI equivalent (or
vice versa). Only needed when the pipeline ingests both sensors.

Reference:
    Roy et al. (2016). "Characterization of Landsat-7 to Landsat-8 reflective
    wavelength and normalized difference vegetation index continuity."
    Remote Sensing of Environment, 185, 57–70. Table 2.

Band layout expected (CoastSat ms.tif):
    0=Blue  1=Green  2=Red  3=NIR  4=SWIR1
"""
from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)

# Scale factor used by CoastSat / GEE SR products (uint16 → reflectance)
_SCALE = 10_000.0

# Roy et al. 2016 Table 2 — L8 OLI → S2 MSI, per band (slope, intercept)
# Intercepts are in reflectance units (0–1), applied after dividing by _SCALE.
_COEFF_L8_TO_S2: dict[int, tuple[float, float]] = {
    0: (0.9778,  0.0053),   # Blue
    1: (1.0053, -0.0036),   # Green
    2: (0.9765,  0.0049),   # Red
    3: (0.9785,  0.0044),   # NIR
    4: (1.0033, -0.0056),   # SWIR1
}

# Inverse coefficients derived analytically: S2 = a*L8 + b  →  L8 = (S2 - b) / a
_COEFF_S2_TO_L8: dict[int, tuple[float, float]] = {
    b: (1.0 / slope, -intercept / slope)
    for b, (slope, intercept) in _COEFF_L8_TO_S2.items()
}

_SUPPORTED = {
    ("L8", "S2"): _COEFF_L8_TO_S2,
    ("L9", "S2"): _COEFF_L8_TO_S2,   # L9 OLI-2 ≈ L8 OLI spectrally
    ("S2", "L8"): _COEFF_S2_TO_L8,
    ("S2", "L9"): _COEFF_S2_TO_L8,
}


def harmonize(
    data: np.ndarray,
    source_sensor: str,
    target_sensor: str,
) -> np.ndarray:
    """Converts *data* from source_sensor radiometry to target_sensor radiometry.

    Args:
        data:           ndarray (bands, H, W), uint16, SR ×10 000
        source_sensor:  "L8" | "L9" | "S2"
        target_sensor:  "L8" | "L9" | "S2"

    Returns:
        ndarray same shape and dtype as *data*.
        If source_sensor == target_sensor, returns *data* unchanged (identity).
    """
    if source_sensor == target_sensor:
        log.debug("harmonize: same sensor (%s), returning identity", source_sensor)
        return data

    key = (source_sensor.upper(), target_sensor.upper())
    if key not in _SUPPORTED:
        raise ValueError(
            f"Unsupported harmonization pair {key}. "
            f"Supported: {list(_SUPPORTED)}"
        )

    coeffs = _SUPPORTED[key]
    n_bands = data.shape[0]

    reflectance = data.astype(np.float64) / _SCALE
    out = np.empty_like(reflectance)

    for b in range(n_bands):
        slope, intercept = coeffs[b]
        out[b] = slope * reflectance[b] + intercept

    out = np.clip(out * _SCALE, 0, np.iinfo(data.dtype).max)

    log.info(
        "harmonize: %s → %s applied to %d bands",
        source_sensor, target_sensor, n_bands,
    )
    return out.astype(data.dtype)
