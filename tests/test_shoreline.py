"""Tests for src/shoreline — threshold, sub-pixel extraction, smoothing."""
from __future__ import annotations

import numpy as np
import pytest
from affine import Affine
from shapely.geometry import LineString

from src.shoreline.smoothing import filter_by_length, smooth_coords, to_linestrings
from src.shoreline.subpixel import contours_to_coords, extract_contours
from src.shoreline.threshold import otsu_threshold

# 10 m/pixel — typical S2 resolution
_RES = 10.0
_IDENTITY = Affine(1.0, 0.0, 0.0, 0.0, -1.0, 0.0)


# ── threshold ─────────────────────────────────────────────────────────────────

def test_otsu_bimodal_synthetic():
    """Otsu must separate a perfectly bimodal distribution at the valley midpoint.

    Uses a step-function distribution (half pixels = -0.5, half = +0.5) which
    is perfectly bimodal with known boundary at 0.0.
    """
    index = np.concatenate([
        np.full(5000, -0.5),
        np.full(5000,  0.5),
    ]).reshape(100, 100)

    t = otsu_threshold(index)

    # With two discrete values, Otsu must place the threshold between them
    assert -0.5 < t < 0.5, f"Otsu threshold={t:.4f} outside expected range (-0.5, 0.5)"


def test_otsu_respects_cloud_mask():
    """Cloud-masked pixels must not influence the Otsu threshold."""
    rng = np.random.default_rng(1)
    index = rng.normal(0.2, 0.05, (50, 50)).astype(np.float32)

    # Inject extreme outliers that would shift the threshold if not masked
    index[:5, :5] = 999.0
    mask = np.zeros((50, 50), dtype=bool)
    mask[:5, :5] = True

    t_masked   = otsu_threshold(index, mask=mask)
    t_unmasked = otsu_threshold(index)

    # Masked threshold sits within the real distribution
    assert abs(t_masked - 0.2) < 0.1, f"masked threshold too far from 0.2: {t_masked}"
    # Outliers pull the unmasked threshold well above the distribution mean
    assert t_unmasked > t_masked, "unmasked threshold should be higher due to outliers"


def test_otsu_raises_on_empty():
    """Otsu must raise ValueError when all pixels are masked."""
    index = np.ones((10, 10), dtype=np.float32)
    mask  = np.ones((10, 10), dtype=bool)
    with pytest.raises(ValueError, match="valid pixels"):
        otsu_threshold(index, mask=mask)


# ── subpixel ──────────────────────────────────────────────────────────────────

def test_subpixel_precision():
    """Extracted contour must be within 0.5 px of a known straight boundary.

    Strategy: build a 64×64 index where the left half is −1 (land) and
    the right half is +1 (water). The true boundary is at column 31.5.
    After extracting contours at level=0, every vertex must satisfy
    |col − 31.5| < 0.5.
    """
    index = np.full((64, 64), -1.0)
    index[:, 32:] = 1.0

    contours = extract_contours(index, threshold=0.0)

    assert len(contours) > 0, "no contours extracted"

    for c in contours:
        cols = c[:, 1]
        assert np.all(np.abs(cols - 31.5) < 0.5), (
            f"contour col out of range: {cols[np.abs(cols - 31.5) >= 0.5]}"
        )


def test_contours_cloud_mask_breaks_contour():
    """Cloud-masked pixels must create gaps — fewer/shorter contours than without mask."""
    index = np.full((32, 64), -1.0)
    index[:, 32:] = 1.0

    # Mask a strip across the boundary — should break the contour
    cloud = np.zeros((32, 64), dtype=bool)
    cloud[:, 28:36] = True

    contours_full   = extract_contours(index, threshold=0.0)
    contours_masked = extract_contours(index, threshold=0.0, cloud_mask=cloud)

    total_pts_full   = sum(len(c) for c in contours_full)
    total_pts_masked = sum(len(c) for c in contours_masked)

    assert total_pts_masked < total_pts_full, (
        "masking a strip should reduce the total number of contour vertices"
    )


