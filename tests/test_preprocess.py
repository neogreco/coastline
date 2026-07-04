"""Tests for src/preprocess — cloud masking and coregistration."""
from __future__ import annotations

import numpy as np
import pytest
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds

from src.preprocess import prepare_scene
from src.preprocess.cloud_mask import cc_from_mask, cc_spectral, decode_cloud_mask, filter_scenes
from src.preprocess.coregister import apply_shift, estimate_shift
from src.preprocess.harmonize import harmonize

# Band order in CoastSat ms.tif: 0=Blue 1=Green 2=Red 3=NIR 4=SWIR1
_BANDS = 5
_SIZE = 10
_TRANSFORM = from_bounds(0, 0, 1, 1, _SIZE, _SIZE)


def _ms_tif(data: np.ndarray) -> bytes:
    bands, h, w = data.shape
    with MemoryFile() as mem:
        with mem.open(
            driver="GTiff", height=h, width=w, count=bands,
            dtype=data.dtype, crs="EPSG:32721",
            transform=from_bounds(0, 0, 1, 1, w, h),
        ) as ds:
            ds.write(data)
        return mem.read()


def _mask_tif(mask: np.ndarray) -> bytes:
    h, w = mask.shape
    with MemoryFile() as mem:
        with mem.open(
            driver="GTiff", height=h, width=w, count=1,
            dtype=mask.dtype, crs="EPSG:32721",
            transform=from_bounds(0, 0, 1, 1, w, h),
        ) as ds:
            ds.write(mask[np.newaxis])
        return mem.read()


# ── cc_spectral ──────────────────────────────────────────────────────────────

def test_cloud_mask_preserves_water(tmp_path):
    """cc_spectral must not flag coastal water pixels as clouds.

    Water signature: very low NIR, moderate green. The spectral heuristic
    rejects cloud classification when NIR < _NIR_MIN (1200), so all-water
    scenes must return 0 %.
    """
    data = np.zeros((_BANDS, _SIZE, _SIZE), dtype=np.uint16)
    data[0] = 800    # Blue
    data[1] = 1200   # Green
    data[2] = 600    # Red   — below _RED_MIN (1800)
    data[3] = 300    # NIR   — well below _NIR_MIN (1200)
    data[4] = 200    # SWIR1

    ms = tmp_path / "scene_ms.tif"
    ms.write_bytes(_ms_tif(data))

    cc = cc_spectral(ms)
    assert cc == pytest.approx(0.0, abs=1.0), (
        f"cc_spectral={cc:.1f} % — water pixels incorrectly flagged as clouds"
    )


def test_cloud_mask_detects_clouds(tmp_path):
    """cc_spectral must flag all-cloud scenes close to 100 %."""
    data = np.zeros((_BANDS, _SIZE, _SIZE), dtype=np.uint16)
    data[0] = 2500   # Blue   (high, blue >= green * 0.85)
    data[1] = 2400   # Green
    data[2] = 2200   # Red    > _RED_MIN (1800)
    data[3] = 2000   # NIR    > _NIR_MIN (1200)
    data[4] = 1500   # SWIR1

    ms = tmp_path / "scene_ms.tif"
    ms.write_bytes(_ms_tif(data))

    cc = cc_spectral(ms)
    assert cc == pytest.approx(100.0, abs=1.0), (
        f"cc_spectral={cc:.1f} % — cloud pixels not detected"
    )


# ── cc_from_mask ─────────────────────────────────────────────────────────────

def test_cc_from_mask_all_cloudy(tmp_path):
    mask = tmp_path / "scene_mask.tif"
    mask.write_bytes(_mask_tif(np.ones((_SIZE, _SIZE), dtype=np.uint8)))
    assert cc_from_mask(mask) == pytest.approx(100.0, abs=0.1)


