"""Two ideas behind positional validation: bias vs dispersión, and the error budget.

    python3 scripts/plot_validation_concepts.py --out figures/validation_concepts.png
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
BLUE, RED, PURPLE = "#1F6FB2", "#C4452E", "#7B4EA8"

CASES = [
    ("Sesgo bajo, dispersión baja",  0.4,  1.1, BLUE),
    ("Sesgo alto, dispersión baja",  6.5,  1.1, PURPLE),
    ("Sesgo bajo, dispersión alta",  0.4,  4.0, RED),
]
COMPONENTS = [
    ("Georreferenciación\ndel producto", 8.0),
    ("Resolución\nespacial", 3.0),
    ("Método de extracción\ny umbral", 2.0),
    ("Residuo de la\ncorrección mareal", 1.5),
    ("Variabilidad\nmorfológica", 1.0),
]


def bias_panel(ax):
    rng = np.random.default_rng(7)
    for i, (label, bias, sd, colour) in enumerate(CASES):
        y = 2 - i
        vals = rng.normal(bias, sd, 60)
        ax.plot(vals, np.full_like(vals, y) + rng.normal(0, 0.055, 60), "o",
                markersize=5.0, color=colour, alpha=0.55,
                markeredgecolor="white", markeredgewidth=0.6, zorder=3)
        ax.plot([bias], [y], "|", markersize=26, color=colour, markeredgewidth=2.4, zorder=5)
        ax.text(-15.2, y + 0.46, label, fontsize=9, color=colour,
                fontweight="bold", va="center", ha="left")
        ax.annotate("", xy=(bias, y - 0.26), xytext=(0, y - 0.26),
                    arrowprops=dict(arrowstyle="-|>", color=colour, linewidth=1.2))

    ax.axvline(0, color=INK, linewidth=1.8, zorder=4)
    ax.text(0, 2.72, "posición verdadera", ha="center", fontsize=8.8,
            color=INK, fontweight="bold")
    ax.set_xlim(-15.4, 13.5)
    ax.set_ylim(-0.35, 3.0)
    ax.set_xlabel("error posicional respecto de la referencia (m)", fontsize=9, color=MUTED)
    ax.set_yticks([])
    ax.tick_params(axis="x", labelsize=8.4, colors=MUTED, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("a. Sesgo y dispersión son errores distintos",
                 fontsize=10.5, fontweight="bold", color=INK, loc="left", pad=12)


def budget_panel(ax):
    names = [c[0] for c in COMPONENTS]
    vals = np.array([c[1] for c in COMPONENTS])
    total = float(np.sqrt((vals ** 2).sum()))
    reduced = float(np.sqrt((vals ** 2).sum() - vals[1] ** 2 + (vals[1] / 2) ** 2))

    y = np.arange(len(names))[::-1]
    ax.barh(y, vals, height=0.55, color=BLUE + "CC", edgecolor="white",
            linewidth=1.6, zorder=3)
    ax.barh([-1.35], [total], height=0.55, color=RED + "CC", edgecolor="white",
            linewidth=1.6, zorder=3)

    for yy, v in zip(y, vals):
        ax.text(v + 0.18, yy, f"{v:.1f} m", va="center", fontsize=8.8,
                color=INK, fontweight="bold")
    ax.text(total + 0.18, -1.35, f"{total:.2f} m", va="center", fontsize=8.8,
            color=RED, fontweight="bold")

    ax.set_yticks(list(y) + [-1.35])
    ax.set_yticklabels(names + ["TOTAL\n(suma en cuadratura)"], fontsize=8.6, color=INK)
    ax.set_xlim(0, 11.4)
    ax.set_xlabel("error característico de cada componente (m)", fontsize=9, color=MUTED)
    ax.tick_params(axis="both", labelsize=8.4, colors=MUTED, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("b. La componente dominante fija el orden de magnitud",
                 fontsize=10.5, fontweight="bold", color=INK, loc="left", pad=12)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.0),
                             gridspec_kw={"width_ratios": [1.15, 1.0]})
    bias_panel(axes[0])
    budget_panel(axes[1])
    total = float(np.sqrt(sum(v ** 2 for _, v in COMPONENTS)))
    fig.text(0.005, 0.005,
             "a. El sesgo es corregible si se lo mide: basta restarlo. La dispersión no se corrige, solo se promedia con más observaciones. Un método puede ser muy preciso y estar equivocado.\n"
             f"b. El total, {total:.2f} m, apenas supera a la mayor de sus componentes, 8,0 m. Reducir a la mitad la segunda componente lo bajaría solo a 8,57 m: el esfuerzo de mejora rinde\n"
             "únicamente sobre el término dominante. Los valores son ilustrativos.",
             fontsize=8.3, color=MUTED, ha="left", va="bottom", linespacing=1.6)
    fig.tight_layout(rect=(0, 0.14, 1, 1))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
