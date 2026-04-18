import numpy as np

from src.indices import ndwi, mndwi, aweinsh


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
