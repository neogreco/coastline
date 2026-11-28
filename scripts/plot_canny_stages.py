"""The five stages of the Canny detector applied to a synthetic water-index image.

Synthetic scene on purpose: the figure belongs to the theoretical chapter and must
stay independent of the study site.

    python3 scripts/plot_canny_stages.py --out figures/canny_stages.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

INK, MUTED = "#1A1A1A", "#8A8A8A"
RED = "#C4452E"

H, W = 190, 300
LOW, HIGH = 55, 130          # hysteresis thresholds, on the 0-255 gradient scale


def synthetic_index_image() -> np.ndarray:
    """A water-index crop: water below a sinuous boundary, land above, plus noise."""
    rng = np.random.default_rng(11)
    yy, xx = np.mgrid[0:H, 0:W]
    boundary = 96 + 15 * np.sin(xx / 34.0) + 7 * np.sin(xx / 12.0 + 1.1)
    img = np.tanh((yy - boundary) / 3.2)                 # -1 land, +1 water
    img = 0.45 * img + 0.15
    img += 0.06 * np.sin(xx / 7.0) * (yy < boundary)     # dune texture on land
    img += 0.03 * np.sin((xx + yy) / 5.0) * (yy > boundary)   # ripples on water
    img += rng.normal(0, 0.035, img.shape)
    img = (img - img.min()) / (img.max() - img.min())
    return (img * 255).astype(np.uint8)


def non_maximum_suppression(mag: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> np.ndarray:
    """Keeps only pixels that are a local maximum along the gradient direction."""
    ang = (np.rad2deg(np.arctan2(gy, gx)) % 180.0)
    out = np.zeros_like(mag)
    m = np.pad(mag, 1, mode="edge")
    for sector, (dr, dc) in {0: (0, 1), 1: (-1, 1), 2: (-1, 0), 3: (-1, -1)}.items():
        lo, hi = sector * 45 - 22.5, sector * 45 + 22.5
        sel = (ang >= lo % 180) & (ang < hi % 180) if sector else ((ang < 22.5) | (ang >= 157.5))
        a = m[1 + dr:H + 1 + dr, 1 + dc:W + 1 + dc]
        b = m[1 - dr:H + 1 - dr, 1 - dc:W + 1 - dc]
        keep = sel & (mag >= a) & (mag >= b)
        out[keep] = mag[keep]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    raw = synthetic_index_image()
    smooth = cv2.GaussianBlur(raw, (5, 5), 1.4)
    gx = cv2.Sobel(smooth, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    mag = (mag / mag.max() * 255)
    thin = non_maximum_suppression(mag, gx, gy)
    edges = cv2.Canny(smooth, LOW, HIGH, L2gradient=True)

    panels = [
        (raw,    "Blues",  "1. Imagen de índice", "cada píxel expresa cuán|acuático es su espectro"),
        (smooth, "Blues",  "2. Suavizado gaussiano", "atenúa el ruido que la|derivación amplificaría"),
        (mag,    "Greys",  "3. Magnitud del gradiente", "bordes anchos, de|varios píxeles"),
        (thin,   "Greys",  "4. Supresión de no-máximos", "adelgaza cada borde|a un píxel"),
        (edges,  None,     "5. Doble umbral e histéresis", "descarta bordes débiles no|conectados a uno fuerte"),
    ]

    fig, axes = plt.subplots(1, 5, figsize=(15.4, 4.0))
    for ax, (data, cmap, title, sub) in zip(axes, panels):
        if cmap is None:
            rgb = np.ones((*data.shape, 3))
            rgb[data > 0] = [int(RED[1:3], 16) / 255, int(RED[3:5], 16) / 255, int(RED[5:7], 16) / 255]
            ax.imshow(rgb, interpolation="nearest")
        elif title.startswith("4."):
            # same normalisation as panel 3, so the thinning is what stands out
            ax.imshow(data, cmap=cmap, interpolation="nearest", vmin=0, vmax=float(mag.max()))
        else:
            ax.imshow(data, cmap=cmap, interpolation="nearest")
        ax.set_title(title, fontsize=9.4, fontweight="bold", color=INK, loc="left", pad=8)
        ax.text(W / 2, H + 14, sub.replace("|", chr(10)), fontsize=7.8, color=MUTED,
                va="top", ha="center", linespacing=1.5)
        ax.set_xticks([]); ax.set_yticks([])
        for s_ in ax.spines.values():
            s_.set_color("#D8D8D8")

    fig.text(0.005, 0.005,
             f"Escena sintética. Las cinco etapas se aplican sobre una imagen de índice espectral, no sobre una banda individual, de modo que el detector opera sobre un contraste agua-tierra ya maximizado.\n"
             f"Los umbrales de histéresis empleados son {LOW} y {HIGH} sobre la escala normalizada del gradiente. El resultado es un borde continuo de espesor unitario, pero localizado con precisión de píxel entero:\n"
             "alcanzar precisión sub-píxel exige un paso adicional de ajuste sobre el perfil de intensidades, que se aborda más adelante en este capítulo.",
             fontsize=8.3, color=MUTED, ha="left", va="bottom", linespacing=1.6)
    fig.tight_layout(rect=(0, 0.20, 1, 1))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
