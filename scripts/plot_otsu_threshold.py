"""Plot the bimodal histogram of a water index with the Otsu threshold marked.

Illustrates the assumption behind automatic thresholding: when land and water are
both well represented, the index histogram shows two modes separated by a valley,
and Otsu's criterion selects the cut that maximises between-class variance.

Usage:
    python scripts/plot_otsu_threshold.py SCENE.tif --index mndwi --output fig.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import rasterio

BAND_GREEN = 1
BAND_NIR = 3
BAND_SWIR1 = 4

INDEX_BANDS = {"ndwi": (BAND_GREEN, BAND_NIR), "mndwi": (BAND_GREEN, BAND_SWIR1)}
INDEX_LABELS = {"ndwi": "NDWI", "mndwi": "MNDWI"}


def normalized_difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a, b = a.astype(np.float32), b.astype(np.float32)
    denom = a + b
    return np.where(denom == 0, np.nan, (a - b) / denom)


def otsu_threshold(values: np.ndarray, bins: int = 256) -> tuple[float, np.ndarray, np.ndarray]:
    """Returns the Otsu threshold plus the between-class variance curve."""
    counts, edges = np.histogram(values, bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2.0
    weight0 = np.cumsum(counts).astype(np.float64)
    weight1 = weight0[-1] - weight0
    with np.errstate(invalid="ignore", divide="ignore"):
        mean0 = np.cumsum(counts * centers) / weight0
        mean1 = (np.cumsum((counts * centers)[::-1])[::-1] - counts * centers) / weight1
        variance = weight0 * weight1 * (mean0 - mean1) ** 2
    variance = np.nan_to_num(variance)
    return float(centers[int(np.argmax(variance))]), centers, variance


def build_figure(scene: Path, index_name: str, output: Path) -> None:
    band_a, band_b = INDEX_BANDS[index_name]
    with rasterio.open(scene) as src:
        data = src.read()

    index = normalized_difference(data[band_a], data[band_b])
    values = index[np.isfinite(index)]
    threshold, centers, variance = otsu_threshold(values)

    fig, (ax_hist, ax_var) = plt.subplots(
        2, 1, figsize=(7.5, 6.4), sharex=True, height_ratios=[3, 1],
        constrained_layout=True,
    )

    ax_hist.hist(values, bins=256, color="#8FA8C8", edgecolor="none")
    ax_hist.axvline(threshold, color="#C0392B", linewidth=1.8,
                    label=f"Umbral de Otsu = {threshold:.2f}")
    ax_hist.set_ylabel("Número de píxeles")
    ax_hist.legend(frameon=False, fontsize=10)
    ax_hist.annotate("tierra", xy=(0.16, 0.86), xycoords="axes fraction",
                     fontsize=11, color="#2E6B33")
    ax_hist.annotate("agua", xy=(0.78, 0.86), xycoords="axes fraction",
                     fontsize=11, color="#1F4E9C")

    ax_var.plot(centers, variance / variance.max(), color="#C0392B", linewidth=1.4)
    ax_var.axvline(threshold, color="#C0392B", linewidth=1.0, linestyle=":")
    ax_var.set_ylabel("Varianza\nentre clases\n(normalizada)", fontsize=9)
    ax_var.set_xlabel(f"Valor de {INDEX_LABELS[index_name]}")

    for ax in (ax_hist, ax_var):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(alpha=0.25, linewidth=0.6)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {output} (threshold={threshold:.4f})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--index", choices=sorted(INDEX_BANDS), default="mndwi")
    parser.add_argument("--output", type=Path, default=Path("fig_otsu_threshold.png"))
    args = parser.parse_args()
    build_figure(args.scene, args.index, args.output)


if __name__ == "__main__":
    main()
