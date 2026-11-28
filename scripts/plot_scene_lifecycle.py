"""Life cycle of a satellite scene through the pipeline, with its discard points.

    python3 scripts/plot_scene_lifecycle.py --out figures/scene_lifecycle.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

INK, MUTED, GRID = "#1A1A1A", "#8A8A8A", "#E4E4E4"
BLUE, RED, PURPLE = "#1F6FB2", "#C4452E", "#7B4EA8"

# (label, implementing module)
STATES = [
    ("Escena|descargada", "download"),
    ("Nubosidad evaluada|sobre el AOI", "preprocess"),
    ("Preprocesada y|armonizada", "preprocess"),
    ("Índice espectral|calculado", "indices"),
    ("Línea de costa|extraída", "shoreline"),
    ("Posición corregida|por marea", "tides"),
    ("Agregada por|transecta", "changes"),
]
DISCARDS = {1: "nubosidad sobre el umbral", 4: "sin contorno válido"}

BW, BH = 0.86, 0.62


def box(ax, x, y, label, sub, colour, w=BW, h=BH):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                boxstyle="round,pad=0.012,rounding_size=0.07",
                                facecolor=colour + "12", edgecolor=colour,
                                linewidth=1.5, zorder=3))
    ax.text(x, y + 0.07, label.replace("|", chr(10)), ha="center", va="center",
            fontsize=8.5, fontweight="bold", color=colour, linespacing=1.5, zorder=4)
    if sub:
        ax.text(x, y - 0.20, sub, ha="center", va="center", fontsize=7.4,
                color=MUTED, style="italic", zorder=4)


def arrow(ax, p0, p1, colour, lw=1.5, rad=0.0, style="-"):
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=12,
                                 linewidth=lw, color=colour, linestyle=style,
                                 connectionstyle=f"arc3,rad={rad}",
                                 shrinkA=2, shrinkB=2, zorder=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    n = len(STATES)
    fig, ax = plt.subplots(figsize=(15.0, 4.6))
    y0 = 0.0

    for i, (label, mod) in enumerate(STATES):
        box(ax, i, y0, label, f"src/{mod}", BLUE)
        if i:
            arrow(ax, (i - 1 + BW / 2, y0), (i - BW / 2, y0), MUTED)

    for i, reason in DISCARDS.items():
        box(ax, i, -1.25, "Escena|descartada", "", RED, w=0.78, h=0.52)
        arrow(ax, (i, y0 - BH / 2), (i, -1.25 + 0.26), RED)
        ax.text(i + 0.09, -0.66, reason, ha="left", va="center", fontsize=7.6,
                color=RED, style="italic", zorder=4)

    # Scenes older than the tidal series bypass the correction stage.
    arrow(ax, (4, y0 + BH / 2), (6, y0 + BH / 2), PURPLE, lw=1.5, rad=-0.42, style=(0, (5, 3)))
    ax.text(5.0, 1.24, "escena anterior a 2007: fuera de la cobertura de la serie mareal,\n"
                       "pasa a la agregación sin corrección por escena",
            ha="center", va="center", fontsize=7.8, color=PURPLE, linespacing=1.5, zorder=4)

    ax.set_xlim(-0.75, n - 0.25)
    ax.set_ylim(-1.85, 1.62)
    ax.axis("off")
    fig.text(0.005, 0.005,
             "Recorrido de una escena a través del pipeline, visto desde el dato y no desde el proceso. Cada estado indica el módulo que lo implementa, de modo que el diagrama puede leerse\n"
             "junto al de componentes. Los dos puntos de descarte son las únicas salidas del flujo: el filtro de nubosidad sobre el área de interés y la ausencia de un contorno agua-tierra válido.",
             fontsize=8.3, color=MUTED, ha="left", va="bottom", linespacing=1.6)
    fig.tight_layout(rect=(0, 0.11, 1, 1))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
