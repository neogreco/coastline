"""Cloud detection and filtering for Sentinel-2 images.

QA60 (CoastSat's mask) systematically underestimates clouds over coastal water.
This module adds a spectral cloud estimate and generates the list of valid scenes
consumed by downstream pipeline stages.

See: docs/hallazgo_qa60_cloud_masking.md
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

log = logging.getLogger(__name__)

# Empirical cloud thresholds in reflectance [0, 1].
# See docs/hallazgo_qa60_cloud_masking.md for physical justification.
# Equivalent to the former uint16 values (1800 / 10000 = 0.18, 1200 / 10000 = 0.12)
# but expressed in a sensor-agnostic scale so both S2 (×10000) and Landsat ([0,1])
# can be handled by normalizing first.
_RED_REFL_MIN: float = 0.18
_NIR_REFL_MIN: float = 0.12
_BLUE_GREEN_RATIO: float = 0.85

# Band order in CoastSat raw ms.tif: 0=Blue, 1=Green, 2=Red, 3=NIR, 4=s2cloudless
# After prepare_scene stacks swir.tif: 0=Blue, 1=Green, 2=Red, 3=NIR, 4=SWIR1(B11), 5=SWIR2(B12)
_BAND_BLUE = 0
_BAND_GREEN = 1
_BAND_RED = 2
_BAND_NIR = 3


def spectral_mask_array(data: np.ndarray) -> np.ndarray:
    """Returns per-pixel boolean cloud mask from a (bands, H, W) uint16 ×10000 array.

    Input must already be in the pipeline's canonical uint16 ×10000 format
    (i.e. after normalize_to_uint16 is applied in prepare_scene).
    True = cloud.
    """
    scale = 10_000.0
    blue  = data[_BAND_BLUE].astype(np.float32)  / scale
    green = data[_BAND_GREEN].astype(np.float32) / scale
    red   = data[_BAND_RED].astype(np.float32)   / scale
    nir   = data[_BAND_NIR].astype(np.float32)   / scale

    valid = (red > 0) & (nir > 0)
    return (
        valid
        & (red  > _RED_REFL_MIN)
        & (nir  > _NIR_REFL_MIN)
        & (blue >= green * _BLUE_GREEN_RATIO)
    )


def decode_cloud_mask(mask: np.ndarray) -> np.ndarray:
    """Decodes a raw CoastSat mask.tif band into a per-pixel boolean cloud mask.

    Auto-detects the mask format because CoastSat is inconsistent across
    sensors and processing batches:

    * **Binary mask** (most S2, some Landsat): 0 = clear, > 0 = cloud bit set.
      Decision rule: value > 0 → cloud.
    * **Raw QA_PIXEL bitmask** (Landsat C2, frequent in older batches): every
      pixel encodes multiple bits including "fill" or "water"; clear pixels
      are NOT zero, so a naive ``mask > 0`` marks ~100% of the scene as cloud.
      We extract bits 1=dilated cloud, 2=cirrus, 3=cloud, 4=shadow instead.
      Detection heuristic: > 90 % of pixels are non-zero AND mean value > 256
      (a binary mask cannot exceed 1 on average).

    This is the single source of truth for mask decoding — used both by
    ``cc_from_mask`` (QA reporting) and ``prepare_scene`` (the actual
    per-pixel mask consumed by shoreline extraction), so the two never
    disagree about what counts as "cloudy".

    Args:
        mask: raw mask band, shape (H, W).

    Returns:
        Boolean array (H, W); True = cloud or cloud shadow.
    """
    if mask.size == 0:
        return np.zeros(mask.shape, dtype=bool)

    nonzero_pct = (mask > 0).sum() / mask.size
    is_raw_bitmask = nonzero_pct > 0.90 and float(mask.mean()) > 256.0

    if is_raw_bitmask:
        cloud = (
            ((mask >> 1) & 1)
            | ((mask >> 2) & 1)
            | ((mask >> 3) & 1)
            | ((mask >> 4) & 1)
        )
        return cloud.astype(bool)

    return mask > 0


def cc_from_mask(mask_path: Path) -> float:
    """Fraction of pixels flagged as cloud or cloud shadow [0–100].

    See ``decode_cloud_mask`` for the format auto-detection logic.
    """
    with rasterio.open(mask_path) as src:
        mask = src.read(1)
    if mask.size == 0:
        return float("nan")

    cloud = decode_cloud_mask(mask)
    return float(cloud.sum() / mask.size * 100)


def cc_spectral(ms_path: Path) -> float:
    """Fraction of pixels classified as cloud by spectral heuristic [0–100].

    Distinguishes clouds from coastal water using the fact that NIR is very low
    over water even when turbid, while clouds have high NIR.
    Works on both S2 (uint16 ×10000) and Landsat (float32 [0,1]) raw ms.tif files.
    """
    from src.preprocess.sensor_adapter import detect_sensor, get_spec
    try:
        spec = get_spec(detect_sensor(ms_path))
        scale = spec.reflectance_scale
        nodata = spec.nodata
    except (ValueError, KeyError):
        scale = 10_000.0   # fallback: assume S2
        nodata = None

    with rasterio.open(ms_path) as src:
        data = src.read().astype(np.float32)

    if nodata is not None:
        data = np.where(np.isfinite(data), data, 0.0)

    blue  = data[_BAND_BLUE]  / scale
    green = data[_BAND_GREEN] / scale
    red   = data[_BAND_RED]   / scale
    nir   = data[_BAND_NIR]   / scale

    valid = (red > 0) & (nir > 0)
    n_valid = valid.sum()
    if n_valid == 0:
        return float("nan")

    cloud = (
        valid
        & (red   > _RED_REFL_MIN)
        & (nir   > _NIR_REFL_MIN)
        & (blue  >= green * _BLUE_GREEN_RATIO)
    )
    return float(cloud.sum() / n_valid * 100)


def filter_scenes(
    raw_dir: Path,
    site: str,
    sensor: str,
    max_cc: float,
    qa_dir: Path | None = None,
) -> tuple[list[Path], list[Path]]:
    """Evaluates all downloaded scenes and separates valid from rejected.

    Computes cc_from_mask (QA60) and cc_spectral for each scene.
    A scene is rejected if max(cc_from_mask, cc_spectral) > max_cc.

    Writes the full report to qa_dir/escenas_validas.csv.

    Returns:
        valid:    list of accepted ms_paths
        rejected: list of rejected ms_paths
    """
    ms_dir   = raw_dir / site / sensor / "ms"
    mask_dir = raw_dir / site / sensor / "mask"

    ms_paths = sorted(ms_dir.glob("*_ms.tif"))
    if not ms_paths:
        log.warning("No images found in %s", ms_dir)
        return [], []

    records: list[dict] = []
    for ms_path in ms_paths:
        stem = ms_path.stem.replace("_ms", "")
        mask_path = mask_dir / f"{stem}_mask.tif"
        date = "-".join(stem.split("-")[:3])

        if not mask_path.exists():
            log.warning("No mask for %s — skipping", ms_path.name)
            continue

        cc_m = cc_from_mask(mask_path)
        cc_s = cc_spectral(ms_path)
        cc_max = max(cc_m, cc_s)
        status = "valid" if cc_max <= max_cc else "rejected"

        if status == "rejected":
            log.info("Rejected %s  (cc_mask=%.1f%%  cc_spec=%.1f%%)", date, cc_m, cc_s)

        records.append({
            "date": date,
            "sensor": sensor,
            "ms_path": str(ms_path),
            "cc_mask": round(cc_m, 2),
            "cc_spectral": round(cc_s, 2),
            "cc_max": round(cc_max, 2),
            "qa60_miss": round(max(0.0, cc_s - cc_m), 2),
            "status": status,
        })

    df = pd.DataFrame(records).sort_values("date").reset_index(drop=True)

    if qa_dir is not None:
        qa_dir.mkdir(parents=True, exist_ok=True)
        out_csv = qa_dir / "valid_scenes.csv"
        # Append per-sensor records into a single multi-sensor CSV.
        # Each call rewrites only the rows for `sensor`, preserving previously
        # written rows for other sensors so the file ends as a complete audit
        # of every sensor that ran during the stage.
        if out_csv.exists():
            try:
                old = pd.read_csv(out_csv)
                if "sensor" in old.columns:
                    old = old[old["sensor"] != sensor]
                else:
                    old = old.iloc[0:0]            # legacy file: drop, no sensor col
                df = pd.concat([old, df], ignore_index=True).sort_values(
                    ["sensor", "date"]
                ).reset_index(drop=True)
            except Exception as e:                                       # noqa: BLE001
                log.warning("Could not merge with existing %s (%s) — overwriting",
                            out_csv.name, e)
        df.to_csv(out_csv, index=False)
        log.info("Report saved to %s (sensor=%s, %d rows total)",
                 out_csv, sensor, len(df))

    valid    = [Path(r["ms_path"]) for r in records if r["status"] == "valid"]
    rejected = [Path(r["ms_path"]) for r in records if r["status"] == "rejected"]

    log.info(
        "Cloud filter (%s/%s): %d valid, %d rejected (threshold=%.0f%%)",
        site, sensor, len(valid), len(rejected), max_cc,
    )
    return valid, rejected


def select_best_per_month(valid: list[Path], qa_csv: Path) -> list[Path]:
    """From a list of valid ms_paths, keep one scene per calendar month.

    Selects the scene with the lowest cc_max for each (year, month) pair,
    using the QA CSV written by filter_scenes.  Scenes not present in the CSV
    are kept as-is (preserves safety when the CSV is stale).

    Returns a sorted list of selected paths.
    """
    if not qa_csv.exists() or not valid:
        return valid

    df = pd.read_csv(qa_csv)
    path_to_cc: dict[str, float] = dict(zip(df["ms_path"], df["cc_max"]))

    monthly: dict[tuple[int, int], tuple[float, Path]] = {}
    unmatched: list[Path] = []

    for p in valid:
        cc = path_to_cc.get(str(p))
        if cc is None:
            unmatched.append(p)
            continue
        date_str = "-".join(p.stem.split("-")[:3])
        try:
            dt = pd.to_datetime(date_str)
        except Exception:
            unmatched.append(p)
            continue
        key = (dt.year, dt.month)
        if key not in monthly or cc < monthly[key][0]:
            monthly[key] = (cc, p)

    selected = sorted([v for _, v in monthly.values()]) + sorted(unmatched)
    log.info(
        "Monthly selection: %d scenes → %d (one best per month)",
        len(valid), len(selected),
    )
    return selected
