"""Conceptual diagram of beach profile, littoral drift and the effect of a groyne.

Schematic and site-independent: it belongs to the theoretical chapter.

    python3 scripts/plot_groyne_effect_diagram.py --out figures/groyne_effect.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrow, Polygon

WATER = "#CBDCEF"
WATER_EDGE = "#1F6FB2"
SAND = "#EADFC6"
SAND_EDGE = "#B9A575"
ACCRETION = "#1F6FB2"
EROSION = "#C4452E"
STRUCT = "#3B3B3B"
INK = "#1A1A1A"
MUTED = "#8A8A8A"


def profile(ax):
    """Cross-shore profile, with the shoreline as a level-dependent intersection."""
    cx = [0, 0.7, 1.2, 1.8, 2.4, 3.0, 4.0, 4.4, 7.0, 8.2, 10]
    cy = [2.5, 3.1, 3.3, 2.9, 2.3, 2.2, 2.1, 1.6, 0.6, 0.35, 0.05]
    x = np.linspace(0, 10, 600)
    bed = np.interp(x, cx, cy)

    mean_level, high_level = 0.95, 1.25
    ax.fill_between(x, bed, -0.9, color=SAND, zorder=2)
    ax.plot(x, bed, color=SAND_EDGE, linewidth=1.8, zorder=3)
    ax.fill_between(x, np.minimum(bed, mean_level), mean_level,
                    where=bed <= mean_level, color=WATER, zorder=4)
    ax.axhline(mean_level, color=WATER_EDGE, linewidth=1.8, zorder=5)
    ax.plot([0, 10], [high_level, high_level], color=WATER_EDGE, linewidth=1.1,
            linestyle=(0, (4, 3)), alpha=0.75, zorder=5)

    sx_mean = float(np.interp(mean_level, cy[::-1], cx[::-1]))
    sx_high = float(np.interp(high_level, cy[::-1], cx[::-1]))
    for sx, lvl, col in ((sx_mean, mean_level, EROSION), (sx_high, high_level, WATER_EDGE)):
        ax.plot([sx], [lvl], "o", markersize=8.5, color=col,
                markeredgecolor="white", markeredgewidth=1.6, zorder=7)

    ax.annotate("", xy=(sx_mean, 1.95), xytext=(sx_high, 1.95),
                arrowprops=dict(arrowstyle="<|-|>", color=EROSION, linewidth=1.4), zorder=8)
    ax.text((sx_mean + sx_high) / 2, 2.12,
            "un ascenso pequeño del nivel del mar\ndesplaza la línea de costa varios metros",
            ha="center", va="bottom", fontsize=8.4, color=EROSION, linespacing=1.5, zorder=8)

    ax.annotate("línea de costa: intersección\ndel nivel del mar con el perfil",
                xy=(sx_mean, mean_level), xytext=(8.15, 1.75),
                fontsize=8.6, color=EROSION, ha="center", linespacing=1.5,
                arrowprops=dict(arrowstyle="-|>", color=EROSION, linewidth=1.3,
                                connectionstyle="arc3,rad=0.28"), zorder=8)

    ax.text(9.9, high_level + 0.07, "nivel del mar en el instante de observación",
            ha="right", va="bottom", fontsize=8.2, color=WATER_EDGE, alpha=0.85, zorder=8)
    ax.text(9.9, mean_level + 0.07, "nivel medio del mar", ha="right", va="bottom",
            fontsize=8.4, color=WATER_EDGE, zorder=8)
    ax.text(7.3, mean_level + 0.07, "zona de rompiente", ha="center", va="bottom",
            fontsize=8.6, color=MUTED, zorder=8)
    for xx, yy, label in ((1.2, 3.5, "duna"), (3.2, 2.36, "berma"),
                          (4.5, 1.72, "cara de playa")):
        ax.text(xx, yy, label, ha="center", va="bottom", fontsize=8.6, color=MUTED, zorder=8)

    ax.set_xlim(0, 10)
    ax.set_ylim(-0.9, 4.0)
    ax.axis("off")
    ax.set_title("a. Perfil transversal de una playa arenosa",
                 fontsize=10.5, fontweight="bold", color=INK, loc="left", pad=8)


def planview(ax):
    """Plan view: littoral drift interrupted by a shore-perpendicular structure."""
    x = np.linspace(0, 10, 500)
    gx = 5.0
    original = np.full_like(x, 3.0)

    # Accretion updrift of the structure, erosion downdrift of it.
    modified = original.copy()
    up = x < gx
    modified[up] += 0.95 * np.exp(-((x[up] - gx) ** 2) / 2.6)
    dn = x >= gx
    modified[dn] -= 0.85 * np.exp(-((x[dn] - gx) ** 2) / 4.5)

    ax.fill_between(x, -0.4, modified, color=SAND, zorder=2)
    ax.fill_between(x, modified, 6.2, color=WATER, zorder=1)
    ax.plot(x, original, color=MUTED, linewidth=1.5, linestyle=(0, (5, 3)), zorder=5)
    ax.plot(x[up], modified[up], color=ACCRETION, linewidth=2.6, zorder=6)
    ax.plot(x[dn], modified[dn], color=EROSION, linewidth=2.6, zorder=6)

    ax.fill_between(x[up], original[up], modified[up], color=ACCRETION, alpha=0.20, zorder=3)
    ax.fill_between(x[dn], modified[dn], original[dn], color=EROSION, alpha=0.20, zorder=3)

    ax.add_patch(Polygon([[gx - 0.11, 2.55], [gx + 0.11, 2.55],
                          [gx + 0.11, 5.05], [gx - 0.11, 5.05]],
                         closed=True, facecolor=STRUCT, edgecolor=STRUCT, zorder=7))
    ax.text(gx, 5.3, "escollera", ha="center", fontsize=9, color=STRUCT,
            fontweight="bold", zorder=8)

    for x0 in (0.7, 1.9, 3.1):
        ax.add_patch(FancyArrow(x0, 5.55, 0.85, 0, width=0.045, head_width=0.22,
                                head_length=0.26, color=WATER_EDGE, zorder=8))
    ax.text(2.3, 5.95, "deriva litoral", ha="center", fontsize=9,
            color=WATER_EDGE, fontweight="bold", zorder=8)

    ax.text(3.0, 1.35, "ACRECIÓN\naguas arriba", ha="center", fontsize=9,
            color=ACCRETION, fontweight="bold", linespacing=1.5, zorder=8)
    ax.text(7.4, 1.35, "EROSIÓN\naguas abajo", ha="center", fontsize=9,
            color=EROSION, fontweight="bold", linespacing=1.5, zorder=8)
    ax.text(8.9, 3.35, "línea de costa\nprevia a la obra", ha="center", fontsize=8.2,
            color=MUTED, linespacing=1.4, zorder=8)
    ax.text(0.35, 0.35, "tierra", fontsize=8.6, color=MUTED, zorder=8)
    ax.text(0.35, 5.75, "mar", fontsize=8.6, color=WATER_EDGE, zorder=8)

    ax.set_xlim(0, 10)
    ax.set_ylim(-0.4, 6.4)
    ax.axis("off")
    ax.set_title("b. Vista en planta: interrupción de la deriva por una obra transversal",
                 fontsize=10.5, fontweight="bold", color=INK, loc="left", pad=8)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    fig, axes = plt.subplots(2, 1, figsize=(10.4, 8.2))
    profile(axes[0])
    planview(axes[1])
    fig.text(0.012, 0.012,
             "Esquema conceptual, sin escala. El panel a muestra por qué la posición de la línea de costa depende del nivel del mar en el instante de observación: un cambio pequeño\n"
             "de nivel desplaza horizontalmente la intersección tanto más cuanto menor sea la pendiente del perfil. El panel b muestra el efecto de una obra que interrumpe el transporte\n"
             "de sedimento a lo largo de la costa: el material se acumula del lado por el que llega la deriva y se pierde del lado opuesto, que deja de recibir aporte.",
             fontsize=8.3, color=MUTED, ha="left", va="bottom", linespacing=1.6)
    fig.tight_layout(rect=(0, 0.075, 1, 1))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
