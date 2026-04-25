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
from src.preprocess.cloud_mask import filter_scenes, spectral_mask_array
from src.preprocess.coregister import coregister
from src.preprocess.harmonize import harmonize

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

    # ── 1. Load scene and QA60 mask ──────────────────────────────────────────
    with rasterio.open(img_path) as src:
        data      = src.read()
        transform = src.transform
        crs       = str(src.crs)

    # Stack SWIR bands from the companion swir.tif (B11 = SWIR1, B12 = SWIR2).
    # Replaces band 4 (s2cloudless) so the final layout matches _BANDS in extract.py:
    #   [0=B2/blue, 1=B3/green, 2=B4/red, 3=B8/NIR, 4=B11/SWIR1, 5=B12/SWIR2]
    swir_path = img_path.parent.parent / "swir" / img_path.name.replace("_ms", "_swir")
    if swir_path.exists():
        with rasterio.open(swir_path) as src:
            swir_data = src.read()   # (1, H, W) for B11-only; (2, H, W) after B12 added
        data = np.concatenate([data[:4], swir_data], axis=0)
    else:
        log.warning("swir.tif not found for %s — MNDWI/AWEInsh will use wrong band", img_path.name)

    stem = img_path.stem.replace("_ms", "")
    mask_path = img_path.parent.parent / "mask" / f"{stem}_mask.tif"

    if mask_path.exists():
        with rasterio.open(mask_path) as src:
            qa60 = src.read(1).astype(bool)
    else:
        log.warning("No QA60 mask found for %s — using spectral only", img_path.name)
        qa60 = np.zeros(data.shape[1:], dtype=bool)

    # ── 2. Combined cloud mask ────────────────────────────────────────────────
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

    # ── 3. Coregistration ─────────────────────────────────────────────────────
    coregistered = False
    shift_px: float = 0.0

    if preprocess_cfg.get("coregistration", False):
        if reference_path is not None:
            data, info = coregister(img_path, reference_path)
            coregistered = True
            shift_px = info["shift_magnitude_px"]
        else:
            log.warning(
                "coregistration=true but no reference_path given for %s — skipping",
                img_path.name,
            )

    # ── 4. Harmonization ──────────────────────────────────────────────────────
    harmonized = False
    if preprocess_cfg.get("inter_sensor_harmonization", False):
        data = harmonize(data, source_sensor, target_sensor)
        harmonized = True

    # ── 5. Initial water mask (NDWI > 0 ↔ green > nir) ──────────────────────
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