def test_cc_from_mask_clear(tmp_path):
    mask = tmp_path / "scene_mask.tif"
    mask.write_bytes(_mask_tif(np.zeros((_SIZE, _SIZE), dtype=np.uint8)))
    assert cc_from_mask(mask) == pytest.approx(0.0, abs=0.1)


# ── decode_cloud_mask ────────────────────────────────────────────────────────

def test_decode_cloud_mask_binary_clear():
    """Binary QA60-style mask: 0 → not cloud."""
    mask = np.zeros((_SIZE, _SIZE), dtype=np.uint16)
    decoded = decode_cloud_mask(mask)
    assert not decoded.any()


def test_decode_cloud_mask_binary_cloudy():
    """Binary QA60-style mask: nonzero → cloud."""
    mask = np.ones((_SIZE, _SIZE), dtype=np.uint16)
    decoded = decode_cloud_mask(mask)
    assert decoded.all()


def test_decode_cloud_mask_raw_qa_pixel_clear_land():
    """Landsat C2 QA_PIXEL 'clear land' value (21824) must NOT be cloud.

    Regression test for P1-7: a naive `.astype(bool)` on this raw bitmask
    value (nonzero) previously flagged 100% of every raw-QA_PIXEL scene as
    cloudy, silently zeroing out shoreline extraction for entire Landsat
    batches (all of L8/L9 in this project, tile 224087).
    """
    mask = np.full((_SIZE, _SIZE), 21824, dtype=np.uint16)
    decoded = decode_cloud_mask(mask)
    assert not decoded.any(), "clear-land QA_PIXEL value misclassified as cloud"


def test_decode_cloud_mask_raw_qa_pixel_cloud_bit():
    """QA_PIXEL value with the 'cloud' bit (bit 3, value 8) set → cloud."""
    # Base clear-land value (21824) plus the cloud bit (bit 3 = 8).
    mask = np.full((_SIZE, _SIZE), 21824 | 8, dtype=np.uint16)
    decoded = decode_cloud_mask(mask)
    assert decoded.all()


# ── filter_scenes ─────────────────────────────────────────────────────────────

def test_filter_scenes_splits_valid_rejected(tmp_path):
    """filter_scenes separates scenes below/above max_cc threshold and writes CSV."""
    raw_dir = tmp_path / "raw"
    site, sensor = "necochea", "S2"
    ms_dir   = raw_dir / site / sensor / "ms"
    mask_dir = raw_dir / site / sensor / "mask"
    ms_dir.mkdir(parents=True)
    mask_dir.mkdir(parents=True)

    # Clear water scene → valid
    clear = np.zeros((_BANDS, _SIZE, _SIZE), dtype=np.uint16)
    clear[2] = 600   # Red  < _RED_MIN
    clear[3] = 300   # NIR  < _NIR_MIN
    (ms_dir   / "2022-03-01_ms.tif"  ).write_bytes(_ms_tif(clear))
    (mask_dir / "2022-03-01_mask.tif").write_bytes(_mask_tif(np.zeros((_SIZE, _SIZE), dtype=np.uint8)))

    # All-cloud scene → rejected
    cloud = np.full((_BANDS, _SIZE, _SIZE), 2500, dtype=np.uint16)
    cloud[3] = 2000  # NIR high
    (ms_dir   / "2022-04-01_ms.tif"  ).write_bytes(_ms_tif(cloud))
    (mask_dir / "2022-04-01_mask.tif").write_bytes(_mask_tif(np.ones((_SIZE, _SIZE), dtype=np.uint8)))

    qa_dir = tmp_path / "qa"
    valid, rejected = filter_scenes(raw_dir, site, sensor, max_cc=15.0, qa_dir=qa_dir)

    assert len(valid) == 1
    assert len(rejected) == 1
    assert "2022-03-01" in valid[0].name
    assert "2022-04-01" in rejected[0].name
    assert (qa_dir / "valid_scenes.csv").exists()


# ── coregistration ────────────────────────────────────────────────────────────

