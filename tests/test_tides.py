"""Tests for src/tides — model, correction, and correct_shorelines."""
from __future__ import annotations

import math
import textwrap
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString

from src.tides.correction import correct_shoreline, tide_to_horizontal_dx
from src.tides.model import SHNCsvModel, load_tide_model


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_tide_csv(tmp_path: Path, records: list[tuple[str, float]]) -> Path:
    lines = ["datetime,height_m"]
    for dt, h in records:
        lines.append(f"{dt},{h}")
    p = tmp_path / "tides.csv"
    p.write_text("\n".join(lines))
    return p


def _shore_gdf(line: LineString, crs: str = "EPSG:32721") -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame({"geometry": [line]}, crs=crs)


# ── tide_to_horizontal_dx ─────────────────────────────────────────────────────

def test_dx_zero_when_at_reference():
    """z_scene == z_ref → no displacement regardless of slope."""
    assert tide_to_horizontal_dx(z_scene=0.5, z_ref=0.5, beach_slope=0.025) == pytest.approx(0.0)


def test_dx_seaward_at_high_tide():
    """z_scene > z_ref (high tide) → positive dx (seaward correction).

    At high tide the observed waterline is pushed landward; to normalise
    to MSL the shoreline must be shifted seaward.
    """
    dx = tide_to_horizontal_dx(z_scene=0.5, z_ref=0.0, beach_slope=0.025)
    assert dx > 0, f"expected seaward (positive) dx at high tide, got {dx}"


def test_dx_landward_at_low_tide():
    """z_scene < z_ref (low tide) → negative dx (landward correction)."""
    dx = tide_to_horizontal_dx(z_scene=-0.3, z_ref=0.0, beach_slope=0.025)
    assert dx < 0, f"expected landward (negative) dx at low tide, got {dx}"


def test_dx_magnitude():
    """dx = (z_scene - z_ref) / tan(slope)."""
    slope = 0.025
    expected = 0.5 / math.tan(slope)
    assert tide_to_horizontal_dx(0.5, 0.0, slope) == pytest.approx(expected, rel=1e-6)


def test_dx_invalid_slope():
    with pytest.raises(ValueError, match="beach_slope"):
        tide_to_horizontal_dx(0.5, 0.0, beach_slope=0.0)


# ── SHNCsvModel ───────────────────────────────────────────────────────────────

def test_shn_csv_exact_timestamp(tmp_path):
    """Exact datetime in CSV → returns stored value without interpolation."""
    p = _make_tide_csv(tmp_path, [
        ("2022-01-01T00:00:00", 0.5),
        ("2022-01-01T06:00:00", 1.2),
    ])
    model = SHNCsvModel(p)
    assert model.get_height(datetime(2022, 1, 1, 0, 0, 0)) == pytest.approx(0.5)


def test_shn_csv_interpolation(tmp_path):
    """Timestamp halfway between two records → linearly interpolated value."""
    p = _make_tide_csv(tmp_path, [
        ("2022-01-01T00:00:00", 0.0),
        ("2022-01-01T02:00:00", 1.0),
    ])
    model = SHNCsvModel(p)
    z = model.get_height(datetime(2022, 1, 1, 1, 0, 0))
    assert z == pytest.approx(0.5, abs=0.01)


def test_shn_csv_clamp_before_range(tmp_path):
    """Timestamp before first record → returns first stored value."""
    p = _make_tide_csv(tmp_path, [
        ("2022-06-01T00:00:00", 0.3),
        ("2022-06-01T06:00:00", 0.8),
    ])
    model = SHNCsvModel(p)
    assert model.get_height(datetime(2022, 1, 1, 0, 0, 0)) == pytest.approx(0.3)


def test_shn_csv_warns_outside_coverage(tmp_path, caplog):
    """Timestamp outside CSV coverage must log a warning (P0-1 regression).

    np.interp silently clamps out-of-range queries instead of extrapolating,
    which previously produced a constant, degenerate tide correction for
    every scene outside the 2016-2024 CSV window (all Landsat pre-2016 and
    all S2 2025 scenes). The value is still clamped (unchanged behaviour),
    but it must now be visible per-scene via a warning log.
    """
    p = _make_tide_csv(tmp_path, [
        ("2022-06-01T00:00:00", 0.3),
        ("2022-06-01T06:00:00", 0.8),
    ])
    model = SHNCsvModel(p)
    with caplog.at_level("WARNING"):
        z = model.get_height(datetime(1989, 3, 17, 0, 0, 0))
    assert z == pytest.approx(0.3)
    assert any("outside tide CSV coverage" in rec.message for rec in caplog.records)


