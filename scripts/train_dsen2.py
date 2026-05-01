"""Train DSen2Net on preprocessed Sentinel-2 scenes using Wald's protocol.

Wald's degradation model:
  - HR: original 10 m scene  (ground truth)
  - LR: HR downsampled 4× to 40 m (cv2 INTER_AREA — best for downscaling)
  - Model is trained to reconstruct HR from LR.
  - At inference the same model is applied to real 10 m → synthetic 2.5 m.

Output: models/dsen2_s2_weights.pth  (PyTorch state_dict)
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from src.superres.dsen2 import DSen2Net

PREPROCESSED = BASE / "data" / "processed" / "preprocessed"
WEIGHTS_OUT  = BASE / "models" / "dsen2_s2_weights.pth"

NORM_SCALE = 10_000.0

# Training hyper-parameters
PATCH_HR   = 64      # HR patch side in pixels
PATCH_LR   = PATCH_HR // 4
STRIDE_HR  = 32      # stride for patch extraction
BATCH_SIZE = 8
LR_INIT    = 1e-4
EPOCHS     = 60
SEED       = 42


# ── Dataset ───────────────────────────────────────────────────────────────────

def _downsample(arr: np.ndarray, scale: int) -> np.ndarray:
    """Downsample (C,H,W) float32 array by scale using INTER_AREA per band."""
    c, h, w = arr.shape
    out = np.empty((c, h // scale, w // scale), dtype=arr.dtype)
    for i in range(c):
        out[i] = cv2.resize(arr[i], (w // scale, h // scale), interpolation=cv2.INTER_AREA)
    return out


def _augment(lr: np.ndarray, hr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Random horizontal/vertical flip and 90° rotation."""
    if random.random() < 0.5:
        lr = lr[:, :, ::-1].copy()
        hr = hr[:, :, ::-1].copy()
    if random.random() < 0.5:
        lr = lr[:, ::-1, :].copy()
        hr = hr[:, ::-1, :].copy()
    k = random.randint(0, 3)
    if k:
        lr = np.rot90(lr, k, axes=(1, 2)).copy()
        hr = np.rot90(hr, k, axes=(1, 2)).copy()
    return lr, hr


class S2SRDataset(Dataset):
    def __init__(
        self,
        scene_paths: list[Path],
        in_channels: int,
        scale: int = 4,
        augment: bool = True,
    ) -> None:
        import rasterio
        self.scale   = scale
        self.augment = augment
        self.patches: list[np.ndarray] = []   # HR patches (C, PATCH_HR, PATCH_HR) float32

        skipped_bands = 0
        for p in scene_paths:
            with rasterio.open(p) as src:
                if src.count != in_channels:
                    skipped_bands += 1
                    continue
                data = src.read().astype(np.float32) / NORM_SCALE   # (C, H, W)

            c, h, w = data.shape
            if h < PATCH_HR or w < PATCH_HR:
                continue

            for y in range(0, h - PATCH_HR + 1, STRIDE_HR):
                for x in range(0, w - PATCH_HR + 1, STRIDE_HR):
                    patch = data[:, y:y + PATCH_HR, x:x + PATCH_HR]
                    if patch.mean() < 0.001:
                        continue
                    self.patches.append(patch)

        msg = f"  Dataset: {len(scene_paths)} scenes → {len(self.patches)} HR patches ({PATCH_HR}×{PATCH_HR}, stride {STRIDE_HR})"
        if skipped_bands:
            msg += f"  [{skipped_bands} scenes skipped — wrong band count]"
        print(msg)

    def __len__(self) -> int:
        return len(self.patches)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        hr = self.patches[idx]
        lr = _downsample(hr, self.scale)
        if self.augment:
            lr, hr = _augment(lr, hr)
        return torch.from_numpy(lr), torch.from_numpy(hr)


# ── Training loop ─────────────────────────────────────────────────────────────

