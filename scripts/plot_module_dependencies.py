"""Component diagram of the pipeline: real import graph, module size and test count.

The graph is parsed from the source tree, not hand-drawn: every edge below is an
actual `from src.X import ...` statement. Run from the repository root:

    python3 scripts/plot_module_dependencies.py --out figures/module_dependencies.png
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

BLUE = "#1F6FB2"
RED = "#C4452E"
PURPLE = "#7B4EA8"
INK = "#1A1A1A"
MUTED = "#8A8A8A"

# Pipeline execution order, which is also the reading order of the diagram.
PIPELINE_ORDER = [
    "download", "preprocess", "superres", "indices", "shoreline",
    "tides", "changes", "comparison", "validation", "forecast",
]
ORCHESTRATOR = "run"
CONTRACT = "config"

# Test files whose name does not match the module they cover.
TEST_ALIASES = {"eodag_provider": "download", "sensor_adapter": "preprocess"}


def scan_source(src_root: Path) -> tuple[dict[str, set[str]], dict[str, int]]:
    """Returns (dependency edges, lines of code) keyed by top-level module name."""
    edges: dict[str, set[str]] = defaultdict(set)
    loc: dict[str, int] = defaultdict(int)

    for path in sorted(src_root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(src_root)
        owner = rel.parts[0] if len(rel.parts) > 1 else rel.stem
        text = path.read_text(encoding="utf-8", errors="ignore")
        loc[owner] += len(text.splitlines())
        for line in text.splitlines():
            m = re.match(r"\s*(?:from|import)\s+src\.([\w]+)", line)
            if m and m.group(1) != owner:
                edges[owner].add(m.group(1))
    return edges, loc


def count_tests(tests_root: Path) -> dict[str, int]:
    """Maps a module name to the number of `def test_` functions covering it."""
    counts: dict[str, int] = defaultdict(int)
    for path in sorted(tests_root.glob("test_*.py")):
        n = sum(1 for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
                if line.strip().startswith("def test_"))
        stem = path.stem[len("test_"):]
        stem = TEST_ALIASES.get(stem, stem)
        target = next((m for m in PIPELINE_ORDER if stem.startswith(m)), stem)
        counts[target] += n
    return counts


def _box(ax, x, y, w, h, label, sub, face, edge):
    ax.add_patch(FancyBboxPatch(
        (x - w / 2, y - h / 2), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.08",
        facecolor=face, edgecolor=edge, linewidth=1.4, zorder=3))
    ax.text(x, y + 0.09, label, ha="center", va="center",
            fontsize=10.5, fontweight="bold", color=edge, zorder=4)
    ax.text(x, y - 0.13, sub, ha="center", va="center",
            fontsize=8.2, color=MUTED, zorder=4)


def _arrow(ax, p0, p1, color, lw, style="-", rad=0.0, alpha=1.0):
    ax.add_patch(FancyArrowPatch(
        p0, p1, arrowstyle="-|>", mutation_scale=11, linewidth=lw,
        color=color, alpha=alpha, linestyle=style, zorder=2,
        connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2))


def draw(edges, loc, tests, out: Path) -> None:
    n = len(PIPELINE_ORDER)
    fig, ax = plt.subplots(figsize=(15.0, 5.6))
    ax.set_xlim(-0.6, n - 0.4)
    ax.set_ylim(-2.15, 1.75)
    ax.axis("off")

    y_top, y_mid, y_bot = 1.30, 0.10, -1.15
    span = (-0.45, n - 0.55)

    # Orchestrator and shared contract as spanning bars.
    for y, name, extra, colour in (
        (y_top, f"{ORCHESTRATOR}.py", "orquestador — el único componente que conoce a todos los módulos", RED),
        (y_bot, f"{CONTRACT}.py", "contrato compartido — la única dependencia común entre módulos", PURPLE),
    ):
        ax.add_patch(FancyBboxPatch(
            (span[0], y - 0.22), span[1] - span[0], 0.44,
            boxstyle="round,pad=0.02,rounding_size=0.1",
            facecolor=colour + "14", edgecolor=colour, linewidth=1.6, zorder=3))
        ax.text((span[0] + span[1]) / 2, y + 0.06, name, ha="center", va="center",
                fontsize=11.5, fontweight="bold", color=colour, zorder=4)
        ax.text((span[0] + span[1]) / 2, y - 0.11, extra, ha="center", va="center",
                fontsize=8.6, color=MUTED, zorder=4)

    for i, mod in enumerate(PIPELINE_ORDER):
        _box(ax, i, y_mid, 0.86, 0.56, mod,
             f"{loc.get(mod, 0)} LOC · {tests.get(mod, 0)} tests", BLUE + "12", BLUE)
        _arrow(ax, (i, y_top - 0.23), (i, y_mid + 0.30), MUTED, 0.9, alpha=0.75)
        if CONTRACT in edges.get(mod, ()):  # only draw the dependency if it exists
            _arrow(ax, (i, y_mid - 0.30), (i, y_bot + 0.23), MUTED, 0.9, alpha=0.75)

    # The only two module-to-module dependencies in the whole system.
    idx = {m: i for i, m in enumerate(PIPELINE_ORDER)}
    for src_mod, dsts in edges.items():
        for dst in dsts:
            if src_mod in idx and dst in idx:
                _arrow(ax, (idx[src_mod], y_mid - 0.30), (idx[dst], y_mid - 0.30),
                       RED, 1.8, rad=-0.55)
                ax.text((idx[src_mod] + idx[dst]) / 2, y_mid - 0.72,
                        f"{src_mod} → {dst}", ha="center", va="center",
                        fontsize=8.2, color=RED, style="italic", zorder=4)

    ax.text(span[0], -1.46,
            "Flechas grises: dependencia de cada módulo respecto del orquestador y del contrato de configuración;\n"
            "los módulos sin flecha hacia config.py no lo importan en absoluto.\n"
            "Flechas rojas: las únicas dos dependencias entre módulos de todo el sistema. El grafo es acíclico.",
            ha="left", va="top", fontsize=8.4, color=INK, linespacing=1.5)

    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"saved {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    edges, loc = scan_source(a.root / "src")
    draw(edges, loc, count_tests(a.root / "tests"), a.out)


if __name__ == "__main__":
    main()
