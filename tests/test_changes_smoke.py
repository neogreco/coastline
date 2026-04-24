"""Deterministic sign-convention smoke tests for the shoreline-change pipeline.

These tests pin the DSAS sign convention:
  positive EPR → accretion (shoreline moved seaward)
  negative EPR → erosion   (shoreline retreated landward)

Geography: W→E baseline, ocean to the SOUTH (Necochea, EPSG:32721).
seaward_side = "right" → seaward = south (−y direction).
"""
from __future__ import annotations

import numpy as np
import pytest
import geopandas as gpd
from shapely.geometry import LineString

from src.changes import calculate_changes


def _make_necochea_cfg(tmp_path, *, spacing_m=200, length_m=600):
    from src.config import AOI, Period, PipelineConfig, SensorConfig

    aoi_path = tmp_path / "aoi.geojson"
    aoi_path.write_text('{"type":"FeatureCollection","features":[]}')
    return PipelineConfig(
        aoi=AOI(geojson=str(aoi_path), working_crs="EPSG:32721", output_crs="EPSG:32721"),
        period=Period(start="2022-01-01", end="2024-01-01"),
        sensors={"sentinel2": SensorConfig()},
        preprocess={}, superresolution={},
        indices={"compute": ["mndwi"], "primary": "mndwi"},
        extraction={"min_length_m": 100, "smoothing_m": 20},
        transects={
            "spacing_m": spacing_m,
            "length_m": length_m,
            "seaward_side": "right",  # south = seaward for Necochea W→E
            "groups": [{"name": "test_zone", "range_km": [0.0, 2.0]}],
        },
        changes={"metrics": ["NSM", "EPR"]},
        validation={},
    )


def _make_baseline(x0=0, x1=1000, y=0):
    line = LineString([(x0, y), (x1, y)])
    return gpd.GeoDataFrame({"geometry": [line]}, crs="EPSG:32721")


def _make_shoreline(y_offset, x0=-100, x1=1100):
    line = LineString([(x0, y_offset), (x1, y_offset)])
    return gpd.GeoDataFrame({"geometry": [line]}, crs="EPSG:32721")


def test_epr_erosion_is_negative(tmp_path):
    """Shoreline retreating landward (northward for Necochea) → EPR must be NEGATIVE."""
    cfg = _make_necochea_cfg(tmp_path)
    baseline = _make_baseline(y=0)

    # Both shorelines south of baseline (seaward side).
    # Shore 2 is 10 m north of Shore 1 → retreated landward = erosion.
    dated = [
        ("2022-01-01", _make_shoreline(y_offset=-50)),   # seaward reference
        ("2023-01-01", _make_shoreline(y_offset=-40)),   # moved 10 m northward = landward
    ]

    metrics_df, _ = calculate_changes(dated, cfg, baseline=baseline)
    valid = metrics_df.dropna(subset=["EPR"])
    assert len(valid) > 0, "no transects with valid EPR"
    assert (valid["EPR"] < 0).all(), (
        f"Erosion should give EPR < 0, got max={valid['EPR'].max():.2f} m/yr"
    )
    assert (valid["EPR"] - (-10.0)).abs().max() < 0.5, (
        f"Expected EPR ≈ −10 m/yr, got {valid['EPR'].mean():.2f}"
    )


def test_epr_accretion_is_positive(tmp_path):
    """Shoreline advancing seaward (southward for Necochea) → EPR must be POSITIVE."""
    cfg = _make_necochea_cfg(tmp_path)
    baseline = _make_baseline(y=0)

    # Shore 2 is 10 m south of Shore 1 → advanced seaward = accretion.
    dated = [
        ("2022-01-01", _make_shoreline(y_offset=-50)),
        ("2023-01-01", _make_shoreline(y_offset=-60)),   # moved 10 m southward = seaward
    ]

    metrics_df, _ = calculate_changes(dated, cfg, baseline=baseline)
    valid = metrics_df.dropna(subset=["EPR"])
    assert len(valid) > 0
    assert (valid["EPR"] > 0).all(), (
        f"Accretion should give EPR > 0, got min={valid['EPR'].min():.2f} m/yr"
    )
    assert (valid["EPR"] - 10.0).abs().max() < 0.5


def test_seaward_side_right_for_southern_coast(tmp_path):
    """seaward_side='right' on a W→E baseline puts seaward at south (−y).

    Verified by checking that transect end points are south of start points.
    """
    from src.changes.transects import generate_transects

    from src.config import AOI, Period, PipelineConfig, SensorConfig

    aoi_path = tmp_path / "aoi.geojson"
    aoi_path.write_text('{"type":"FeatureCollection","features":[]}')
    cfg = PipelineConfig(
        aoi=AOI(geojson=str(aoi_path), working_crs="EPSG:32721", output_crs="EPSG:32721"),
        period=Period(start="2022-01-01", end="2024-01-01"),
        sensors={"sentinel2": SensorConfig()},
        preprocess={}, superresolution={},
        indices={"compute": ["mndwi"], "primary": "mndwi"},
        extraction={},
        transects={
            "spacing_m": 200,
            "length_m": 500,
            "seaward_side": "right",
            "groups": [],
        },
        changes={}, validation={},
    )

    baseline = LineString([(0, 0), (1000, 0)])  # W→E
    gdf = generate_transects(baseline, cfg, crs="EPSG:32721")

    for _, row in gdf.iterrows():
        coords = list(row.geometry.coords)
        start_y, end_y = coords[0][1], coords[1][1]
        # start = landward (north = +y), end = seaward (south = −y)
        assert start_y > end_y, (
            f"Transect {row['transect_id']}: start_y={start_y:.1f} should be > end_y={end_y:.1f} "
            f"(start=landward/north, end=seaward/south)"
        )
