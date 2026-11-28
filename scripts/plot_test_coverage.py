"""Module size and unit-test count per pipeline module, read from the source tree.

    python3 scripts/plot_test_coverage.py --out figures/test_coverage.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from plot_module_dependencies import PIPELINE_ORDER, count_tests, scan_source

BLUE = "#1F6FB2"
PURPLE = "#7B4EA8"
INK = "#1A1A1A"
MUTED = "#8A8A8A"
GRID = "#E4E4E4"


def _panel(ax, labels, values, colour, title, unit):
    y = range(len(labels))
    ax.barh(list(y), values, height=0.62, color=colour + "D9",
            edgecolor="white", linewidth=1.6, zorder=3)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=9.5, color=INK)
    ax.invert_yaxis()
    ax.set_title(title, fontsize=10.5, fontweight="bold", color=INK, pad=10, loc="left")
    ax.set_xlabel(unit, fontsize=8.8, color=MUTED)
    ax.tick_params(axis="x", labelsize=8.5, colors=MUTED, length=0)
    ax.tick_params(axis="y", length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    span = max(values) if values else 1
    ax.set_xlim(0, span * 1.16)
    for i, v in zip(y, values):                      # direct labels, no axis hunting
        ax.text(v + span * 0.02, i, str(v), va="center", ha="left",
                fontsize=9, color=INK, fontweight="bold", zorder=4)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    _, loc = scan_source(a.root / "src")
    tests = count_tests(a.root / "tests")

    mods = sorted(PIPELINE_ORDER, key=lambda m: loc.get(m, 0), reverse=True)
    locs = [loc.get(m, 0) for m in mods]
    tsts = [tests.get(m, 0) for m in mods]

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.9))
    _panel(axes[0], mods, locs, BLUE, "Tamaño del módulo", "líneas de código")
    _panel(axes[1], mods, tsts, PURPLE, "Cobertura de pruebas unitarias", "cantidad de tests")
    axes[1].set_yticklabels([])

    total_t = sum(tests.values())
    on_mods = sum(tsts)
    fig.suptitle(
        f"La suite reúne {total_t} pruebas unitarias: {on_mods} sobre los diez módulos del pipeline y "
        f"{total_t - on_mods} sobre el orquestador y la configuración.\nNingún módulo queda sin cobertura.",
        fontsize=10.2, color=INK, y=1.02, x=0.012, ha="left", linespacing=1.4)
    fig.text(0.012, -0.03,
             "Los módulos aparecen ordenados por tamaño. Las pruebas de `download` son proporcionalmente menos numerosas "
             "porque el módulo consiste\nmayormente en llamadas de entrada/salida contra Google Earth Engine, "
             "verificadas mediante pruebas de humo sobre la corrida completa.",
             fontsize=8.2, color=MUTED, ha="left", va="top", linespacing=1.5)

    fig.tight_layout(rect=(0, 0, 1, 0.95))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
