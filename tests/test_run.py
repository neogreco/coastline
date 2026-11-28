"""Tests for src/run.py helpers — sensor code parsing and resolution lookup.

Regression coverage for P2-2 (extract_shoreline used a fixed resolution_m
taken from the first sensor block in the config, wrong for any other sensor
in a multi-sensor run — see docs/plan_code_review_fixes.md).
"""
from __future__ import annotations

from src.config import AOI, Period, PipelineConfig, SensorConfig
from src.run import _resolution_for_sensor, _sensor_code_from_stem, _sensor_codes


def _mixed_cfg() -> PipelineConfig:
    return PipelineConfig(
        aoi=AOI(geojson="dummy.geojson"),
        period=Period(start="2007-01-01", end="2026-12-31"),
        sensors={
            "landsat":   SensorConfig(resolution_m=30),
            "sentinel2": SensorConfig(resolution_m=10),
        },
        preprocess={}, superresolution={}, indices={}, extraction={},
        transects={}, changes={}, validation={},
    )


# ── _sensor_code_from_stem ──────────────────────────────────────────────────

def test_sensor_code_from_stem_landsat():
    stem = "2013-04-13-13-41-27_L8_224087_necochea"
    assert _sensor_code_from_stem(stem) == "L8"


def test_sensor_code_from_stem_sentinel2():
    stem = "2022-01-05-13-53-18_S2_21HUT_necochea"
    assert _sensor_code_from_stem(stem) == "S2"


def test_sensor_code_from_stem_malformed_returns_none():
    assert _sensor_code_from_stem("not-a-valid-stem") is None


# ── _resolution_for_sensor ───────────────────────────────────────────────────

def test_resolution_for_sensor_landsat_codes():
    cfg = _mixed_cfg()
    for code in ("L5", "L7", "L8", "L9"):
        assert _resolution_for_sensor(cfg, code) == 30.0, f"{code} should map to 30 m"


def test_resolution_for_sensor_sentinel2():
    cfg = _mixed_cfg()
    assert _resolution_for_sensor(cfg, "S2") == 10.0


def test_resolution_for_sensor_unknown_code_returns_none():
    cfg = _mixed_cfg()
    assert _resolution_for_sensor(cfg, "UNKNOWN") is None


def test_resolution_for_sensor_none_code_returns_none():
    cfg = _mixed_cfg()
    assert _resolution_for_sensor(cfg, None) is None


def test_sensor_codes_bundling_matches_resolution_lookup():
    """'landsat' bundles L5/L7/L8/L9 — every code must resolve to the same resolution."""
    cfg = _mixed_cfg()
    codes = _sensor_codes("landsat")
    resolutions = {_resolution_for_sensor(cfg, c) for c in codes}
    assert resolutions == {30.0}