def test_contours_to_coords_identity_transform():
    """contours_to_coords with identity transform must return (col, −row) coords."""
    contour = np.array([[2.0, 5.0], [3.0, 5.0], [4.0, 5.0]])
    geo = contours_to_coords([contour], _IDENTITY)

    assert len(geo) == 1
    coords = geo[0]
    # With identity Affine(1,0,0, 0,-1,0) and offset='ul': x=col, y=-row
    np.testing.assert_allclose(coords[:, 0], [5.0, 5.0, 5.0], atol=1e-6)    # x = col
    np.testing.assert_allclose(coords[:, 1], [-2.0, -3.0, -4.0], atol=1e-6) # y = -row


# ── smoothing ─────────────────────────────────────────────────────────────────

def test_smooth_coords_reduces_noise():
    """Smoothed coordinates must have lower std than noisy input."""
    rng = np.random.default_rng(2)
    x = np.linspace(0, 1000, 200)
    y = np.sin(x / 100) + rng.normal(0, 5, 200)
    coords = np.column_stack([x, y])

    smoothed = smooth_coords(coords, window_m=50, resolution_m=_RES)

    assert smoothed.std(axis=0)[1] < coords.std(axis=0)[1], (
        "smoothed y-std should be lower than noisy y-std"
    )


def test_smooth_coords_short_returns_unchanged():
    """Contours shorter than the smoothing window must be returned unchanged."""
    coords = np.array([[0.0, 0.0], [10.0, 10.0], [20.0, 20.0]])
    result = smooth_coords(coords, window_m=200, resolution_m=_RES)
    np.testing.assert_array_equal(result, coords)


def test_filter_by_length_removes_short():
    short = np.array([[0.0, 0.0], [1.0, 0.0]])          # 1 m — below any threshold
    long  = np.array([[0.0, 0.0], [500.0, 0.0]])         # 500 m

    kept = filter_by_length([short, long], min_length_m=200.0)

    assert len(kept) == 1
    assert np.allclose(kept[0], long)


def test_to_linestrings():
    coords = np.array([[0.0, 0.0], [100.0, 0.0], [200.0, 50.0]])
    lines = to_linestrings([coords])

    assert len(lines) == 1
    assert isinstance(lines[0], LineString)
    assert lines[0].length > 0


# ── extract_shoreline (integration) ──────────────────────────────────────────

