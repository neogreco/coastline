"""Satellite image preprocessing module.

Stages:
  1. Cloud filtering    — cloud_mask.filter_scenes()  ← implemented
  2. Coregistration     — coregister.coregister()     ← implemented
  3. Harmonization      — harmonize.harmonize()       ← implemented (multi-sensor only)

High-level entry point: prepare_scene()
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import rasterio

from src.config import PipelineConfig
from src.preprocess.cloud_mask import decode_cloud_mask, filter_scenes, spectral_mask_array
from src.preprocess.coregister import coregister, estimate_shift, apply_shift
from src.preprocess.harmonize import harmonize
from src.preprocess.sensor_adapter import get_spec, normalize_to_uint16

log = logging.getLogger(__name__)

# Band indices in CoastSat ms.tif
_BAND_GREEN = 1
_BAND_NIR   = 3

__all__ = ["filter_scenes", "coregister", "harmonize", "prepare_scene"]


def prepare_scene(
    img_path: Path,
    cfg: PipelineConfig,
    reference_path: Path | None = None,
    source_sensor: str = "S2",
    target_sensor: str = "S2",
) -> dict:
    """Prepares a single scene for shoreline extraction.

    Applies (in order, controlled by cfg.preprocess flags):
      1. Cloud mask   — always computed; combines QA60 + spectral heuristic
      2. Coregistration — if cfg.preprocess['coregistration'] and reference_path given
      3. Harmonization  — if cfg.preprocess['inter_sensor_harmonization']

    Args:
        img_path:        Path to *_ms.tif (CoastSat output).
        cfg:             Pipeline configuration.
        reference_path:  Reference ms.tif for coregistration (optional).
        source_sensor:   Sensor of img_path: "S2" | "L8" | "L9".
        target_sensor:   Target radiometry for harmonization (default "S2").

    Returns dict with:
        array               — ndarray (bands, H, W) uint16, processed
        cloud_mask          — bool ndarray (H, W), True = cloudy pixel
        initial_water_mask  — bool ndarray (H, W), True = likely water (NDWI > 0)
        metadata            — dict: img_path, cc_mask_pct, cc_spectral_pct,
                              coregistered, shift_px, harmonized, sensor
    """
    preprocess_cfg = cfg.preprocess

    # ── 1. Load scene and normalize to uint16 ×10000 ─────────────────────────
    with rasterio.open(img_path) as src:
        data      = src.read()
        transform = src.transform
        crs       = str(src.crs)

    stem = img_path.stem.replace("_ms", "")

    spec = get_spec(source_sensor)
    data = normalize_to_uint16(data, spec)

    # ── 2. Coregistration (on ms bands, before SWIR stack) ───────────────────
    # Must run before stacking SWIR so the NIR band index is stable.
    # We estimate the shift from ms, then apply the same shift to SWIR.
    coregistered = False
    shift_px: float = 0.0
    row_shift = col_shift = 0.0

    if preprocess_cfg.get("coregistration", False):
        if reference_path is not None:
            try:
                with rasterio.open(reference_path) as src:
                    ref_data = src.read()
                row_shift, col_shift = estimate_shift(data, ref_data)
                shift_px = float(np.hypot(row_shift, col_shift))
                max_val = float(np.iinfo(data.dtype).max)
                data = np.clip(
                    apply_shift(data, row_shift, col_shift), 0, max_val
                ).astype(data.dtype)
                coregistered = True
                log.info(
                    "Coregistration %s: shift=(%.2f px, %.2f px)  |Δ|=%.2f px",
                    img_path.name, row_shift, col_shift, shift_px,
                )
            except Exception as e:                                       # noqa: BLE001
                # One bad scene must not abort the whole stage; log and
                # continue uncoregistered. Sub-pixel extraction still works.
                log.warning(
                    "Coregistration failed for %s (%s: %s) — proceeding uncoregistered",
                    img_path.name, e.__class__.__name__, e,
                )
        else:
            log.warning(
                "coregistration=true but no reference_path given for %s — skipping",
                img_path.name,
            )

    # ── 3. Stack SWIR bands ───────────────────────────────────────────────────
    # S2:      load companion swir.tif → [B,G,R,NIR,SWIR1,SWIR2] (6 bands)
    # Landsat: SWIR1 already at band-4 in ms.tif; no SWIR2 available → 5 bands
    if spec.swir_in_companion:
        swir_path = img_path.parent.parent / "swir" / img_path.name.replace("_ms", "_swir")
        if swir_path.exists():
            with rasterio.open(swir_path) as src:
                swir_data = src.read().astype(np.float64)
            if coregistered:
                swir_data = np.clip(
                    apply_shift(swir_data, row_shift, col_shift), 0, 65535
                )
            data = np.concatenate(
                [data[:4], swir_data.astype(data.dtype)], axis=0
            )
        else:
            log.warning(
                "swir.tif not found for %s (S2) — MNDWI/AWEInsh will use wrong band",
                img_path.name,
            )
    else:
        log.debug(
            "%s (%s): SWIR1 at band-4; no SWIR2 — AWEInsh will be skipped",
            img_path.name, source_sensor,
        )

    mask_path = img_path.parent.parent / "mask" / f"{stem}_mask.tif"

    if mask_path.exists():
        with rasterio.open(mask_path) as src:
            raw_mask = src.read(1)
        # decode_cloud_mask auto-detects binary QA60 vs raw Landsat C2 QA_PIXEL
        # bitmasks — a naive `.astype(bool)` here previously marked ~100% of
        # every raw-bitmask scene as cloudy (see docs/plan_code_review_fixes.md P1-7),
        # which silently zeroed out shoreline extraction for those scenes.
        qa60 = decode_cloud_mask(raw_mask)
    else:
        log.warning("No QA60 mask found for %s — using spectral only", img_path.name)
        qa60 = np.zeros(data.shape[1:], dtype=bool)

    # ── 4. Combined cloud mask ────────────────────────────────────────────────
    spectral = spectral_mask_array(data)
    cloud_mask = qa60 | spectral

    n_pixels = cloud_mask.size
    cc_mask_pct    = float(qa60.sum()    / n_pixels * 100)
    cc_spectral_pct = float(spectral.sum() / n_pixels * 100)

    log.info(
        "%s — cc_qa60=%.1f%%  cc_spectral=%.1f%%  combined=%.1f%%",
        img_path.name, cc_mask_pct, cc_spectral_pct,
        float(cloud_mask.sum() / n_pixels * 100),
    )

    # ── 5. Harmonization ──────────────────────────────────────────────────────
    harmonized = False
    if preprocess_cfg.get("inter_sensor_harmonization", False):
        try:
            data = harmonize(data, source_sensor, target_sensor)
            harmonized = True
        except ValueError as e:
            # Roy 2016 only covers L8/L9 ↔ S2; L5/L7 → S2 has no widely
            # validated coefficients. Skip rather than abort the stage.
            log.warning(
                "Harmonization skipped for %s (%s) — using native reflectance",
                img_path.name, e,
            )

    # ── 6. Initial water mask (NDWI > 0 ↔ green > nir) ──────────────────────
    green = data[_BAND_GREEN].astype(np.int32)
    nir   = data[_BAND_NIR].astype(np.int32)
    initial_water_mask = (green - nir) > 0

    return {
        "array":              data,
        "cloud_mask":         cloud_mask,
        "initial_water_mask": initial_water_mask,
        "transform":          transform,
        "crs":                crs,
        "metadata": {
            "img_path":         str(img_path),
            "cc_mask_pct":      round(cc_mask_pct, 2),
            "cc_spectral_pct":  round(cc_spectral_pct, 2),
            "coregistered":     coregistered,
            "shift_px":         round(shift_px, 3),
            "harmonized":       harmonized,
            "sensor":           source_sensor,
        },
    }
