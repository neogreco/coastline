"""Tests for src/preprocess/sensor_adapter."""
from __future__ import annotations

import numpy as np
import pytest

from src.preprocess.sensor_adapter import (
    SensorSpec,
    detect_sensor,
    get_spec,
    normalize_to_uint16,
)


# ── detect_sensor ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("filename,expected", [
    ("1986-01-13-13-07-03_L5_224087_necochea_ms.tif", "L5"),
    ("2001-06-15-14-10-00_L7_224087_necochea_ms.tif", "L7"),
    ("2015-03-22-13-55-12_L8_224087_necochea_ms.tif", "L8"),
    ("2022-09-01-14-00-00_L9_224087_necochea_ms.tif", "L9"),
    ("2022-03-15-14-30-00_S2_32721_necochea_ms.tif",  "S2"),
])
def test_detect_sensor_coastsat_filenames(filename, expected):
    assert detect_sensor(filename) == expected


def test_detect_sensor_raises_on_bad_name():
    with pytest.raises(ValueError, match="Cannot detect sensor"):
        detect_sensor("badname.tif")


# ── get_spec ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("code", ["S2", "L5", "L7", "L8", "L9"])
def test_get_spec_returns_spec(code):
    spec = get_spec(code)
    assert isinstance(spec, SensorSpec)
    assert spec.code == code


def test_get_spec_raises_on_unknown():
    with pytest.raises(KeyError, match="No SensorSpec"):
        get_spec("MODIS")


def test_s2_spec_has_swir2_in_companion():
    spec = get_spec("S2")
    assert spec.has_swir2 is True
    assert spec.swir_in_companion is True
    assert spec.reflectance_scale == 10_000.0


@pytest.mark.parametrize("code", ["L5", "L7", "L8", "L9"])
def test_landsat_spec_no_swir2(code):
    spec = get_spec(code)
    assert spec.has_swir2 is False
    assert spec.swir_in_companion is False
    assert spec.reflectance_scale == 1.0
    assert spec.band_index["swir1"] == 4


# ── normalize_to_uint16 ───────────────────────────────────────────────────────

def test_s2_data_returned_unchanged():
    spec = get_spec("S2")
    data = np.array([[[1000, 2000]], [[500, 1500]]], dtype=np.uint16)
    result = normalize_to_uint16(data, spec)
    assert result is data  # identity — no copy made


def test_landsat_float_scaled_to_uint16():
    spec = get_spec("L8")
    data = np.array([[[0.30, 0.15]], [[0.10, 0.50]]], dtype=np.float32)
    result = normalize_to_uint16(data, spec)
    assert result.dtype == np.uint16
    np.testing.assert_allclose(result[0, 0, 0], 3000, atol=1)
    np.testing.assert_allclose(result[0, 0, 1], 1500, atol=1)


def test_nodata_inf_zeroed_for_l5():
    spec = get_spec("L5")
    data = np.array([[[float("-inf"), 0.25]]], dtype=np.float32)
    result = normalize_to_uint16(data, spec)
    assert result[0, 0, 0] == 0      # -inf → 0
    assert result[0, 0, 1] == 2500   # 0.25 × 10000


def test_out_of_range_values_clipped():
    spec = get_spec("L8")
    # 7.0 × 10000 = 70000 > 65535 (uint16 max) → clipped; -0.1 → clipped to 0
    data = np.array([[[7.0, -0.1]]], dtype=np.float32)
    result = normalize_to_uint16(data, spec)
    assert result[0, 0, 0] == 65535  # clamped at uint16 max
    assert result[0, 0, 1] == 0      # clamped at 0
