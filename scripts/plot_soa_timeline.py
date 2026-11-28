"""Timeline of methodological milestones in satellite-derived shoreline extraction.

    python3 scripts/plot_soa_timeline.py --out figures/soa_timeline.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

INK, MUTED, GRID = "#1A1A1A", "#8A8A8A", "#E4E4E4"
BLUE, RED = "#1F6FB2", "#C4452E"

MILESTONES = [
    (2012, "Pardo-Pascual et al.", "Extracción sub-píxel|sobre Landsat", "precisión ~3 m"),
    (2018, "Luijendijk et al.", "ShorelineMonitor:|escala global", "cobertura planetaria"),
    (2019, "Vos et al.", "CoastSat: primera|herramienta integrada", "descarga, nubes,|sub-píxel, transectas"),
    (2021, "Almeida et al.", "CASSIE:|interfaz web", "uso sin programar"),
    (2023, "Palomar-Vázquez et al.", "SAET: flujo|automatizado", "sub-píxel estandarizado"),
    (2023, "Vos et al.", "Primer benchmark|comparativo", "evaluación entre|algoritmos"),
    (2026, "Esta tesis", "Extensión|de CoastSat", "multi-índice, marea local,|efecto de infraestructura"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    n = len(MILESTONES)
    fig, ax = plt.subplots(figsize=(13.8, 4.9))
    ax.axhline(0, color=GRID, linewidth=3, zorder=1)

    for i, (year, who, what, detail) in enumerate(MILESTONES):
        x = i * 1.0
        last = i == n - 1
        colour = RED if last else BLUE
        up = i % 2 == 0
        y_box = 0.42 if up else -1.62
        ax.plot([x, x], [0, 0.30 if up else -0.30], color=colour, linewidth=1.6, zorder=2)
        ax.plot([x], [0], "o", markersize=11, markerfacecolor=colour,
                markeredgecolor="white", markeredgewidth=2.2, zorder=4)
        ax.add_patch(FancyBboxPatch((x - 0.48, y_box), 0.96, 1.20,
                                    boxstyle="round,pad=0.01,rounding_size=0.06",
                                    facecolor=colour + "12", edgecolor=colour,
                                    linewidth=1.4, zorder=3))
        ax.text(x, y_box + 0.98, who, ha="center", va="center", fontsize=8.8,
                fontweight="bold", color=colour, zorder=5)
        ax.text(x, y_box + 0.63, what.replace("|", chr(10)), ha="center", va="center",
                fontsize=8.0, color=INK, zorder=5, linespacing=1.5)
        ax.text(x, y_box + 0.22, detail.replace("|", chr(10)), ha="center", va="center",
                fontsize=7.4, color=MUTED, zorder=5, linespacing=1.5)
        ax.text(x, -0.02 if up else 0.02, str(year), ha="center",
                va="top" if up else "bottom", fontsize=9.2, fontweight="bold",
                color=colour, zorder=5)

    ax.set_xlim(-0.62, n - 0.38)
    ax.set_ylim(-1.85, 1.85)
    ax.axis("off")
    fig.text(0.005, 0.01,
             "La evolución del campo va de la técnica aislada a la herramienta reutilizable y, finalmente, a la evaluación comparativa entre herramientas. Esta tesis se posiciona en el último\n"
             "tramo: adopta la biblioteca consolidada como base y la extiende en las tres direcciones que los trabajos previos dejan abiertas.",
             fontsize=8.3, color=MUTED, ha="left", va="bottom", linespacing=1.6)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