def train(epochs: int, batch_size: int, lr_init: float, device: torch.device) -> None:
    import rasterio

    scene_paths = sorted(PREPROCESSED.glob("*_ms.tif"))
    if not scene_paths:
        print(f"ERROR: no *_ms.tif files in {PREPROCESSED}", file=sys.stderr)
        sys.exit(1)

    # Infer in_channels from first scene
    with rasterio.open(scene_paths[0]) as src:
        in_channels = src.count
    print(f"  in_channels={in_channels}  scale=4  scenes={len(scene_paths)}")

    # 80/20 split for monitoring val loss (no early stopping — just reporting)
    random.shuffle(scene_paths)
    split = max(1, int(len(scene_paths) * 0.8))
    train_paths = scene_paths[:split]
    val_paths   = scene_paths[split:]

    train_ds = S2SRDataset(train_paths, in_channels=in_channels, scale=4, augment=True)
    val_ds   = S2SRDataset(val_paths,   in_channels=in_channels, scale=4, augment=False)

    if len(train_ds) == 0:
        print("ERROR: no patches extracted — scenes may be too small.", file=sys.stderr)
        sys.exit(1)

    train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=True,  num_workers=0, pin_memory=False)
    val_dl   = DataLoader(val_ds,   batch_size=batch_size, shuffle=False, num_workers=0, pin_memory=False)

    model = DSen2Net(in_channels=in_channels, features=64, n_blocks=8, scale=4).to(device)
    total_params = sum(p.numel() for p in model.parameters())
    print(f"  DSen2Net: {total_params:,} parameters")

    optimizer = optim.Adam(model.parameters(), lr=lr_init)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs, eta_min=1e-6)
    criterion = nn.L1Loss()

    best_val = float("inf")
    best_state: dict | None = None

    for epoch in range(1, epochs + 1):
        # ── train ──
        model.train()
        train_loss = 0.0
        for lr_batch, hr_batch in train_dl:
            lr_batch = lr_batch.to(device)
            hr_batch = hr_batch.to(device)
            pred = model(lr_batch)
            loss = criterion(pred, hr_batch)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * lr_batch.size(0)
        train_loss /= len(train_ds)

        # ── val ──
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for lr_batch, hr_batch in val_dl:
                lr_batch = lr_batch.to(device)
                hr_batch = hr_batch.to(device)
                pred = model(lr_batch)
                val_loss += criterion(pred, hr_batch).item() * lr_batch.size(0)
        val_loss = val_loss / max(len(val_ds), 1) if len(val_ds) > 0 else float("nan")

        scheduler.step()
        current_lr = scheduler.get_last_lr()[0]

        print(f"  Epoch {epoch:3d}/{epochs}  train_L1={train_loss:.5f}  "
              f"val_L1={val_loss:.5f}  lr={current_lr:.2e}")

        if val_loss < best_val:
            best_val = val_loss
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    # Save best weights
    WEIGHTS_OUT.parent.mkdir(parents=True, exist_ok=True)
    torch.save(best_state, WEIGHTS_OUT)
    print(f"\n  Best val L1: {best_val:.5f}")
    print(f"  Weights saved → {WEIGHTS_OUT}")


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Train DSen2Net on S2 scenes (Wald protocol)")
    parser.add_argument("--epochs", type=int, default=EPOCHS)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--lr", type=float, default=LR_INIT)
    parser.add_argument("--cpu", action="store_true", help="Force CPU even if CUDA/MPS available")
    args = parser.parse_args()

    epochs     = args.epochs
    batch_size = args.batch_size
    lr_init    = args.lr

    torch.manual_seed(SEED)
    random.seed(SEED)
    np.random.seed(SEED)

    if args.cpu:
        device = torch.device("cpu")
    elif torch.cuda.is_available():
        device = torch.device("cuda")
    elif torch.backends.mps.is_available():
        device = torch.device("mps")
    else:
        device = torch.device("cpu")

    print("=" * 60)
    print("  DSen2Net training — Wald's degradation protocol")
    print("=" * 60)
    print(f"  Device : {device}")
    print(f"  Epochs : {epochs}")
    print(f"  Batch  : {batch_size}")
    print(f"  LR     : {lr_init}")
    print()

    train(epochs, batch_size, lr_init, device)
    print("\nDone.")


if __name__ == "__main__":
    main()
