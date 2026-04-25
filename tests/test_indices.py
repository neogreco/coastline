import numpy as np
import pytest

from src.indices import ndwi, mndwi, aweinsh
from src.shoreline.extract import _compute_index


def test_ndwi_rango():
    g = np.array([0.3, 0.5])
    nir = np.array([0.1, 0.5])
    out = ndwi(g, nir)
    assert np.allclose(out, [0.5, 0.0], atol=1e-6)


def test_mndwi_agua_alta():
    # Agua: verde alto, SWIR bajo → MNDWI alto positivo
    assert mndwi(0.3, 0.05) > 0.5


def test_aweinsh_signo_agua():
    # Agua tiene AWEI positivo, tierra negativo (aprox.)
    agua = aweinsh(green=0.3, nir=0.05, swir1=0.02, swir2=0.01)
    tierra = aweinsh(green=0.2, nir=0.4, swir1=0.35, swir2=0.3)
    assert agua > 0 > tierra


def _make_array(n_bands: int, h: int = 4, w: int = 4, fill: int = 3000) -> np.ndarray:
    """Makes a (n_bands, H, W) uint16 array with uniform reflectance."""
    return np.full((n_bands, h, w), fill, dtype=np.uint16)


def test_aweinsh_requires_6_bands():
    """_compute_index('aweinsh') must raise ValueError on a 5-band array (no SWIR2)."""
    data_5 = _make_array(5)
    with pytest.raises(ValueError, match="swir2"):
        _compute_index(data_5, "aweinsh")


def test_aweinsh_passes_with_6_bands():
    """_compute_index('aweinsh') must succeed on a 6-band array [B2,B3,B4,B8,B11,B12]."""
    data_6 = _make_array(6)
    result = _compute_index(data_6, "aweinsh")
    assert result.shape == (4, 4)
    assert np.isfinite(result).all()


def test_mndwi_passes_with_5_bands():
    """_compute_index('mndwi') succeeds with ≥5 bands (uses SWIR1 at index 4)."""
    data_5 = _make_array(5)
    result = _compute_index(data_5, "mndwi")
    assert result.shape == (4, 4)