def _make_synthetic_scene(size: int = 64, resolution_m: float = _RES):
    """Builds a 6-band scene dict (blue, green, red, nir, swir1, swir2) with a clear
    water/land boundary at mid-column — covers all three indices including AWEInsh."""
    from affine import Affine

    # Array: 6 bands (blue=0, green=1, red=2, nir=3, swir1=4, swir2=5), uint16
    data = np.zeros((6, size, size), dtype=np.uint16)
    # Water half (right): high green, low SWIR → positive NDWI/MNDWI/AWEInsh
    data[1, :, size // 2:] = 3000   # Green
    data[3, :, size // 2:] = 500    # NIR
    data[4, :, size // 2:] = 400    # SWIR1
    data[5, :, size // 2:] = 300    # SWIR2
    # Land half (left): low green, high SWIR → negative indices
    data[1, :, : size // 2] = 1000
    data[3, :, : size // 2] = 2500
    data[4, :, : size // 2] = 2500
    data[5, :, : size // 2] = 2000

    transform = Affine(resolution_m, 0.0, 300_000.0, 0.0, -resolution_m, 6_000_000.0)

    return {
        "array":              data,
        "cloud_mask":         np.zeros((size, size), dtype=bool),
        "initial_water_mask": data[1] > data[3],
        "transform":          transform,
        "crs":                "EPSG:32721",
    }


def _minimal_cfg(tmp_path):
    from src.config import AOI, Period, PipelineConfig, SensorConfig
    aoi_path = tmp_path / "aoi.geojson"
    aoi_path.write_text('{"type":"FeatureCollection","features":[]}')
    return PipelineConfig(
        aoi=AOI(geojson=str(aoi_path), working_crs="EPSG:32721", output_crs="EPSG:32721"),
        period=Period(start="2022-01-01", end="2023-01-01"),
        sensors={"sentinel2": SensorConfig(resolution_m=int(_RES), max_cloud_pct=15)},
        preprocess={}, superresolution={},
        indices={"compute": ["mndwi"], "primary": "mndwi"},
        extraction={"min_length_m": 100, "smoothing_m": 20},
        transects={}, changes={}, validation={},
    )


def test_extract_integration(tmp_path):
    """extract_shoreline must return a non-empty GeoDataFrame for a synthetic scene."""
    from src.shoreline import extract_shoreline

    scene = _make_synthetic_scene(size=64)
    cfg   = _minimal_cfg(tmp_path)

    gdf = extract_shoreline(scene, index="mndwi", cfg=cfg)

    assert len(gdf) > 0, "no shoreline extracted from synthetic scene"
    assert gdf.crs is not None
    assert all(isinstance(g, LineString) for g in gdf.geometry)
    assert all(gdf["length_m"] > 0)


def test_all_indices_produced(tmp_path):
    """All three indices (ndwi, mndwi, aweinsh) must produce a non-empty shoreline
    when the scene has 6 bands (blue, green, red, nir, swir1, swir2)."""
    from src.shoreline import extract_shoreline

    scene = _make_synthetic_scene(size=64)
    cfg   = _minimal_cfg(tmp_path)

    results = {}
    for index in ["ndwi", "mndwi", "aweinsh"]:
        gdf = extract_shoreline(scene, index=index, cfg=cfg)
        results[index] = len(gdf)

    for index, count in results.items():
        assert count > 0, f"index={index} produced no shoreline (count={count})"


def test_extract_shoreline_warns_when_resolution_not_passed(tmp_path, caplog):
    """Omitting resolution_m must log a warning (P2-2 regression guard).

    Without an explicit resolution_m, extract_shoreline silently falls back
    to the first sensor declared in cfg.sensors — wrong for any other
    sensor in a multi-sensor run (e.g. Landsat 30 m scenes get treated as
    10 m S2 when 'sentinel2' happens to be declared first).
    """
    from src.shoreline import extract_shoreline

    scene = _make_synthetic_scene(size=64)
    cfg   = _minimal_cfg(tmp_path)

    with caplog.at_level("WARNING"):
        extract_shoreline(scene, index="mndwi", cfg=cfg)
    assert any("resolution_m not passed" in r.message for r in caplog.records)


def test_extract_shoreline_no_warning_when_resolution_passed(tmp_path, caplog):
    """Passing resolution_m explicitly must NOT trigger the fallback warning."""
    from src.shoreline import extract_shoreline

    scene = _make_synthetic_scene(size=64)
    cfg   = _minimal_cfg(tmp_path)

    with caplog.at_level("WARNING"):
        extract_shoreline(scene, index="mndwi", cfg=cfg, resolution_m=30.0)
    assert not any("resolution_m not passed" in r.message for r in caplog.records)


def test_aweinsh_fails_gracefully_on_5band_scene(tmp_path):
    """AWEInsh must raise ValueError (not silently return empty) when SWIR2 is absent."""
    from src.shoreline import extract_shoreline

    scene_5band = _make_synthetic_scene(size=64)
    scene_5band["array"] = scene_5band["array"][:5]   # drop SWIR2
    cfg = _minimal_cfg(tmp_path)

    with pytest.raises(ValueError, match="swir2"):
        extract_shoreline(scene_5band, index="aweinsh", cfg=cfg)
