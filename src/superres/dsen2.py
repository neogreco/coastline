"""DSen2-inspired residual CNN for Sentinel-2 single-image super-resolution.

Architecture: EDSR-style residual network with sub-pixel convolution (PixelShuffle)
for arbitrary integer scale factors. Input/output are (C, H, W) float32 tensors
normalised to [0, 1] (divide by _NORM_SCALE before inference, multiply after).

Reference: Lanaras et al. 2018 — "Super-Resolution of Sentinel-2 Images".
Adaptation: original DSen2 fuses 10 m + 20 m bands; this variant does SISR
(all bands at the same input resolution) for the 10 m → 2.5 m use-case.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

log = logging.getLogger(__name__)

_NORM_SCALE: float = 10_000.0   # S2 reflectance scale (DN → [0, 1])


class _ResBlock(nn.Module):
    def __init__(self, channels: int) -> None:
        super().__init__()
        self.block = nn.Sequential(
            nn.Conv2d(channels, channels, 3, padding=1, bias=False),
            nn.ReLU(inplace=True),
            nn.Conv2d(channels, channels, 3, padding=1, bias=False),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.block(x)


class DSen2Net(nn.Module):
    """Residual CNN for super-resolution of multi-spectral S2 imagery.

    Parameters
    ----------
    in_channels:
        Number of spectral bands (5 for standard S2, 6 if SWIR2 included).
    features:
        Number of feature maps in the residual body.
    n_blocks:
        Number of residual blocks.
    scale:
        Integer upsampling factor (e.g. 4 for 10 m → 2.5 m).
    """

    def __init__(
        self,
        in_channels: int = 5,
        features: int = 64,
        n_blocks: int = 8,
        scale: int = 4,
    ) -> None:
        super().__init__()
        self.scale = scale

        self.head = nn.Conv2d(in_channels, features, 3, padding=1)
        self.body = nn.Sequential(*[_ResBlock(features) for _ in range(n_blocks)])
        self.upsample = nn.Sequential(
            nn.Conv2d(features, features * (scale ** 2), 3, padding=1),
            nn.PixelShuffle(scale),
        )
        self.tail = nn.Conv2d(features, in_channels, 3, padding=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        head = self.head(x)
        body = self.body(head) + head
        up = self.upsample(body)
        return self.tail(up)


def load_dsen2(
    weights_path: Path | None,
    in_channels: int = 5,
    scale: int = 4,
) -> DSen2Net | None:
    """Instantiate DSen2Net and load pretrained weights if available.

    Returns None when the weights file is absent, signalling the caller to
    use a bicubic fallback instead.
    """
    net = DSen2Net(in_channels=in_channels, scale=scale)
    if weights_path is None or not Path(weights_path).exists():
        log.warning(
            "DSen2 weights not found at %s — bicubic fallback will be used.",
            weights_path,
        )
        return None
    state = torch.load(weights_path, map_location="cpu", weights_only=True)
    net.load_state_dict(state)
    net.eval()
    log.info("DSen2 weights loaded from %s", weights_path)
    return net


def apply_dsen2(net: DSen2Net, array: np.ndarray) -> np.ndarray:
    """Run DSen2Net on a (C, H, W) uint16 array.

    Returns a (C, H*scale, W*scale) uint16 array with values clamped to
    the valid S2 DN range [0, 65535].
    """
    x = torch.from_numpy(array.astype(np.float32) / _NORM_SCALE).unsqueeze(0)
    with torch.no_grad():
        y = net(x)
    y_np = y.squeeze(0).numpy()
    return np.clip(y_np * _NORM_SCALE, 0, 65535).astype(np.uint16)
