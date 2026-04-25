"""Tests for src/comparison — pairwise stats and index comparison."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import geopandas as gpd
from shapely.geometry import LineString

from src.comparison.stats import pairwise_rmse, position_differences


# ── pairwise_rmse ─────────────────────────────────────────────────────────────

def _pos_df(records: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(records)


def test_pairwise_rmse_identical():
    """Identical positions → RMSE = 0."""
    df = _pos_df([
        {"date": "2022-01-01", "transect_id": 0, "index_name": "mndwi", "position_m": 100.0},
        {"date": "2022-01-01", "transect_id": 0, "index_name": "ndwi",  "position_m": 100.0},
        {"date": "2022-02-01", "transect_id": 0, "index_name": "mndwi", "position_m": 105.0},
        {"date": "2022-02-01", "transect_id": 0, "index_name": "ndwi",  "position_m": 105.0},
    ])
    result = pairwise_rmse(df)
    assert len(result) == 1
    assert result.iloc[0]["RMSE"] == pytest.approx(0.0, abs=1e-6)


def test_pairwise_rmse_known_value():
    """Constant offset of 3 m → RMSE = 3.0, mean_dist = 3.0."""
    df = _pos_df([
        {"date": f"2022-0{i+1}-01", "transect_id": 0, "index_name": "mndwi", "position_m": 100.0}
        for i in range(3)
    ] + [
        {"date": f"2022-0{i+1}-01", "transect_id": 0, "index_name": "ndwi",  "position_m": 103.0}
        for i in range(3)
    ])
    result = pairwise_rmse(df)
    row = result.iloc[0]
    assert row["RMSE"]      == pytest.approx(3.0, abs=1e-6)
    assert row["mean_dist"] == pytest.approx(3.0, abs=1e-6)
    assert row["n_obs"]     == 3


def test_pairwise_rmse_three_indices():
    """Three indices produce C(3,2) = 3 pairs."""
    records = []
    for idx, offset in [("mndwi", 0), ("ndwi", 2), ("aweinsh", 5)]:
        for d in range(4):
            records.append({
                "date": f"2022-0{d+1}-01", "transect_id": 0,
                "index_name": idx, "position_m": 100.0 + offset,
            })
    df = _pos_df(records)
    result = pairwise_rmse(df)
    assert len(result) == 3


def test_pairwise_rmse_nan_excluded():
    """NaN position rows must be excluded from computation."""
    df = _pos_df([
        {"date": "2022-01-01", "transect_id": 0, "index_name": "mndwi", "position_m": 100.0},
        {"date": "2022-01-01", "transect_id": 0, "index_name": "ndwi",  "position_m": np.nan},
        {"date": "2022-02-01", "transect_id": 0, "index_name": "mndwi", "position_m": 105.0},
        {"date": "2022-02-01", "transect_id": 0, "index_name": "ndwi",  "position_m": 108.0},
    ])
    result = pairwise_rmse(df)
    # Only 2022-02-01 has both — n_obs = 1
    assert result.iloc[0]["n_obs"] == 1
    assert result.iloc[0]["RMSE"] == pytest.approx(3.0, abs=1e-6)


# ── position_differences ──────────────────────────────────────────────────────

def test_position_differences_mean():
    """Mean diff per transect must match manual calculation."""
    df = _pos_df([
        {"date": "2022-01-01", "transect_id": 0, "index_name": "mndwi", "position_m": 100.0},
        {"date": "2022-01-01", "transect_id": 0, "index_name": "ndwi",  "position_m": 104.0},
        {"date": "2022-02-01", "transect_id": 0, "index_name": "mndwi", "position_m": 102.0},
        {"date": "2022-02-01", "transect_id": 0, "index_name": "ndwi",  "position_m": 106.0},
    ])
    result = position_differences(df)
    row = result[(result["transect_id"] == 0)].iloc[0]
    # mndwi - ndwi = -4 for both dates → mean = -4
    assert row["mean_diff_m"] == pytest.approx(-4.0, abs=1e-6)


# ── compare_indices (integration) ────────────────────────────────────────────

def test_compare_indices_integration(tmp_path):
    """compare_indices must return correct RMSE for synthetic shorelines with known offset."""
    from src.comparison import compare_indices
    from src.config import AOI, Period, PipelineConfig, SensorConfig

    # Two synthetic shorelines: mndwi at y=10, ndwi at y=15 (5 m offset)
    sl_dir = tmp_path / "shorelines"
    sl_dir.mkdir()

    for date in ["2022-01", "2022-02"]:
        for idx, y in [("mndwi", 10.0), ("ndwi", 15.0)]:
            line = LineString([(-100, y), (1100, y)])
            gdf  = gpd.GeoDataFrame(
                {"index_name": [idx], "threshold": [0.0], "length_m": [1200.0]},
                geometry=[line], crs="EPSG:32721",
            )
            gdf.to_file(sl_dir / f"{date}-01_{idx}.geojson", driver="GeoJSON")

    # Single transect perpendicular to the shorelines
    transect = LineString([(500, -50), (500, 100)])
    transects_gdf = gpd.GeoDataFrame(
        {"transect_id": [0], "group": ["upstream"], "distance_m": [0.0]},
        geometry=[transect], crs="EPSG:32721",
    )

    positions_df, summary_df, per_transect_df = compare_indices(
        sl_dir, transects_gdf, ["mndwi", "ndwi"], crs="EPSG:32721"
    )

    assert len(summary_df) == 1
    row = summary_df.iloc[0]
    assert row["RMSE"]      == pytest.approx(5.0, abs=0.1)
    assert row["mean_dist"] == pytest.approx(5.0, abs=0.1)
    assert row["n_obs"]     == 2  # two dates
