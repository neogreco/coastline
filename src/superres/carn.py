"""CARN (Cascading Residual Network) super-resolution model.

Ahn et al. 2018 — "Fast, Accurate, and Lightweight Super-Resolution with
Cascading Residual Network". Adapted for multi-band satellite imagery.

Architecture differences vs DSen2Net:
  - Cascading residual blocks: each residual unit receives the concatenation
    of all previous unit outputs (not just the immediate predecessor).
  - 1×1 fusion convs to keep channel count constant despite concatenation.
  - Global bicubic residual at output level.
  - Lighter than DSen2Net (~800 K params vs ~1.18 M) at equivalent capacity.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

log = logging.getLogger(__name__)

_DN_MAX = 10_000.0


# ── Model ─────────────────────────────────────────────────────────────────────

class _ResUnit(nn.Module):
    def __init__(self, ch: int) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(ch, ch, 3, 1, 1),
            nn.ReLU(inplace=True),
            nn.Conv2d(ch, ch, 3, 1, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.net(x)


class _CascadeBlock(nn.Module):
    """Within-block cascading: each unit receives all previous unit outputs."""

    def __init__(self, ch: int, n_units: int = 3) -> None:
        super().__init__()
        self.units = nn.ModuleList([_ResUnit(ch) for _ in range(n_units)])
        # 1×1 fuse: after unit i the input to fuse is (i+2) feature maps
        self.fuse = nn.ModuleList([
            nn.Conv2d((i + 2) * ch, ch, 1)
            for i in range(n_units)
        ])

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        feats = [x]
        out = x
        for unit, fuse in zip(self.units, self.fuse):
            out = unit(out)
            feats.append(out)
            out = fuse(torch.cat(feats, dim=1))
        return out


class CARNNet(nn.Module):
    """Cascading Residual Network for single-image super-resolution.

    Parameters
    ----------
    in_channels : spectral bands (e.g. 6 for S2 Blue/Green/Red/NIR/SWIR1/SWIR2).
    ch          : feature channels (default 64).
    scale       : integer upsampling factor (default 2 → 10 m to 5 m).
    n_blocks    : cascading blocks (default 3).
    n_units     : residual units per block (default 3).
    """

    def __init__(
        self,
        in_channels: int = 6,
        ch: int = 64,
        scale: int = 2,
        n_blocks: int = 3,
        n_units: int = 3,
    ) -> None:
        super().__init__()
        self._scale = scale
        self.head = nn.Conv2d(in_channels, ch, 3, 1, 1)
        self.body = nn.Sequential(*[_CascadeBlock(ch, n_units) for _ in range(n_blocks)])
        # Sub-pixel upsampling: ch → in_channels × scale²
        self.tail = nn.Sequential(
            nn.Conv2d(ch, in_channels * scale * scale, 3, 1, 1),
            nn.PixelShuffle(scale),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Global bicubic residual (Ahn et al. §3.4)
        up = F.interpolate(x, scale_factor=self._scale, mode="bicubic", align_corners=False)
        feat = self.head(x)
        feat = self.body(feat)
        return torch.clamp(self.tail(feat) + up, 0.0, 1.0)


# ── Device helpers ────────────────────────────────────────────────────────────

def _best_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


# ── Public API ────────────────────────────────────────────────────────────────

def load_carn(
    weights_path: Path | None,
    in_channels: int = 6,
    scale: int = 2,
) -> CARNNet | None:
    """Load CARNNet from *weights_path*.  Returns None if weights not found."""
    net = CARNNet(in_channels=in_channels, scale=scale)
    if weights_path is None or not Path(weights_path).exists():
        log.warning(
            "CARN weights not found at %s — run: python scripts/train_carn.py",
            weights_path,
        )
        return None
    state = torch.load(weights_path, map_location="cpu", weights_only=True)
    net.load_state_dict(state)
    net.eval()
    device = _best_device()
    net.to(device)
    n_params = sum(p.numel() for p in net.parameters())
    log.info("CARNNet loaded from %s  params=%s  device=%s", weights_path, f"{n_params:,}", device)
    return net


def apply_carn(net: CARNNet, array: np.ndarray) -> np.ndarray:
    """Upsample a (C, H, W) uint16 array with CARNNet, return (C, H*s, W*s) uint16."""
    device = next(net.parameters()).device
    x = torch.from_numpy(array.astype(np.float32) / _DN_MAX).unsqueeze(0).to(device)
    with torch.no_grad():
        y = net(x)
    return (y.squeeze(0).cpu().numpy() * _DN_MAX).clip(0, 65535).astype(np.uint16)