def test_coregistration_synthetic_shift():
    """estimate_shift must detect a 2-pixel shift with error < 0.5 px.

    Strategy: shift the reference by a known (row, col) offset to create the
    target, then verify the detected correction cancels the offset.
    """
    rng = np.random.default_rng(42)
    # Structured data (not flat) so phase correlation has signal
    ref = rng.integers(500, 3000, (_BANDS, 64, 64), dtype=np.uint16)

    true_row, true_col = 2.0, -2.0
    # target = ref displaced by (true_row, true_col)
    target = apply_shift(ref, true_row, true_col).astype(np.uint16)

    # The correction returned by estimate_shift should cancel the displacement
    row_corr, col_corr = estimate_shift(target, ref)

    assert abs(row_corr - (-true_row)) < 0.5, (
        f"row correction error: got {row_corr:.3f}, expected {-true_row}"
    )
    assert abs(col_corr - (-true_col)) < 0.5, (
        f"col correction error: got {col_corr:.3f}, expected {-true_col}"
    )


# ── harmonization ─────────────────────────────────────────────────────────────

def test_harmonize_identity():
    """L8 → L8 must return the original array unchanged (exact equality)."""
    rng = np.random.default_rng(0)
    data = rng.integers(0, 10_000, (_BANDS, 32, 32), dtype=np.uint16)
    result = harmonize(data, "L8", "L8")
    np.testing.assert_array_equal(result, data)


def test_harmonize_l8_to_s2_shape_dtype():
    """L8 → S2 must preserve shape and dtype."""
    rng = np.random.default_rng(1)
    data = rng.integers(500, 5_000, (_BANDS, 32, 32), dtype=np.uint16)
    result = harmonize(data, "L8", "S2")
    assert result.shape == data.shape
    assert result.dtype == data.dtype


def test_harmonize_roundtrip():
    """L8 → S2 → L8 roundtrip must stay within ±50 DN (0.5 % reflectance)."""
    rng = np.random.default_rng(2)
    original = rng.integers(500, 5_000, (_BANDS, 32, 32), dtype=np.uint16)
    s2 = harmonize(original, "L8", "S2")
    recovered = harmonize(s2, "S2", "L8")
    diff = np.abs(recovered.astype(np.int32) - original.astype(np.int32))
    assert diff.max() <= 50, f"roundtrip max error: {diff.max()} DN"


def test_harmonize_unsupported_pair():
    """Unsupported sensor pair must raise ValueError."""
    data = np.zeros((_BANDS, 4, 4), dtype=np.uint16)
    with pytest.raises(ValueError, match="Unsupported"):
        harmonize(data, "L5", "S2")


# ── prepare_scene (orchestrator) ─────────────────────────────────────────────

def _make_scene_dir(root: "Path", stem: str, data: np.ndarray, mask: np.ndarray) -> "Path":
    """Writes ms.tif + mask.tif under root/{ms,mask}/ and returns ms_path."""
    ms_dir   = root / "ms"
    mask_dir = root / "mask"
    ms_dir.mkdir(parents=True, exist_ok=True)
    mask_dir.mkdir(parents=True, exist_ok=True)
    ms_path   = ms_dir   / f"{stem}_ms.tif"
    mask_path = mask_dir / f"{stem}_mask.tif"
    ms_path.write_bytes(_ms_tif(data))
    mask_path.write_bytes(_mask_tif(mask))
    return ms_path


def _minimal_cfg(tmp_path, *, coregistration=False, harmonization=False):
    """Returns a minimal PipelineConfig using pytest's tmp_path."""
    from src.config import AOI, Period, PipelineConfig, SensorConfig
    aoi_path = tmp_path / "aoi.geojson"
    aoi_path.write_text('{"type":"FeatureCollection","features":[]}')
    return PipelineConfig(
        aoi=AOI(geojson=str(aoi_path)),
        period=Period(start="2022-01-01", end="2023-01-01"),
        sensors={"sentinel2": SensorConfig(max_cloud_pct=15)},
        preprocess={"coregistration": coregistration, "inter_sensor_harmonization": harmonization},
        superresolution={}, indices={"compute": ["mndwi"], "primary": "mndwi"},
        extraction={}, transects={}, changes={}, validation={},
    )


