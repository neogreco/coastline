"""Didactic diagram of the four DSAS change metrics (NSM, EPR, LRR, SCE).

Synthetic data on purpose: the figure belongs to the theoretical chapter, which
stays independent of the study site.

    python3 scripts/plot_dsas_metrics_diagram.py --out figures/dsas_metrics.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RED = "#C4452E"
INK = "#1A1A1A"
MUTED = "#8A8A8A"
GRID = "#E4E4E4"
RAMP = ["#CBDCEF", "#9DBEE0", "#6D9BCE", "#3F79B8", "#1F6FB2", "#12507F"]

YEARS = [1990, 1998, 2004, 2012, 2019, 2026]
# Position of the shoreline on each transect, in metres from the baseline.
POS = np.array([
    [126, 121, 118, 110, 104,  96],
    [131, 128, 119, 116, 107, 103],
    [125, 119, 113, 105, 100, 104],   # highlighted transect: erosion then slight recovery
    [128, 120, 121, 111, 106, 104],
    [134, 130, 124, 118, 113, 108],
], dtype=float)
FOCUS = 2


def plan_view(ax):
    n_t = POS.shape[0]
    xs = np.arange(n_t) * 1.0

    for j, (yr, col) in enumerate(zip(YEARS, RAMP)):
        xx = np.linspace(-0.45, n_t - 0.55, 220)
        yy = np.interp(xx, xs, POS[:, j])
        yy = yy + 1.1 * np.sin(xx * 2.3 + j)          # a little natural sinuosity
        ax.plot(xx, yy, color=col, linewidth=2.0, zorder=3,
                label=str(yr), solid_capstyle="round")

    ax.axhline(0, color=INK, linewidth=2.4, zorder=4)
    ax.text(-0.42, -7, "línea base", fontsize=9, color=INK, fontweight="bold", va="top")

    for i in range(n_t):
        focus = i == FOCUS
        ax.plot([xs[i], xs[i]], [0, 150], color=RED if focus else MUTED,
                linewidth=2.0 if focus else 1.0,
                linestyle="-" if focus else (0, (4, 3)),
                alpha=1.0 if focus else 0.75, zorder=2)
        ax.text(xs[i], 156, f"T{i + 1}", ha="center", fontsize=8.6,
                color=RED if focus else MUTED,
                fontweight="bold" if focus else "normal")
        for j, col in enumerate(RAMP):
            ax.plot(xs[i], POS[i, j], "o", markersize=5.2, color=col,
                    markeredgecolor="white", markeredgewidth=1.1, zorder=5)

    ax.set_ylim(-14, 172)
    ax.set_xlim(-0.62, n_t - 0.38)
    ax.set_ylabel("distancia a la línea base (m)", fontsize=9, color=MUTED)
    ax.set_xticks([])
    ax.tick_params(axis="y", labelsize=8.4, colors=MUTED, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("a. Geometría de medición", fontsize=10.5, fontweight="bold",
                 color=INK, loc="left", pad=26)
    leg = ax.legend(loc="lower left", bbox_to_anchor=(0.0, 0.995), ncol=6,
                    frameon=False, fontsize=8.4, handlelength=1.5,
                    columnspacing=1.1, handletextpad=0.5)
    for t in leg.get_texts():
        t.set_color(MUTED)


def metrics_view(ax):
    y = POS[FOCUS]
    t = np.array(YEARS, dtype=float)
    slope, intercept = np.polyfit(t, y, 1)
    span = t[-1] - t[0]
    epr = (y[-1] - y[0]) / span

    ax.axhspan(y.min(), y.max(), color=MUTED, alpha=0.09, zorder=0)
    ax.plot(t, intercept + slope * t, color=RED, linewidth=2.2, zorder=3)
    ax.plot([t[0], t[-1]], [y[0], y[-1]], color=INK, linewidth=1.5,
            linestyle=(0, (5, 3)), zorder=3)
    ax.plot(t, y, "o", markersize=8.5, color=RAMP[3], markeredgecolor="white",
            markeredgewidth=1.5, zorder=5)

    # SCE — envelope between the seaward-most and landward-most positions.
    ax.annotate("", xy=(1987.6, y.max()), xytext=(1987.6, y.min()),
                arrowprops=dict(arrowstyle="<|-|>", color=MUTED, linewidth=1.3))
    ax.text(1988.4, (y.max() + y.min()) / 2, f"SCE\n{y.max() - y.min():.0f} m",
            fontsize=8.6, color=MUTED, va="center", linespacing=1.4)

    # NSM — net movement between the first and the last observation.
    ax.annotate("", xy=(2028.5, y[-1]), xytext=(2028.5, y[0]),
                arrowprops=dict(arrowstyle="<|-|>", color=INK, linewidth=1.3))
    ax.text(2029.5, (y[0] + y[-1]) / 2, f"NSM\n{y[-1] - y[0]:.0f} m",
            fontsize=8.6, color=INK, va="center", linespacing=1.4)

    ax.text(1989.0, 142, f"EPR = NSM / {span:.0f} años = {epr:.2f} m/año",
            fontsize=9.2, color=INK, fontweight="bold", va="top")
    ax.text(1989.0, 137.6, "recta punteada — solo los dos extremos",
            fontsize=8.3, color=MUTED, va="top")
    ax.text(2013.0, 142, f"LRR = {slope:.2f} m/año",
            fontsize=9.2, color=RED, fontweight="bold", va="top")
    ax.text(2013.0, 137.6, "recta llena — las seis posiciones",
            fontsize=8.3, color=RED, va="top")

    ax.set_xlim(1986.2, 2038)
    ax.set_ylim(92, 145)
    ax.set_xticks(YEARS)
    ax.set_xticklabels(YEARS, fontsize=8.4, color=MUTED)
    ax.set_yticks([95, 105, 115, 125])
    ax.tick_params(axis="both", labelsize=8.4, colors=MUTED, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s_ in ax.spines.values():
        s_.set_visible(False)
    ax.set_ylabel("distancia a la línea base (m)", fontsize=9, color=MUTED)
    ax.set_title(f"b. Las cuatro métricas sobre la transecta T{FOCUS + 1}",
                 fontsize=10.5, fontweight="bold", color=INK, loc="left", pad=26)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.5),
                             gridspec_kw={"width_ratios": [1.0, 1.25]})
    plan_view(axes[0])
    metrics_view(axes[1])
    fig.text(0.005, -0.015,
             "Las transectas se trazan perpendiculares a una línea base común y cada una registra la distancia a la que la cruza cada línea de costa fechada.\n"
             "Sobre esa serie de distancias se calculan las cuatro métricas. La transecta elegida ilustra por qué EPR y LRR pueden diferir: una tendencia erosiva sostenida\n"
             "seguida de una recuperación final deja a la EPR, que solo mira los extremos, por debajo de la LRR, que pondera toda la serie. Los valores son sintéticos.",
             fontsize=8.3, color=MUTED, ha="left", va="top", linespacing=1.6)
    fig.tight_layout()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
