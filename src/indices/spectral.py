"""Índices espectrales para extracción de línea de costa.

Referencias:
    McFeeters (1996) — NDWI
    Xu (2006) — MNDWI
    Feyisa et al. (2014) — AWEInsh
"""
from __future__ import annotations

import numpy as np


def ndwi(green: np.ndarray, nir: np.ndarray, eps: float = 1e-10) -> np.ndarray:
    """NDWI = (Green - NIR) / (Green + NIR)."""
    return (green - nir) / (green + nir + eps)


def mndwi(green: np.ndarray, swir1: np.ndarray, eps: float = 1e-10) -> np.ndarray:
    """MNDWI = (Green - SWIR1) / (Green + SWIR1)."""
    return (green - swir1) / (green + swir1 + eps)


def aweinsh(green: np.ndarray, nir: np.ndarray,
            swir1: np.ndarray, swir2: np.ndarray) -> np.ndarray:
    """AWEInsh = 4*(G - SWIR1) - (0.25*NIR + 2.75*SWIR2)."""
    return 4.0 * (green - swir1) - (0.25 * nir + 2.75 * swir2)


INDICES = {"ndwi": ndwi, "mndwi": mndwi, "aweinsh": aweinsh}
