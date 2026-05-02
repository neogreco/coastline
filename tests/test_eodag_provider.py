"""Smoke tests for src.download.eodag_provider.

EODAG itself is NOT exercised here (would require live credentials and
network access). We test the wiring: bbox conversion, credential checks,
dispatcher logic, and product-type mapping.
"""
from __future__ import annotations

import os
import pytest

from src.download import eodag_provider as ep


class _FakeAOI:
    geojson = "data/aoi/necochea_coast.geojson"
    working_crs = "EPSG:32721"
    output_crs = "EPSG:32721"


class _FakePeriod:
    start = "2022-01-01"
    end = "2022-02-01"


class _FakeCfg:
    """Minimal stub of PipelineConfig for tests."""
    aoi = _FakeAOI()
    period = _FakePeriod()
    sensors = {"sentinel2": object()}
    raw = {"download": {"provider": "eodag", "eodag_provider": "cop_dataspace"}}


def test_polygon_to_bbox_swaps_min_max() -> None:
    poly = [(-58.8, -38.6), (-58.7, -38.6), (-58.7, -38.5), (-58.8, -38.5)]
    bbox = ep._polygon_to_bbox(poly)
    assert bbox["lonmin"] == -58.8
    assert bbox["lonmax"] == -58.7
    assert bbox["latmin"] == -38.6
    assert bbox["latmax"] == -38.5


def test_product_type_mapping_known() -> None:
    assert ep._PRODUCT_TYPE[("cop_dataspace", "sentinel2")] == "S2_MSI_L1C"
    assert ep._PRODUCT_TYPE[("geodes", "spot5")] == "SPOT5_HRG_RAW"
    assert ep._PRODUCT_TYPE[("planet", "planetscope")] == "PSScene"


def test_ensure_credentials_raises_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EODAG_COP_DATASPACE_USERNAME", raising=False)
    monkeypatch.delenv("EODAG_COP_DATASPACE_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="EODAG_COP_DATASPACE_USERNAME"):
        ep._ensure_credentials("cop_dataspace")


def test_ensure_credentials_passes_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EODAG_COP_DATASPACE_USERNAME", "user")
    monkeypatch.setenv("EODAG_COP_DATASPACE_PASSWORD", "pass")
    ep._ensure_credentials("cop_dataspace")  # should not raise


def test_is_enabled_default_is_false() -> None:
    cfg = _FakeCfg()
    cfg.raw = {"download": {}}                       # provider unset → defaults to gee
    assert ep.is_enabled(cfg) is False


def test_is_enabled_when_eodag_selected() -> None:
    cfg = _FakeCfg()
    cfg.raw = {"download": {"provider": "eodag"}}
    assert ep.is_enabled(cfg) is True


def test_is_enabled_case_insensitive() -> None:
    cfg = _FakeCfg()
    cfg.raw = {"download": {"provider": "EODAG"}}
    assert ep.is_enabled(cfg) is True