def test_shn_csv_no_warning_inside_coverage(tmp_path, caplog):
    """Timestamp inside CSV coverage must NOT log a coverage warning."""
    p = _make_tide_csv(tmp_path, [
        ("2022-06-01T00:00:00", 0.3),
        ("2022-06-01T06:00:00", 0.8),
    ])
    model = SHNCsvModel(p)
    with caplog.at_level("WARNING"):
        model.get_height(datetime(2022, 6, 1, 3, 0, 0))
    assert not any("outside tide CSV coverage" in rec.message for rec in caplog.records)


def test_load_tide_model_shn(tmp_path):
    """load_tide_model('shn_csv') returns an SHNCsvModel instance."""
    p = _make_tide_csv(tmp_path, [("2022-01-01T00:00:00", 0.0)])
    model = load_tide_model("shn_csv", csv_path=p)
    assert isinstance(model, SHNCsvModel)


def test_load_tide_model_unknown():
    with pytest.raises(ValueError, match="Unknown tide source"):
        load_tide_model("fes_xyz")


# ── correct_shoreline ─────────────────────────────────────────────────────────

def test_correction_dx_zero_returns_unchanged():
    """dx == 0 → geometry is identical (same object returned)."""
    line = LineString([(0, 0), (1000, 0)])
    gdf = _shore_gdf(line)
    result = correct_shoreline(gdf, dx=0.0)
    assert result.geometry.iloc[0].equals(line)


def test_correction_preserves_vertex_count():
    """Corrected LineString must have at least as many vertices as the original.

    offset_curve may add rounding vertices at outer corners; it must not
    DROP any vertices (which would shorten or deform the line).
    """
    line = LineString([(0, 0), (200, 50), (400, 0), (600, -50), (800, 0)])
    gdf = _shore_gdf(line)
    result = correct_shoreline(gdf, dx=10.0)
    orig_n = len(list(line.coords))
    corr_n = len(list(result.geometry.iloc[0].coords))
    assert corr_n >= orig_n, f"vertex count decreased: {orig_n} → {corr_n}"


def test_correction_no_self_intersection():
    """Topology check: corrected shoreline must not self-intersect."""
    line = LineString([(x * 100, 50 * (x % 3)) for x in range(10)])
    gdf = _shore_gdf(line)
    result = correct_shoreline(gdf, dx=5.0)
    geom = result.geometry.iloc[0]
    assert geom.is_simple, "corrected shoreline self-intersects"


def test_correction_preserves_crs():
    """CRS of the output GeoDataFrame must match the input."""
    line = LineString([(0, 0), (1000, 0)])
    gdf = _shore_gdf(line, crs="EPSG:32721")
    result = correct_shoreline(gdf, dx=20.0)
    assert result.crs == gdf.crs


def test_correction_horizontal_line_moves_north(tmp_path):
    """Horizontal line (west→east): left side = north.

    A seaward (positive) displacement on a W→E horizontal line should
    shift the geometry northward (increasing y).
    """
    line = LineString([(0, 0), (1000, 0)])
    gdf = _shore_gdf(line)
    result = correct_shoreline(gdf, dx=50.0, seaward_side="left")
    y_new = result.geometry.iloc[0].coords[0][1]
    assert y_new > 0, f"expected northward shift, got y={y_new}"


# ── correct_shorelines (integration) ─────────────────────────────────────────

def test_correct_shorelines_no_displacement_at_reference(tmp_path):
    """When every scene's tide == z_ref, geometries must be unchanged."""
    from src.tides import correct_shorelines

    class _MockCfg:
        tide = {
            "enable": True,
            "source": "shn_csv",
            "beach_slope": 0.025,
            "reference_level_m": 0.5,
            "seaward_side": "left",
            "csv_path": str(
                _make_tide_csv(tmp_path, [
                    ("2022-01-01T00:00:00", 0.5),
                    ("2023-01-01T00:00:00", 0.5),
                ])
            ),
        }

    line = LineString([(0, 0), (1000, 0)])
    dated = [
        ("2022-01-01", _shore_gdf(line)),
        ("2023-01-01", _shore_gdf(line)),
    ]
    corrected = correct_shorelines(dated, _MockCfg())
    for _, gdf in corrected:
        assert gdf.geometry.iloc[0].equals(line), "geometry changed even though z_scene == z_ref"
