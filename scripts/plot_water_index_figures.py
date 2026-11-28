"""Generate the conceptual water-index figures used in the theoretical framework.

Renders, from a single preprocessed Sentinel-2 scene, an RGB reference composite
plus the NDWI, MNDWI and AWEInsh index maps using the same diverging colour ramp
(green = negative, white = 0, blue = positive) as the Sentinel Hub custom scripts,
so the indices can be compared visually on identical terrain.

Band order in the preprocessed *_ms.tif stacks:
    0 = Blue (B2), 1 = Green (B3), 2 = Red (B4),
    3 = NIR (B8), 4 = SWIR1 (B11), 5 = SWIR2 (B12)

Usage:
    python scripts/plot_water_index_figures.py SCENE.tif --output-dir figures/
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

BAND_GREEN = 1
BAND_RED = 2
BAND_BLUE = 0
BAND_NIR = 3
BAND_SWIR1 = 4
BAND_SWIR2 = 5

REFLECTANCE_SCALE = 10_000.0

# Sentinel Hub water-index ramp: green (dry) -> white (0) -> blue (water)
WATER_RAMP = LinearSegmentedColormap.from_list(
    "water_index", ["#008000", "#FFFFFF", "#0000CC"]
)


def normalized_difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    denom = a + b
    return np.where(denom == 0, np.nan, (a - b) / denom)


def aweinsh(green, nir, swir1, swir2) -> np.ndarray:
    """Feyisa et al. (2014) no-shadow variant, on reflectance in [0, 1]."""
    green, nir, swir1, swir2 = (
        b.astype(np.float32) / REFLECTANCE_SCALE for b in (green, nir, swir1, swir2)
    )
    return 4.0 * (green - swir1) - (0.25 * nir + 2.75 * swir2)


def stretch(band: np.ndarray, low: float = 2.0, high: float = 98.0) -> np.ndarray:
    lo, hi = np.nanpercentile(band, [low, high])
    return np.clip((band.astype(np.float32) - lo) / max(hi - lo, 1e-6), 0, 1)


def build_figure(scene: Path, output: Path, title_suffix: str = "") -> None:
    with rasterio.open(scene) as src:
        data = src.read()

    rgb = np.dstack(
        [stretch(data[BAND_RED]), stretch(data[BAND_GREEN]), stretch(data[BAND_BLUE])]
    )
    ndwi = normalized_difference(data[BAND_GREEN], data[BAND_NIR])
    mndwi = normalized_difference(data[BAND_GREEN], data[BAND_SWIR1])
    awei = aweinsh(
        data[BAND_GREEN], data[BAND_NIR], data[BAND_SWIR1], data[BAND_SWIR2]
    )

    # 2x2 grid: (a) RGB top-left, (b) NDWI top-right, (c) MNDWI bottom-left,
    # (d) AWEInsh bottom-right — reading order matches the caption's a/b/c/d.
    # Explicit GridSpec (rather than a plain 2x2 + auto colorbars) so that the
    # RGB and index columns keep matching widths and the scene's wide aspect
    # ratio (~2.18:1) doesn't leave large blank gaps inside each cell.
    aspect = data.shape[2] / data.shape[1]  # width / height of the raster
    img_w = 6.0
    row_h = img_w / aspect
    # 5 columns: [RGB/MNDWI | its colorbar | spacer | NDWI/AWEInsh | its colorbar]
    # The spacer keeps the MNDWI colorbar (row 1, col 1) from crowding into the
    # AWEInsh panel next to it — without it the two touch and their labels overlap.
    fig = plt.figure(figsize=(2 * img_w + 1.9, 2 * row_h + 1.3))
    gs = fig.add_gridspec(
        2, 5,
        width_ratios=[img_w, 0.35, 0.55, img_w, 0.35],
        height_ratios=[row_h, row_h],
        wspace=0.08, hspace=0.35,
    )

    ax_rgb = fig.add_subplot(gs[0, 0])
    ax_ndwi = fig.add_subplot(gs[0, 3])
    cax_ndwi = fig.add_subplot(gs[0, 4])
    ax_mndwi = fig.add_subplot(gs[1, 0])
    cax_mndwi = fig.add_subplot(gs[1, 1])
    ax_awei = fig.add_subplot(gs[1, 3])
    cax_awei = fig.add_subplot(gs[1, 4])

    ax_rgb.imshow(rgb)
    ax_rgb.set_title("(a) Composición RGB", loc="left", fontsize=10)

    for ax, cax, index, label, cbar_label in (
        (ax_ndwi, cax_ndwi, ndwi, "(b) NDWI = (Verde − NIR) / (Verde + NIR)", "NDWI"),
        (ax_mndwi, cax_mndwi, mndwi, "(c) MNDWI = (Verde − SWIR1) / (Verde + SWIR1)", "MNDWI"),
    ):
        im_normalized = ax.imshow(index, cmap=WATER_RAMP, vmin=-0.8, vmax=0.8)
        ax.set_title(label, loc="left", fontsize=10)
        cbar = fig.colorbar(im_normalized, cax=cax)
        cbar.set_label(cbar_label, fontsize=9)

    # AWEInsh is a weighted band combination, not a normalized ratio: it is not
    # bounded to [-1, 1], so it gets its own scale centred on its 0 threshold.
    awei_low = float(np.nanpercentile(awei, 1))
    awei_high = float(np.nanpercentile(awei, 99))
    im_awei = ax_awei.imshow(
        awei,
        cmap=WATER_RAMP,
        norm=TwoSlopeNorm(vcenter=0.0, vmin=awei_low, vmax=awei_high),
    )
    ax_awei.set_title(
        "(d) AWEInsh = 4·(Verde − SWIR1) − (0,25·NIR + 2,75·SWIR2)",
        loc="left",
        fontsize=10,
    )
    cbar_awei = fig.colorbar(im_awei, cax=cax_awei)
    cbar_awei.set_label("AWEInsh", fontsize=9)

    for ax in (ax_rgb, ax_ndwi, ax_mndwi, ax_awei):
        ax.set_xticks([])
        ax.set_yticks([])

    if title_suffix:
        fig.suptitle(title_suffix, fontsize=12)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, help="preprocessed *_ms.tif scene")
    parser.add_argument("--output", type=Path, default=Path("fig_water_indices.png"))
    parser.add_argument("--title", default="")
    args = parser.parse_args()
    build_figure(args.scene, args.output, args.title)


if __name__ == "__main__":
    main()
