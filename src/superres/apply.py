"""Apply super-resolution to scene dicts or a directory of preprocessed scenes."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

import cv2
import numpy as np
import rasterio
from affine import Affine

from .models import load_model

log = logging.getLogger(__name__)


def _scale_transform(transform: Affine, scale: int) -> Affine:
    """Divide pixel size by scale, keeping the upper-left corner fixed."""
    return Affine(
        transform.a / scale,
        transform.b,
        transform.c,
        transform.d,
        transform.e / scale,
        transform.f,
    )


def _nn_upsample(mask: np.ndarray, scale: int) -> np.ndarray:
    """Nearest-neighbour upsample a 2-D array (preserves binary semantics)."""
    h, w = mask.shape
    return cv2.resize(
        mask.astype(np.uint8),
        (w * scale, h * scale),
        interpolation=cv2.INTER_NEAREST,
    ).astype(mask.dtype)


def upsample_scene(
    scene: dict,
    model_name: str = "bicubic",
    scale: int = 4,
    weights_path: Path | None = None,
) -> dict:
    """Return a new scene dict with array and masks spatially upsampled.

    The ``array`` field is upsampled with the chosen model; ``cloud_mask``
    and ``initial_water_mask`` are upsampled with nearest-neighbour to
    preserve their binary semantics.  All other fields are copied unchanged.

    Parameters
    ----------
    scene:
        Scene dict with at minimum ``array`` (C, H, W) uint16, ``cloud_mask``
        (H, W) bool, and ``transform`` Affine.
    model_name:
        Super-resolution model: ``"none"``, ``"bicubic"``, or ``"dsen2"``.
    scale:
        Integer upsampling factor.
    weights_path:
        Path to pretrained weights (required for ``"dsen2"``).
    """
    if model_name in ("none", "identity"):
        return scene

    in_channels = scene["array"].shape[0]
    model = load_model(model_name, weights_path=weights_path, in_channels=in_channels, scale=scale)

    hi_array = model(scene["array"])
    hi_cloud = _nn_upsample(scene["cloud_mask"], scale)
    hi_transform = _scale_transform(scene["transform"], scale)

    out = {**scene, "array": hi_array, "cloud_mask": hi_cloud, "transform": hi_transform}
    if "initial_water_mask" in scene:
        out["initial_water_mask"] = _nn_upsample(scene["initial_water_mask"], scale)
    return out


def upsample_scenes(input_dir: Path, output_dir: Path, cfg) -> int:
    """Apply SR to every ``*_ms.tif`` in *input_dir*, writing results to *output_dir*.

    Skips scenes whose output already exists.  Copies cloud and metadata
    sidecar files alongside each upsampled ms.tif.

    Returns the number of scenes newly upsampled.
    """
    sr_cfg = cfg.superresolution
    if not sr_cfg.get("enabled", False):
        log.info("superresolution disabled — skipping upsample_scenes.")
        return 0

    model_name = sr_cfg.get("model", "bicubic")
    scale = int(sr_cfg.get("factor", 4))
    weights_path = sr_cfg.get("weights_path")
    if weights_path:
        weights_path = Path(weights_path)

    ms_files = sorted(input_dir.glob("*_ms.tif"))
    if not ms_files:
        log.warning("No *_ms.tif files found in %s", input_dir)
        return 0

    # Load model once (reads weights once, bicubic has no overhead)
    with rasterio.open(ms_files[0]) as src:
        in_channels = src.count
    model = load_model(model_name, weights_path=weights_path, in_channels=in_channels, scale=scale)

    output_dir.mkdir(parents=True, exist_ok=True)
    n = 0

    for ms_path in ms_files:
        stem = ms_path.stem.replace("_ms", "")
        out_ms = output_dir / f"{stem}_ms.tif"
        if out_ms.exists():
            log.info("skip %s (already upsampled)", stem)
            continue

        with rasterio.open(ms_path) as src:
            data = src.read()
            transform = src.transform
            crs = str(src.crs)
            dtype = src.dtypes[0]

        if data.shape[0] != in_channels:
            log.warning(
                "skip %s: band count mismatch (%d vs expected %d)",
                stem, data.shape[0], in_channels,
            )
            continue

        hi = model(data)
        hi_transform = _scale_transform(transform, scale)
        bands, h, w = hi.shape

        with rasterio.open(
            out_ms, "w",
            driver="GTiff", height=h, width=w, count=bands,
            dtype=dtype, crs=crs, transform=hi_transform,
            compress="deflate",
        ) as dst:
            dst.write(hi)

        # Cloud mask — nearest-neighbour upsample
        cloud_path = ms_path.parent / f"{stem}_cloud.tif"
        if cloud_path.exists():
            with rasterio.open(cloud_path) as src:
                cloud = src.read(1)
            hi_cloud = cv2.resize(
                cloud,
                (cloud.shape[1] * scale, cloud.shape[0] * scale),
                interpolation=cv2.INTER_NEAREST,
            )
            out_cloud = output_dir / f"{stem}_cloud.tif"
            with rasterio.open(
                out_cloud, "w",
                driver="GTiff", height=hi_cloud.shape[0], width=hi_cloud.shape[1], count=1,
                dtype="uint8", crs=crs, transform=hi_transform,
            ) as dst:
                dst.write(hi_cloud[np.newaxis])

        # Metadata JSON unchanged
        meta_src = ms_path.parent / f"{stem}_meta.json"
        meta_dst = output_dir / f"{stem}_meta.json"
        if meta_src.exists() and not meta_dst.exists():
            shutil.copy2(meta_src, meta_dst)

        log.info(
            "upsampled %s: %d bands  %dx%d → %dx%d  (model=%s, scale=%d×)",
            stem, bands, data.shape[1], data.shape[2], h, w, model_name, scale,
        )
        n += 1

    log.info("superres batch done: %d scenes upsampled to %s", n, output_dir)
    return n
