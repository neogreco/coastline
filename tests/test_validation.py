"""Tests for src/validation — reference, compare, report, orchestrator."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from src.validation.compare import compare_to_reference, mean_distance, rmse
from src.validation.reference import available_references, load_reference
from src.validation.report import generate_report


# ── reference ─────────────────────────────────────────────────────────────────

def test_load_reference_known():
    ref = load_reference("Merlotto et al. 2014")
    assert isinstance(ref, dict)
    assert len(ref) >= 1
    for zone, rate in ref.items():
        assert isinstance(zone, str)
        assert isinstance(rate, float)


def test_load_reference_unknown_raises():
    with pytest.raises(ValueError, match="Unknown reference"):
        load_reference("NonExistent et al. 1900")


def test_available_references_returns_list():
    refs = available_references()
    assert isinstance(refs, list)
    assert "Merlotto et al. 2014" in refs


# ── compare ───────────────────────────────────────────────────────────────────

def test_rmse_exact():
    obs  = np.array([1.0, 2.0, 3.0])
    pred = np.array([1.0, 2.0, 3.0])
    assert rmse(obs, pred) == pytest.approx(0.0)


def test_rmse_known_value():
    """RMSE of errors [3, 4] = sqrt((9+16)/2) = sqrt(12.5) ≈ 3.536."""
    obs  = np.array([3.0, 4.0])
    pred = np.array([0.0, 0.0])
    assert rmse(obs, pred) == pytest.approx(math.sqrt(12.5), abs=1e-6)


def test_mean_distance_exact():
    obs  = np.array([1.0, -1.0, 2.0])
    pred = np.array([0.0,  0.0, 0.0])
    assert mean_distance(obs, pred) == pytest.approx(4.0 / 3.0, abs=1e-6)


def test_compare_common_zones_only():
    """Only zones present in both dicts are compared."""
    our = {"zone_a": 1.0, "zone_b": 2.0, "zone_c": 3.0}
    ref = {"zone_a": 1.5, "zone_b": 2.5}
    result = compare_to_reference(our, ref)
    assert result["zones"] == ["zone_a", "zone_b"]
    assert "zone_c" not in result["zone_diffs"]


def test_compare_zone_diffs_sign():
    """zone_diffs must be our_rate − ref_rate."""
    our = {"upstream": 1.0}
    ref = {"upstream": 3.0}
    result = compare_to_reference(our, ref)
    assert result["zone_diffs"]["upstream"] == pytest.approx(-2.0)


def test_compare_no_common_zones_raises():
    with pytest.raises(ValueError, match="No common zones"):
        compare_to_reference({"zone_x": 1.0}, {"zone_y": 2.0})


def test_compare_rmse_consistent():
    """RMSE returned by compare_to_reference must match direct rmse() call."""
    our = {"upstream": -1.0, "downstream": 2.0}
    ref = {"upstream": -2.0, "downstream": 1.5}
    result = compare_to_reference(our, ref)
    expected = rmse(
        np.array([-1.0, 2.0]),
        np.array([-2.0, 1.5]),
    )
    assert result["RMSE"] == pytest.approx(expected, abs=1e-6)


# ── report ────────────────────────────────────────────────────────────────────

def test_generate_report_creates_file(tmp_path):
    result = {
        "source":         "Test et al. 2024",
        "zones":          ["upstream", "downstream"],
        "RMSE":           1.23,
        "mean_distance":  0.95,
        "zone_diffs":     {"upstream": -0.5, "downstream": 0.8},
        "our_rates":      {"upstream": -1.5, "downstream": 2.3},
        "ref_rates":      {"upstream": -1.0, "downstream": 1.5},
    }
    out = tmp_path / "validation.md"
    generate_report([result], out)

    assert out.exists()
    text = out.read_text()
    assert "Test et al. 2024" in text
    assert "upstream" in text
    assert "downstream" in text
    assert "1.23" in text


def test_generate_report_contains_table(tmp_path):
    """The report must include a Markdown table header."""
    result = {
        "source":         "Author 2000",
        "zones":          ["zone_a"],
        "RMSE":           0.5,
        "mean_distance":  0.3,
        "zone_diffs":     {"zone_a": 0.1},
        "our_rates":      {"zone_a": 1.1},
        "ref_rates":      {"zone_a": 1.0},
    }
    out = tmp_path / "qa" / "validation.md"
    generate_report([result], out)
    text = out.read_text()
    assert "| Zona |" in text
    assert "| EPR |" in text or "| Nuestro EPR |" in text


# ── validate (orchestrator) ───────────────────────────────────────────────────

def _make_cfg(tmp_path, sources=None):
    from src.config import AOI, Period, PipelineConfig, SensorConfig
    if sources is None:
        sources = ["Merlotto et al. 2014"]
    aoi_path = tmp_path / "aoi.geojson"
    aoi_path.write_text('{"type":"FeatureCollection","features":[]}')
    return PipelineConfig(
        aoi=AOI(geojson=str(aoi_path)),
        period=Period(start="2022-01-01", end="2024-01-01"),
        sensors={"sentinel2": SensorConfig()},
        preprocess={}, superresolution={},
        indices={"calcular": ["mndwi"], "principal": "mndwi"},
        extraction={}, transects={}, changes={},
        validation={
            "bibliographic_references": sources,
            "metrics": ["RMSE", "mean_distance"],
        },
    )


def test_validate_returns_results(tmp_path):
    from src.validation import validate

    metrics_df = pd.DataFrame({
        "transect_id": [0, 1, 2],
        "group":       ["upstream_muelle", "upstream_muelle", "downstream_muelle"],
        "n_obs":       [3, 3, 3],
        "EPR":         [-1.5, -1.8, 1.4],
    })
    cfg = _make_cfg(tmp_path)
    results = validate(metrics_df, cfg)

    assert len(results) == 1
    assert results[0]["source"] == "Merlotto et al. 2014"
    assert "RMSE" in results[0]
    assert "mean_distance" in results[0]


def test_validate_writes_report(tmp_path):
    from src.validation import validate

    metrics_df = pd.DataFrame({
        "transect_id": [0],
        "group":       ["upstream_muelle"],
        "n_obs":       [3],
        "EPR":         [-1.5],
    })
    cfg = _make_cfg(tmp_path)
    validate(metrics_df, cfg, output_dir=tmp_path / "qa")

    assert (tmp_path / "qa" / "validation.md").exists()


def test_validate_skips_unknown_source(tmp_path):
    """Unknown reference source must be skipped with a warning, not crash."""
    from src.validation import validate

    metrics_df = pd.DataFrame({
        "transect_id": [0],
        "group":       ["upstream_muelle"],
        "n_obs":       [3],
        "EPR":         [-1.5],
    })
    cfg = _make_cfg(tmp_path, sources=["Unknown et al. 1900"])
    results = validate(metrics_df, cfg)
    assert results == []


def test_validate_no_epr_column(tmp_path):
    """Missing EPR column must return empty list, not crash."""
    from src.validation import validate

    metrics_df = pd.DataFrame({
        "transect_id": [0],
        "group":       ["upstream_muelle"],
        "n_obs":       [3],
    })
    cfg = _make_cfg(tmp_path)
    results = validate(metrics_df, cfg)
    assert results == []