def test_prepare_scene_returns_expected_keys(tmp_path):
    """prepare_scene must return dict with required keys."""
    data = np.zeros((_BANDS, _SIZE, _SIZE), dtype=np.uint16)
    data[1] = 1500   # Green > NIR → water pixels
    data[3] = 500    # NIR
    mask = np.zeros((_SIZE, _SIZE), dtype=np.uint8)
    ms_path = _make_scene_dir(tmp_path, "2022-03-01", data, mask)

    cfg = _minimal_cfg(tmp_path)
    result = prepare_scene(ms_path, cfg)

    assert set(result.keys()) == {"array", "cloud_mask", "initial_water_mask", "transform", "crs", "metadata"}
    assert result["array"].shape == (_BANDS, _SIZE, _SIZE)
    assert result["cloud_mask"].shape == (_SIZE, _SIZE)
    assert result["initial_water_mask"].shape == (_SIZE, _SIZE)


def test_prepare_scene_water_mask(tmp_path):
    """initial_water_mask must be True where green > nir (NDWI > 0)."""
    data = np.zeros((_BANDS, _SIZE, _SIZE), dtype=np.uint16)
    data[1] = 1500   # Green — all pixels are "water"
    data[3] = 500    # NIR
    mask = np.zeros((_SIZE, _SIZE), dtype=np.uint8)
    ms_path = _make_scene_dir(tmp_path, "2022-03-01", data, mask)

    cfg = _minimal_cfg(tmp_path)
    result = prepare_scene(ms_path, cfg)

    assert result["initial_water_mask"].all(), "all water pixels must be flagged"
    assert not result["cloud_mask"].any(), "clear water scene must have no clouds"


def test_prepare_scene_raw_qa_pixel_mask_not_all_cloud(tmp_path):
    """Regression for P1-7: a clear scene with a raw QA_PIXEL mask.tif must
    NOT come out fully cloud-masked (which previously zeroed out every L8/L9
    scene on WRS tile 224087 — see docs/plan_code_review_fixes.md).
    """
    data = np.zeros((_BANDS, _SIZE, _SIZE), dtype=np.uint16)
    data[1] = 1500   # Green — water-like, but irrelevant to cloud detection here
    data[3] = 500    # NIR
    mask = np.full((_SIZE, _SIZE), 21824, dtype=np.uint16)  # QA_PIXEL clear land
    ms_path = _make_scene_dir(tmp_path, "2013-04-13", data, mask)

    cfg = _minimal_cfg(tmp_path)
    result = prepare_scene(ms_path, cfg)

    assert not result["cloud_mask"].any(), (
        "raw QA_PIXEL clear-land mask must not be decoded as all-cloud"
    )


def test_prepare_scene_cloud_pixels_flagged(tmp_path):
    """prepare_scene must flag cloud pixels in combined cloud_mask."""
    data = np.zeros((_BANDS, _SIZE, _SIZE), dtype=np.uint16)
    # Cloud-like values
    data[0] = 2500   # Blue
    data[1] = 2400   # Green
    data[2] = 2200   # Red   > _RED_MIN
    data[3] = 2000   # NIR   > _NIR_MIN
    mask = np.zeros((_SIZE, _SIZE), dtype=np.uint8)
    ms_path = _make_scene_dir(tmp_path, "2022-04-01", data, mask)

    cfg = _minimal_cfg(tmp_path)
    result = prepare_scene(ms_path, cfg)

    assert result["cloud_mask"].all(), "all-cloud scene must be fully masked"
