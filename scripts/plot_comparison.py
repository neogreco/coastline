"""Generate multi-index comparison figures.

Reads data/results/comparison_*.csv (output of --stage compare) and produces:
  fig_8_comparison_rmse        — bar chart RMSE between index pairs
  fig_8_comparison_transects   — per-transect mean difference heatmap

Output: data/qa/figuras/  (and /mnt/Documents--Tesis/figuras/ if available)
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE_DIR     = Path(__file__).resolve().parent.parent
RESULTS_DIR  = BASE_DIR / "data" / "results"
LOCAL_FIG_DIR = BASE_DIR / "data" / "qa" / "figuras"
MOUNT_FIG_DIR = Path("/mnt/Documents--Tesis/figuras")

_INDEX_LABELS = {"mndwi": "MNDWI", "ndwi": "NDWI", "aweinsh": "AWEInsh"}


def _fig_dirs() -> list[Path]:
    dirs = [LOCAL_FIG_DIR]
    if MOUNT_FIG_DIR.parent.exists():
        dirs.append(MOUNT_FIG_DIR)
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def _save(fig: plt.Figure, name: str) -> None:
    for d in _fig_dirs():
        out = d / f"{name}.png"
        fig.savefig(out, dpi=150, bbox_inches="tight")
        print(f"  saved → {out}")
    plt.close(fig)


# ── Figure 1: RMSE between index pairs ───────────────────────────────────────

def fig_comparison_rmse() -> None:
    print("fig_8_comparison_rmse …")
    path = RESULTS_DIR / "comparison_summary.csv"
    if not path.exists():
        print(f"  {path} not found — run --stage compare first")
        return

    df = pd.read_csv(path)
    labels = [
        f"{_INDEX_LABELS.get(r.index_a, r.index_a)} vs\n{_INDEX_LABELS.get(r.index_b, r.index_b)}"
        for _, r in df.iterrows()
    ]

    fig, ax = plt.subplots(figsize=(7, 4))
    x = np.arange(len(df))
    bars = ax.bar(x, df["RMSE"], color="#1565C0", width=0.5, zorder=3)
    ax.bar(x, df["mean_dist"], color="#90CAF9", width=0.5, alpha=0.7,
           zorder=2, label="Distancia media")

    for bar, val in zip(bars, df["RMSE"]):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 0.2,
                f"{val:.1f} m", ha="center", va="bottom", fontsize=9)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10)
    ax.set_ylabel("Distancia (m)")
    ax.set_title("RMSE entre líneas de costa extraídas con distintos índices", fontsize=11)
    ax.legend(["RMSE", "Distancia media"], fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    ax.set_ylim(bottom=0)
    fig.tight_layout()
    _save(fig, "fig_8_comparison_rmse")


# ── Figure 2: per-transect mean difference ────────────────────────────────────

def fig_comparison_transects() -> None:
    print("fig_8_comparison_transects …")
    path = RESULTS_DIR / "comparison_per_transect.csv"
    if not path.exists():
        print(f"  {path} not found — run --stage compare first")
        return

    df   = pd.read_csv(path)
    pairs = df.groupby(["index_a", "index_b"])

    n_pairs = len(pairs)
    fig, axes = plt.subplots(1, n_pairs, figsize=(6 * n_pairs, 4), squeeze=False)

    for ax, ((a, b), sub) in zip(axes[0], pairs):
        sub = sub.sort_values("transect_id")
        color = np.where(sub["mean_diff_m"] >= 0, "#1976D2", "#E53935")
        ax.barh(sub["transect_id"], sub["mean_diff_m"], color=color, height=0.7)
        ax.axvline(0, color="black", linewidth=0.8)
        label_a = _INDEX_LABELS.get(a, a)
        label_b = _INDEX_LABELS.get(b, b)
        ax.set_title(f"{label_a} − {label_b}", fontsize=10)
        ax.set_xlabel("Diferencia media (m)")
        ax.set_ylabel("ID transecta")
        ax.grid(axis="x", alpha=0.3)

    fig.suptitle("Diferencia de posición por transecta entre índices espectrales", fontsize=11)
    fig.tight_layout()
    _save(fig, "fig_8_comparison_transects")


# ── main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"Output dirs: {[str(d) for d in _fig_dirs()]}\n")
    fig_comparison_rmse()
    fig_comparison_transects()
    print("\nDone.")
