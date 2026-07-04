from pathlib import Path

import pytest

from src.config import load_config, load_aoi_polygon
from src.download.gee import build_coastsat_inputs, build_coastsat_settings

BASE = Path(__file__).resolve().parent.parent


def test_load_config_ok():
    cfg = load_config(BASE / "config" / "pipeline.yaml")
    assert cfg.period.start < cfg.period.end
    assert "sentinel2" in cfg.sensors
    assert cfg.indices["primary"] in ("ndwi", "mndwi", "aweinsh")


def test_aoi_polygon_shape():
    cfg = load_config(BASE / "config" / "pipeline.yaml")
    poly = load_aoi_polygon(cfg, BASE)
    assert len(poly) >= 4
    for lon, lat in poly:
        assert -60 < lon < -58
        assert -39 < lat < -38


def test_coastsat_inputs_built():
    cfg = load_config(BASE / "config" / "pipeline.yaml")
    inputs = build_coastsat_inputs(cfg, BASE)
    assert inputs["sitename"] == "necochea"   # derived from AOI geojson stem
    assert "S2" in inputs["sat_list"]
    assert set(inputs["sat_list"]) >= {"L5", "L7", "L8", "L9", "S2"}
    assert inputs["dates"][0] < inputs["dates"][1]


def test_coastsat_settings_cloud_thresh():
    cfg = load_config(BASE / "config" / "pipeline.yaml")
    s = build_coastsat_settings(cfg)
    assert 0 < s["cloud_thresh"] <= 1
    assert s["output_epsg"] == 32721
