"""Coverage matrix: research gaps identified in the state of the art vs thesis contributions.

    python3 scripts/plot_gaps_matrix.py --out figures/gaps_matrix.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

INK = "#1A1A1A"
MUTED = "#8A8A8A"
GRID = "#E4E4E4"
FULL = "#1F6FB2"
PARTIAL = "#7B4EA8"

GAPS = [
    "1. Qué línea física detecta cada índice espectral",
    "2. Impacto remoto de infraestructura portuaria",
    "3. Corrección de marea sin calibración local",
    "4. Evaluación de super-resolución orientada a la tarea",
    "5. Sub-representación sudamericana en datasets globales",
    "6. Armonización multi-sensor con sensores comerciales",
    "7. Aliasing temporal en series satelitales",
    "8. Benchmark abierto y reproducible",
]
CONTRIBS = [
    "i. Cuantificación\ndel efecto del muelle",
    "ii. Caracterización\nmulti-índice",
    "iii. Marea local\ncon datos del SHN",
    "iv. Ablación\ntask-driven de SR",
    "v. Transferibilidad\nentre morfologías",
]
# (gap index, contribution index, "full" | "partial")
COVER = [
    (0, 1, "full"), (1, 0, "full"), (2, 2, "partial"), (3, 3, "full"),
    (4, 4, "partial"), (6, 0, "partial"), (7, 4, "partial"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    n_g, n_c = len(GAPS), len(CONTRIBS)
    fig, ax = plt.subplots(figsize=(11.8, 5.9))

    for i in range(n_g):
        if i % 2 == 0:
            ax.add_patch(Rectangle((-0.5, n_g - 1 - i - 0.5), n_c, 1,
                                   facecolor=GRID, alpha=0.35, zorder=0))
    for j in range(n_c + 1):
        ax.plot([j - 0.5, j - 0.5], [-0.5, n_g - 0.5], color="white", linewidth=2, zorder=1)

    def mark(x, y, kind, clip=True):
        colour = FULL if kind == "full" else PARTIAL
        ax.plot([x], [y], "o", markersize=17, markerfacecolor=colour if kind == "full" else "white",
                markeredgecolor=colour, markeredgewidth=2.2, clip_on=clip, zorder=4)
        if kind == "partial":
            ax.plot([x], [y], "o", markersize=6.5, color=colour, clip_on=clip, zorder=5)

    for gi, ci, kind in COVER:
        mark(ci, n_g - 1 - gi, kind)

    ax.set_xlim(-0.5, n_c - 0.5)
    ax.set_ylim(-0.5, n_g - 0.5)
    ax.set_xticks(range(n_c))
    ax.set_xticklabels(CONTRIBS, fontsize=8.6, color=INK, linespacing=1.5)
    ax.xaxis.set_ticks_position("top")
    ax.set_yticks(range(n_g))
    ax.set_yticklabels(GAPS[::-1], fontsize=8.8, color=INK)
    ax.tick_params(axis="both", length=0, colors=INK)
    for s in ax.spines.values():
        s.set_visible(False)

    mark(0.35, -1.30, "full", clip=False)
    ax.text(0.52, -1.30, "aporte principal al vacío", fontsize=8.8, color=INK, va="center")
    mark(2.40, -1.30, "partial", clip=False)
    ax.text(2.57, -1.30, "aporte parcial", fontsize=8.8, color=INK, va="center")

    fig.text(0.005, 0.005,
             "Los vacíos 1 a 4 son los que esta tesis aborda de forma directa y quedan cubiertos por un aporte principal cada uno. Los vacíos 5, 7 y 8 reciben\n"
             "contribuciones parciales derivadas de la publicación abierta del repositorio, de la serie multi-sensor de cuarenta años y de la aplicación sobre una\n"
             "morfología contrastante. El vacío 6 queda explícitamente fuera del alcance y se señala como continuación posible.",
             fontsize=8.3, color=MUTED, ha="left", va="bottom", linespacing=1.6)
    fig.tight_layout(rect=(0, 0.16, 1, 1))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
