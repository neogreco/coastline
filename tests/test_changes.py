"""Tests for src/changes — transects, metrics, aggregate, orchestrator."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import geopandas as gpd
from shapely.geometry import LineString

from src.changes.metrics import epr, lrr, nsm, sce, shoreline_position
from src.changes.transects import generate_transects
from src.changes.aggregate import compute_transect_metrics


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_cfg(tmp_path, *, spacing_m=100, length_m=500, groups=None, metrics=None):
    from src.config import AOI, Period, PipelineConfig, SensorConfig
    if groups is None:
        groups = [
            {"name": "upstream",   "range_km": [0.0, 0.5]},
            {"name": "downstream", "range_km": [0.5, 1.0]},
        ]
    if metrics is None:
        metrics = ["NSM", "EPR", "LRR", "SCE"]
    aoi_path = tmp_path / "aoi.geojson"
    aoi_path.write_text('{"type":"FeatureCollection","features":[]}')
    return PipelineConfig(
        aoi=AOI(geojson=str(aoi_path), working_crs="EPSG:32721", output_crs="EPSG:32721"),
        period=Period(start="2022-01-01", end="2024-01-01"),
        sensors={"sentinel2": SensorConfig()},
        preprocess={}, superresolution={},
        indices={"compute": ["mndwi"], "primary": "mndwi"},
        extraction={"min_length_m": 100, "smoothing_m": 20},
        transects={"spacing_m": spacing_m, "length_m": length_m, "groups": groups, "seaward_side": "left"},
        changes={"metrics": metrics},
        validation={},
    )


# ── metrics ───────────────────────────────────────────────────────────────────

def test_nsm_exact():
    positions = np.array([100.0, 105.0, 95.0, 110.0])
    assert nsm(positions) == pytest.approx(10.0)


def test_sce_exact():
    """SCE = max − min regardless of order."""
    positions = np.array([100.0, 105.0, 95.0, 110.0])
    assert sce(positions) == pytest.approx(15.0)


def test_epr_two_points_one_year():
    """Two measurements 10 m apart over 1 year → EPR ≈ 10.0 m/yr."""
    positions = np.array([100.0, 110.0])
    dates = pd.DatetimeIndex(["2022-01-01", "2023-01-01"])
    assert epr(positions, dates) == pytest.approx(10.0, abs=0.1)


def test_epr_negative_trend():
    """Erosion: position decreases → EPR negative."""
    positions = np.array([110.0, 100.0])
    dates = pd.DatetimeIndex(["2022-01-01", "2023-01-01"])
    assert epr(positions, dates) == pytest.approx(-10.0, abs=0.1)


def test_lrr_linear_series():
    """Positions advance 5 m/yr on a perfect linear trend → LRR = 5.0 m/yr."""
    dates = pd.DatetimeIndex([f"{2020 + i}-01-01" for i in range(5)])
    positions = np.array([100.0 + i * 5.0 for i in range(5)])
    assert lrr(positions, dates) == pytest.approx(5.0, abs=0.05)


def test_lrr_single_obs_returns_nan():
    dates = pd.DatetimeIndex(["2022-01-01"])
    assert np.isnan(lrr(np.array([100.0]), dates))


# ── shoreline_position ────────────────────────────────────────────────────────

def test_shoreline_position_exact():
    """Transect from (0,0)→(100,0); shoreline at x=60 → position = 60 m."""
    transect  = LineString([(0, 0), (100, 0)])
    shoreline = LineString([(60, -50), (60, 50)])
    pos = shoreline_position(transect, shoreline)
    assert pos == pytest.approx(60.0, abs=0.01)


def test_shoreline_position_no_intersection():
    """Non-intersecting geometries must return None."""
    transect  = LineString([(0, 0), (10, 0)])
    shoreline = LineString([(20, -5), (20, 5)])
    assert shoreline_position(transect, shoreline) is None


def test_shoreline_position_at_midpoint():
    """Shoreline crosses the exact midpoint → position = half the transect length."""
    transect  = LineString([(0, 0), (200, 0)])
    shoreline = LineString([(100, -50), (100, 50)])
    pos = shoreline_position(transect, shoreline)
    assert pos == pytest.approx(100.0, abs=0.01)


# ── transects ─────────────────────────────────────────────────────────────────

def test_generate_transects_count(tmp_path):
    """1 000 m baseline at 100 m spacing → ~10 transects."""
    baseline = LineString([(0, 0), (1000, 0)])
    cfg = _make_cfg(tmp_path, spacing_m=100)
    gdf = generate_transects(baseline, cfg, crs="EPSG:32721")
    assert 9 <= len(gdf) <= 11


def test_generate_transects_perpendicular(tmp_path):
    """Transects on a horizontal baseline must be vertical (|dx| ≈ 0)."""
    baseline = LineString([(0, 0), (1000, 0)])
    cfg = _make_cfg(tmp_path, spacing_m=200)
    gdf = generate_transects(baseline, cfg, crs="EPSG:32721")

    for _, row in gdf.iterrows():
        coords = list(row.geometry.coords)
        dx = coords[1][0] - coords[0][0]
        dy = coords[1][1] - coords[0][1]
        assert abs(dx) < 1e-6, f"transect not perpendicular: dx={dx:.6f}, dy={dy:.6f}"


def test_generate_transects_length(tmp_path):
    """Each transect must have the configured length."""
    baseline = LineString([(0, 0), (500, 0)])
    cfg = _make_cfg(tmp_path, spacing_m=100, length_m=300)
    gdf = generate_transects(baseline, cfg, crs="EPSG:32721")

    for _, row in gdf.iterrows():
        assert row.geometry.length == pytest.approx(300.0, abs=1e-3)


def test_generate_transects_groups(tmp_path):
    """Groups are assigned by cumulative distance; upstream comes before downstream."""
    baseline = LineString([(0, 0), (1000, 0)])
    cfg = _make_cfg(tmp_path, spacing_m=100)
    gdf = generate_transects(baseline, cfg, crs="EPSG:32721")

    upstream   = gdf[gdf["group"] == "upstream"]
    downstream = gdf[gdf["group"] == "downstream"]

    assert len(upstream)   > 0, "no upstream transects"
    assert len(downstream) > 0, "no downstream transects"
    assert upstream["distance_m"].max() <= downstream["distance_m"].min()


# ── aggregate ─────────────────────────────────────────────────────────────────

def test_compute_metrics_epr_exact():
    """EPR from a two-point positions_df must match the known value."""
    positions_df = pd.DataFrame({
        "transect_id": [0, 0],
        "group":       ["upstream", "upstream"],
        "date":        ["2022-01-01", "2023-01-01"],
        "position_m":  [250.0, 260.0],
    })
    result = compute_transect_metrics(positions_df, requested_metrics=["EPR"])
    row = result[result["transect_id"] == 0].iloc[0]
    assert row["EPR"] == pytest.approx(10.0, abs=0.1)


def test_compute_metrics_nan_single_obs():
    """Single observation → all metrics NaN."""
    positions_df = pd.DataFrame({
        "transect_id": [0],
        "group":       ["upstream"],
        "date":        ["2022-01-01"],
        "position_m":  [250.0],
    })
    result = compute_transect_metrics(positions_df, requested_metrics=["NSM", "EPR"])
    row = result.iloc[0]
    assert np.isnan(row["NSM"])
    assert np.isnan(row["EPR"])


def test_compute_metrics_nan_position_excluded():
    """NaN position rows must be dropped before computing metrics."""
    positions_df = pd.DataFrame({
        "transect_id": [0, 0, 0],
        "group":       ["upstream"] * 3,
        "date":        ["2022-01-01", "2022-07-01", "2023-01-01"],
        "position_m":  [100.0, np.nan, 120.0],
    })
    result = compute_transect_metrics(positions_df, requested_metrics=["NSM"])
    row = result.iloc[0]
    # NaN date dropped → NSM = 120 - 100 = 20
    assert row["NSM"] == pytest.approx(20.0)
    assert row["n_obs"] == 2


# ── integration ───────────────────────────────────────────────────────────────

def test_calculate_changes_integration(tmp_path):
    """calculate_changes must return correct EPR for synthetic shorelines shifting 5 m/yr."""
    from src.changes import calculate_changes

    cfg = _make_cfg(tmp_path, spacing_m=200, length_m=600, metrics=["NSM", "EPR"])

    # Horizontal baseline at y=0, 1000 m long
    baseline_line = LineString([(0, 0), (1000, 0)])
    baseline_gdf  = gpd.GeoDataFrame(
        {"geometry": [baseline_line]},
        crs="EPSG:32721",
    )

    # Three shorelines: horizontal lines shifting +5 m/yr in y (seaward)
    dates = ["2022-01-01", "2023-01-01", "2024-01-01"]
    offsets = [0.0, 5.0, 10.0]

    dated = []
    for date, offset in zip(dates, offsets):
        line = LineString([(-100, offset), (1100, offset)])
        gdf  = gpd.GeoDataFrame({"geometry": [line]}, crs="EPSG:32721")
        dated.append((date, gdf))

    metrics_df, transects_gdf = calculate_changes(
        dated, cfg, baseline=baseline_gdf
    )

    assert len(transects_gdf) > 0
    assert "EPR" in metrics_df.columns

    # Every transect should detect +5 m/yr ± 0.5
    valid = metrics_df.dropna(subset=["EPR"])
    assert len(valid) > 0
    assert (valid["EPR"] - 5.0).abs().max() < 0.5, (
        f"EPR error too large: {(valid['EPR'] - 5.0).abs().max():.3f} m/yr"
    )


def test_all_groups_populated_when_first_shoreline_is_short(tmp_path):
    """When no baseline is given and the first dated shoreline is short,
    calculate_changes must still generate transects spanning all groups
    by using the union of all shorelines as the spatial reference.

    Regression test for: only upstream_pier group appeared in changes.csv
    because the first scene's shoreline was ~800 m while the full coast is 4.2 km.
    """
    from src.changes import calculate_changes

    # Groups: upstream=[0,0.5km], downstream=[0.5,1.0km] — needs 1000 m baseline
    cfg = _make_cfg(
        tmp_path,
        spacing_m=200,
        length_m=600,
        groups=[
            {"name": "upstream",   "range_km": [0.0, 0.5]},
            {"name": "downstream", "range_km": [0.5, 1.0]},
        ],
        metrics=["EPR"],
    )

    # First date: short shoreline — only covers the upstream half (400 m)
    # Later dates: full-length shorelines covering both groups
    dated = [
        ("2022-01-01", gpd.GeoDataFrame(
            {"geometry": [LineString([(-50, 0), (400, 0)])]},
            crs="EPSG:32721",
        )),
        ("2023-01-01", gpd.GeoDataFrame(
            {"geometry": [LineString([(-50, 5.0), (1050, 5.0)])]},
            crs="EPSG:32721",
        )),
        ("2024-01-01", gpd.GeoDataFrame(
            {"geometry": [LineString([(-50, 10.0), (1050, 10.0)])]},
            crs="EPSG:32721",
        )),
    ]

    metrics_df, transects_gdf = calculate_changes(dated, cfg)

    groups_found = set(metrics_df["group"].unique())
    assert "upstream" in groups_found,   "upstream group missing from metrics_df"
    assert "downstream" in groups_found, "downstream group missing — baseline was not extended past first shoreline"


def test_calculate_changes_period_filter_drops_out_of_range_date(tmp_path):
    """Dated shorelines outside cfg.period must be excluded before EPR is computed.

    Regression for P1-6: a 1989 scene inside a series declared as 2022-2024
    (or any period) must not silently widen the EPR window. With the filter,
    only 2022→2023 dates remain, giving the same +5 m/yr as the 2-point case.
    """
    from src.changes import calculate_changes

    cfg = _make_cfg(tmp_path, spacing_m=200, length_m=600, metrics=["NSM", "EPR"])
    # cfg.period is 2022-01-01 → 2024-01-01 (see _make_cfg)

    baseline_line = LineString([(0, 0), (1000, 0)])
    baseline_gdf  = gpd.GeoDataFrame({"geometry": [baseline_line]}, crs="EPSG:32721")

    dated = [
        ("1989-03-17", gpd.GeoDataFrame(
            {"geometry": [LineString([(-100, -500.0), (1100, -500.0)])]},  # wild outlier
            crs="EPSG:32721",
        )),
        ("2022-01-01", gpd.GeoDataFrame(
            {"geometry": [LineString([(-100, 0.0), (1100, 0.0)])]},
            crs="EPSG:32721",
        )),
        ("2023-01-01", gpd.GeoDataFrame(
            {"geometry": [LineString([(-100, 5.0), (1100, 5.0)])]},
            crs="EPSG:32721",
        )),
    ]

    metrics_df, _ = calculate_changes(dated, cfg, baseline=baseline_gdf)

    valid = metrics_df.dropna(subset=["EPR"])
    assert len(valid) > 0
    assert (valid["EPR"] - 5.0).abs().max() < 0.5, (
        "1989 outlier was not filtered out by cfg.period — EPR skewed by it"
    )
    assert (valid["n_obs"] == 2).all(), "expected exactly 2 in-period observations per transect"


def test_manual_baseline_covers_all_groups(tmp_path):
    """When a manual 5 km baseline is passed, all configured groups receive transects.

    Regression for: auto-baseline from the first (short) shoreline left pier and
    downstream_pier with zero transects in Necochea pilot.
    """
    cfg = _make_cfg(
        tmp_path,
        spacing_m=200,
        length_m=600,
        groups=[
            {"name": "upstream_pier",   "range_km": [0.0, 1.5]},
            {"name": "pier",            "range_km": [1.5, 2.0]},
            {"name": "downstream_pier", "range_km": [2.0, 4.2]},
        ],
        metrics=["EPR"],
    )

    # Manual baseline spanning the full 4 200 m AOI
    baseline_line = LineString([(0, 0), (4200, 0)])
    baseline_gdf  = gpd.GeoDataFrame({"geometry": [baseline_line]}, crs="EPSG:32721")

    # Three full-length shorelines shifting uniformly — content doesn't matter here
    dated = [
        (f"202{i+2}-01-01", gpd.GeoDataFrame(
            {"geometry": [LineString([(-100, float(i) * 5), (4300, float(i) * 5)])]},
            crs="EPSG:32721",
        ))
        for i in range(3)
    ]

    from src.changes import calculate_changes
    metrics_df, transects_gdf = calculate_changes(dated, cfg, baseline=baseline_gdf)

    groups_found = set(metrics_df["group"].unique())
    assert "upstream_pier"   in groups_found, "upstream_pier missing"
    assert "pier"            in groups_found, "pier missing"
    assert "downstream_pier" in groups_found, "downstream_pier missing"

    for name in ("upstream_pier", "pier", "downstream_pier"):
        count = (transects_gdf["group"] == name).sum()
        assert count >= 1, f"group '{name}' has no transects in transects_gdf"
