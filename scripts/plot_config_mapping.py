"""Maps every top-level block of the pipeline YAML to the module that consumes it.

The block list is read from the config file itself, so the figure cannot drift
from the real schema.

    python3 scripts/plot_config_mapping.py --config config/pipeline.yaml --out figures/config_map.png
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

BLUE = "#1F6FB2"
PURPLE = "#7B4EA8"
INK = "#1A1A1A"
MUTED = "#8A8A8A"
LINE = "#C9C9C9"

# Which module reads each configuration block. GLOBAL blocks are read by the
# orchestrator and shared with every stage.
CONSUMERS: dict[str, list[str]] = {
    "gee_project":     ["__global__"],
    "output_dir":      ["__global__"],
    "aoi":             ["download", "changes"],
    "period":          ["download"],
    "sensors":         ["download", "preprocess"],
    "download":        ["download"],
    "preprocess":      ["preprocess"],
    "superresolution": ["superres"],
    "indices":         ["indices"],
    "extraction":      ["shoreline"],
    "tide":            ["tides"],
    "transects":       ["changes"],
    "changes":         ["changes"],
    "validation":      ["validation"],
    "forecast":        ["forecast"],
}
MODULES = ["download", "preprocess", "superres", "indices", "shoreline",
           "tides", "changes", "validation", "forecast"]


def read_blocks(path: Path) -> list[str]:
    return [m.group(1) for m in
            (re.match(r"^([a-z_0-9]+):", line) for line in path.read_text(encoding="utf-8").splitlines())
            if m]


def _box(ax, x, y, w, h, text, colour, bold=True, fs=9.5):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                boxstyle="round,pad=0.01,rounding_size=0.06",
                                facecolor=colour + "14", edgecolor=colour,
                                linewidth=1.3, zorder=3))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, color=colour,
            fontweight="bold" if bold else "normal", zorder=4)


def draw(blocks: list[str], n_configs: int, out: Path) -> None:
    step = 1.0
    left_x, right_x = 0.0, 4.6
    fig, ax = plt.subplots(figsize=(10.6, 7.6))

    ly = {b: -i * step for i, b in enumerate(blocks)}
    offset = (len(blocks) - len(MODULES)) / 2 * step
    ry = {m: -i * step - offset for i, m in enumerate(MODULES)}

    ax.set_xlim(left_x - 1.5, right_x + 1.5)
    ax.set_ylim(min(ly.values()) - 1.5, 1.5)
    ax.axis("off")

    for blk in blocks:                                   # connectors drawn first
        for dst in CONSUMERS.get(blk, []):
            if dst in ry:
                ax.annotate("", xy=(right_x - 1.05, ry[dst]), xytext=(left_x + 1.05, ly[blk]),
                            arrowprops=dict(arrowstyle="-|>", color=LINE, linewidth=1.1,
                                            connectionstyle="arc3,rad=0.12",
                                            shrinkA=2, shrinkB=2), zorder=1)

    for blk in blocks:
        glob = CONSUMERS.get(blk) == ["__global__"]
        _box(ax, left_x, ly[blk], 2.0, 0.62, f"{blk}:", MUTED if glob else PURPLE, fs=10)
        if glob:
            ax.text(left_x + 1.15, ly[blk], "leído por el orquestador", ha="left", va="center",
                    fontsize=8.2, color=MUTED, style="italic", zorder=4)

    for mod in MODULES:
        _box(ax, right_x, ry[mod], 2.0, 0.62, mod, BLUE, fs=10)

    ax.text(left_x, 1.15, "config/pipeline.yaml", ha="center", va="center",
            fontsize=11.5, fontweight="bold", color=PURPLE)
    ax.text(left_x, 0.72, "bloques declarativos", ha="center", va="center",
            fontsize=8.8, color=MUTED)
    ax.text(right_x, 1.15, "src/", ha="center", va="center",
            fontsize=11.5, fontweight="bold", color=BLUE)
    ax.text(right_x, 0.72, "módulos que los consumen", ha="center", va="center",
            fontsize=8.8, color=MUTED)

    ax.text(left_x - 1.45, min(ly.values()) - 0.95,
            f"Cada bloque del archivo alimenta exactamente la etapa que lo necesita: la correspondencia es casi uno a uno con los\n"
            f"módulos de src/. El repositorio contiene {n_configs} archivos de configuración distintos —la corrida de producción, el piloto,\n"
            f"la validación sobre acantilados y las cinco condiciones de la ablación de super-resolución— que producen {n_configs} experimentos\n"
            f"diferentes sin modificar una sola línea de código.",
            ha="left", va="top", fontsize=8.6, color=INK, linespacing=1.6)

    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("config/pipeline.yaml"))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    n = len(list(a.config.parent.glob("*.yaml")))
    draw(read_blocks(a.config), n, a.out)


if __name__ == "__main__":
    main()
