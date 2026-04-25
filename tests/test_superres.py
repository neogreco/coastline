"""Tests for src/superres — model factory, upsample_scene, transform update."""
from __future__ import annotations

import numpy as np
import pytest
from affine import Affine

from src.superres import load_model, upsample_scene

_SCALE = 4
_TRANSFORM_10M = Affine(10.0, 0.0, 300_000.0, 0.0, -10.0, 6_000_000.0)


def _make_scene(bands: int = 5, h: int = 16, w: int = 16) -> dict:
    rng = np.random.default_rng(0)
    return {
        "array":              rng.integers(0, 3000, (bands, h, w), dtype=np.uint16),
        "cloud_mask":         np.zeros((h, w), dtype=bool),
        "initial_water_mask": np.zeros((h, w), dtype=bool),
        "transform":          _TRANSFORM_10M,
        "crs":                "EPSG:32721",
    }


# ── model factory ─────────────────────────────────────────────────────────────

def test_model_output_shape():
    """Bicubic model: (C, H, W) → (C, 4H, 4W) with correct dtype preserved."""
    model = load_model("bicubic", scale=_SCALE)
    arr = np.zeros((5, 16, 16), dtype=np.uint16)
    result = model(arr)
    assert result.shape == (5, 64, 64), f"expected (5,64,64), got {result.shape}"
    assert result.dtype == np.uint16


def test_identity_model_returns_same_array():
    """load_model('none') must return the exact same array object."""
    model = load_model("none", scale=_SCALE)
    arr = np.zeros((5, 16, 16), dtype=np.uint16)
    assert model(arr) is arr


def test_unknown_model_raises():
    with pytest.raises(ValueError, match="Unknown super-resolution model"):
        load_model("invalid_model_xyz", scale=_SCALE)


# ── upsample_scene ─────────────────────────────────────────────────────────────

def test_geotransform_updated():
    """upsample_scene: pixel size / 4, upper-left corner unchanged."""
    scene = _make_scene(bands=5, h=16, w=16)
    result = upsample_scene(scene, model_name="bicubic", scale=_SCALE)

    t = result["transform"]
    assert t.a == pytest.approx(2.5), f"expected x pixel=2.5, got {t.a}"
    assert t.e == pytest.approx(-2.5), f"expected y pixel=-2.5, got {t.e}"
    assert t.c == pytest.approx(300_000.0), "upper-left x must be unchanged"
    assert t.f == pytest.approx(6_000_000.0), "upper-left y must be unchanged"


def test_array_shape_after_upsample():
    """array and cloud_mask must both be 4× larger after bicubic upsample."""
    scene = _make_scene(bands=5, h=16, w=16)
    result = upsample_scene(scene, model_name="bicubic", scale=_SCALE)

    assert result["array"].shape == (5, 64, 64)
    assert result["cloud_mask"].shape == (64, 64)
    assert result["initial_water_mask"].shape == (64, 64)


def test_identity_when_disabled():
    """model_name='none' must return the scene dict unchanged (same objects)."""
    scene = _make_scene()
    result = upsample_scene(scene, model_name="none", scale=_SCALE)
    assert result is scene


def test_cloud_mask_binary_preserved():
    """Cloud mask values must remain in {0, 1} after nearest-neighbour upsample."""
    scene = _make_scene(h=16, w=16)
    scene["cloud_mask"][:4, :4] = True   # set a corner cloud
    result = upsample_scene(scene, model_name="bicubic", scale=_SCALE)

    unique_vals = np.unique(result["cloud_mask"].astype(np.uint8))
    assert set(unique_vals).issubset({0, 1}), (
        f"cloud mask contains non-binary values after upsample: {unique_vals}"
    )


# ── dsen2 fallback (no weights) ────────────────────────────────────────────────

def test_dsen2_falls_back_to_bicubic_when_no_weights():
    """DSen2 without weights must silently fall back to bicubic (same output shape)."""
    model = load_model("dsen2", weights_path=None, in_channels=5, scale=_SCALE)
    arr = np.zeros((5, 16, 16), dtype=np.uint16)
    result = model(arr)
    assert result.shape == (5, 64, 64), f"expected (5,64,64), got {result.shape}"
