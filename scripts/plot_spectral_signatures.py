"""Typical spectral signatures of coastal surfaces over the Sentinel-2 / Landsat bands.

Library-style curves, not measurements from the study site: the figure belongs to
the theoretical chapter.

    python3 scripts/plot_spectral_signatures.py --out figures/spectral_signatures.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

INK = "#1A1A1A"
MUTED = "#8A8A8A"
GRID = "#E4E4E4"
BLUE, RED, PURPLE, GREEN, OCHRE = "#1F6FB2", "#C4452E", "#7B4EA8", "#1B8A6B", "#A8720E"

WL = np.array([490, 560, 665, 842, 1610, 2190], dtype=float)
BANDS = ["Azul", "Verde", "Rojo", "NIR", "SWIR-1", "SWIR-2"]

SURFACES = [
    ("Agua clara",        [0.040, 0.030, 0.016, 0.008, 0.004, 0.003], BLUE,   "-"),
    ("Agua turbia",       [0.060, 0.092, 0.088, 0.045, 0.014, 0.008], PURPLE, "-"),
    ("Arena seca",        [0.155, 0.215, 0.285, 0.350, 0.400, 0.345], OCHRE,  "-"),
    ("Arena húmeda",      [0.075, 0.105, 0.140, 0.185, 0.190, 0.150], RED,    (0, (5, 3))),
    ("Vegetación",        [0.035, 0.075, 0.040, 0.450, 0.250, 0.115], GREEN,  "-"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    fig, ax = plt.subplots(figsize=(11.6, 5.8))
    pos = np.arange(len(WL), dtype=float)          # equal spacing: the bands are not contiguous
    xx = np.linspace(0, len(WL) - 1, 500)

    ax.axvspan(2.62, 3.38, color=BLUE, alpha=0.07, zorder=0)
    ax.text(3.0, 0.492, "NIR", ha="center", fontsize=9, color=BLUE, fontweight="bold")
    ax.text(3.0, 0.462, "máximo contraste agua – tierra", ha="center", fontsize=8.2, color=BLUE)

    label_y = {"Agua clara": -0.012, "Agua turbia": 0.022}
    for name, refl, colour, style in SURFACES:
        yy = np.interp(xx, pos, refl)
        ax.plot(xx, yy, color=colour, linewidth=2.2, linestyle=style, zorder=3)
        ax.plot(pos, refl, "o", markersize=5.6, color=colour,
                markeredgecolor="white", markeredgewidth=1.2, zorder=4)
        ax.text(len(WL) - 0.88, refl[-1] + label_y.get(name, 0.0), name, fontsize=9,
                color=colour, va="center", ha="left", fontweight="bold")

    for i, (w, b) in enumerate(zip(WL, BANDS)):
        ax.axvline(i, color=GRID, linewidth=1.0, zorder=1)

    ax.set_xlim(-0.25, len(WL) + 0.55)
    ax.set_ylim(-0.03, 0.53)
    ax.set_xlabel("banda espectral (longitud de onda central, nm)", fontsize=9, color=MUTED)
    ax.set_ylabel("reflectancia", fontsize=9, color=MUTED)
    ax.set_xticks(pos)
    ax.set_xticklabels([f"{b}\n{int(w)}" for w, b in zip(WL, BANDS)],
                       fontsize=8.4, color=MUTED, linespacing=1.5)
    ax.tick_params(axis="both", labelsize=8.4, colors=MUTED, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s_ in ax.spines.values():
        s_.set_visible(False)

    fig.text(0.012, -0.02,
             "Curvas de referencia, no mediciones del área de estudio. El agua absorbe casi por completo la radiación infrarroja, mientras que la arena y la vegetación la reflejan con\n"
             "intensidad: por eso los índices de agua se construyen contrastando una banda visible contra el NIR o el SWIR, y no dentro del rango visible, donde las curvas se acercan.\n"
             "La arena húmeda ocupa una posición intermedia entre la arena seca y el agua, lo que explica que la franja de saturación sea la zona de mayor ambigüedad al fijar el umbral.",
             fontsize=8.3, color=MUTED, ha="left", va="top", linespacing=1.6)
    fig.tight_layout()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
