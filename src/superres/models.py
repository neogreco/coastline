"""Model factory for super-resolution.

Usage::

    model = load_model("bicubic", scale=4)
    hi_array = model(lo_array)   # (C, H, W) uint16 → (C, 4H, 4W) uint16

Available names: "none" | "identity" | "bicubic" | "dsen2"
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

log = logging.getLogger(__name__)


class _SuperResModel(Protocol):
    def __call__(self, array: np.ndarray) -> np.ndarray: ...


class _IdentityModel:
    """Pass-through — returns the input array unchanged."""

    def __call__(self, array: np.ndarray) -> np.ndarray:
        return array


class _BicubicModel:
    """Per-band bicubic upsampling via OpenCV."""

    def __init__(self, scale: int) -> None:
        self.scale = scale

    def __call__(self, array: np.ndarray) -> np.ndarray:
        bands, h, w = array.shape
        out = np.empty((bands, h * self.scale, w * self.scale), dtype=array.dtype)
        for i in range(bands):
            out[i] = cv2.resize(
                array[i],
                (w * self.scale, h * self.scale),
                interpolation=cv2.INTER_CUBIC,
            )
        return out


class _DSen2Wrapper:
    def __init__(self, net, scale: int) -> None:
        from .dsen2 import apply_dsen2
        self._net = net
        self._scale = scale
        self._apply = apply_dsen2

    def __call__(self, array: np.ndarray) -> np.ndarray:
        return self._apply(self._net, array)


def load_model(
    name: str,
    weights_path: Path | str | None = None,
    in_channels: int = 5,
    scale: int = 4,
) -> _SuperResModel:
    """Return a callable ``model(array) -> array`` for super-resolution.

    Parameters
    ----------
    name:
        Model identifier: ``"none"``/``"identity"`` (pass-through),
        ``"bicubic"``, or ``"dsen2"``.
    weights_path:
        Path to pretrained weights for ``"dsen2"``.  When absent the model
        falls back to bicubic upsampling with a warning.
    in_channels:
        Number of spectral bands — used only by ``"dsen2"``.
    scale:
        Integer spatial upsampling factor.
    """
    if name in ("none", "identity"):
        return _IdentityModel()

    if name == "bicubic":
        return _BicubicModel(scale)

    if name == "dsen2":
        from .dsen2 import load_dsen2
        net = load_dsen2(
            Path(weights_path) if weights_path else None,
            in_channels=in_channels,
            scale=scale,
        )
        if net is None:
            log.warning("DSen2 unavailable — falling back to bicubic (scale=%d).", scale)
            return _BicubicModel(scale)
        return _DSen2Wrapper(net, scale)

    if name == "carn":
        from .carn import load_carn, apply_carn

        class _CARNWrapper:
            def __init__(self, net, apply_fn) -> None:
                self._net = net
                self._apply = apply_fn

            def __call__(self, array: np.ndarray) -> np.ndarray:
                return self._apply(self._net, array)

        net = load_carn(
            Path(weights_path) if weights_path else None,
            in_channels=in_channels,
            scale=scale,
        )
        if net is None:
            log.warning("CARN unavailable — falling back to bicubic (scale=%d).", scale)
            return _BicubicModel(scale)
        return _CARNWrapper(net, apply_carn)

    raise ValueError(
        f"Unknown super-resolution model: '{name}'. "
        "Valid options: none, identity, bicubic, dsen2, carn."
    )
