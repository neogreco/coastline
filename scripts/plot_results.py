"""Generate thesis figures from pipeline results.

Produces four figures:
  fig_8_shoreline_series     — all 234 shorelines overlaid, coloured by year
  fig_8_epr_by_transect      — EPR bar chart per transect, grouped by zone
  fig_8_nsm_by_transect      — NSM bar chart per transect, grouped by zone
  fig_8_validation           — our mean EPR by group vs. bibliographic reference

Output: data/qa/figuras/  (and /mnt/Documents--Tesis/figuras/ if available)
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.cm as cm
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent

RESULTS_DIR   = BASE_DIR / "data" / "results"
SHORELINES_DIR = BASE_DIR / "data" / "processed" / "shorelines"
LOCAL_FIG_DIR  = BASE_DIR / "data" / "qa" / "figuras"
MOUNT_FIG_DIR  = Path("/mnt/Documents--Tesis/figuras")

_GROUP_COLORS = {
    "upstream_muelle":   "#2196F3",   # blue
    "muelle":            "#FF9800",   # orange
    "downstream_muelle": "#4CAF50",   # green
}
_GROUP_LABELS = {
    "upstream_muelle":   "Upstream del muelle",
    "muelle":            "Zona del muelle",
    "downstream_muelle": "Downstream del muelle",
}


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


# ── Figure 1: shoreline time series ──────────────────────────────────────────

def fig_shoreline_series() -> None:
    print("fig_8_shoreline_series …")
    files = sorted(SHORELINES_DIR.glob("*_mndwi.geojson"))
    if not files:
        print("  no shoreline GeoJSONs found — skipping")
        return

    # Parse years for colour mapping
    years = [int(f.name[:4]) for f in files]
    y_min, y_max = min(years), max(years)
    norm  = mcolors.Normalize(vmin=y_min, vmax=y_max)
    cmap  = plt.colormaps["plasma_r"]

    fig, ax = plt.subplots(figsize=(12, 5))

    for fpath, year in zip(files, years):
        gdf = gpd.read_file(fpath)
        if gdf.empty:
            continue
        gdf.plot(ax=ax, color=cmap(norm(year)), linewidth=0.4, alpha=0.6)

    sm = cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax, pad=0.01, aspect=40)
    cbar.set_label("Año", fontsize=10)

    ax.set_title("Serie temporal de líneas de costa — Necochea/Quequén (MNDWI)", fontsize=12)
    ax.set_xlabel("Easting (m)"); ax.set_ylabel("Northing (m)")
    ax.ticklabel_format(style="sci", axis="both", scilimits=(5, 5))
    ax.set_aspect("equal")
    fig.tight_layout()
    _save(fig, "fig_8_shoreline_series")


# ── Figure 2: EPR by transect ─────────────────────────────────────────────────

def fig_epr_by_transect() -> None:
    print("fig_8_epr_by_transect …")
    df = pd.read_csv(RESULTS_DIR / "changes.csv")
    if "EPR" not in df.columns:
        print("  EPR column missing — skipping")
        return

    # Use group_x if group column was renamed during GeoJSON export
    group_col = "group" if "group" in df.columns else "group_x"

    fig, ax = plt.subplots(figsize=(14, 5))
    for group, sub in df.groupby(group_col):
        color = _GROUP_COLORS.get(group, "#999")
        label = _GROUP_LABELS.get(group, group)
        ax.bar(sub["transect_id"], sub["EPR"], color=color, label=label, width=0.8)

    ax.axhline(0, color="black", linewidth=0.8, linestyle="--")
    ax.set_xlabel("ID de transecta")
    ax.set_ylabel("EPR (m/año)")
    ax.set_title("Tasa de variación EPR por transecta — Necochea/Quequén", fontsize=12)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    _save(fig, "fig_8_epr_by_transect")


# ── Figure 3: NSM by transect ─────────────────────────────────────────────────

def fig_nsm_by_transect() -> None:
    print("fig_8_nsm_by_transect …")
    df = pd.read_csv(RESULTS_DIR / "changes.csv")
    if "NSM" not in df.columns:
        print("  NSM column missing — skipping")
        return

    group_col = "group" if "group" in df.columns else "group_x"

    fig, ax = plt.subplots(figsize=(14, 5))
    for group, sub in df.groupby(group_col):
        color = _GROUP_COLORS.get(group, "#999")
        label = _GROUP_LABELS.get(group, group)
        ax.bar(sub["transect_id"], sub["NSM"], color=color, label=label, width=0.8)

    ax.axhline(0, color="black", linewidth=0.8, linestyle="--")
    ax.set_xlabel("ID de transecta")
    ax.set_ylabel("NSM (m)")
    ax.set_title("Movimiento neto de la línea de costa (NSM) por transecta — Necochea/Quequén", fontsize=12)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    _save(fig, "fig_8_nsm_by_transect")


# ── Figure 4: validation comparison ──────────────────────────────────────────

def fig_validation() -> None:
    print("fig_8_validation …")
    df = pd.read_csv(RESULTS_DIR / "changes.csv")
    group_col = "group" if "group" in df.columns else "group_x"

    our_mean = (
        df.dropna(subset=["EPR"])
        .groupby(group_col)["EPR"]
        .mean()
        .rename_axis("group")
    )

    ref_sources = {
        "Merlotto et al. 2014": {
            "upstream_muelle":    -1.8,
            "muelle":             -0.4,
            "downstream_muelle":   1.6,
        },
        "Isla et al. 2009": {
            "upstream_muelle":    -2.1,
            "downstream_muelle":   1.3,
        },
    }

    groups  = sorted(our_mean.index)
    n_g     = len(groups)
    n_refs  = len(ref_sources)
    n_bars  = 1 + n_refs
    width   = 0.22
    x       = np.arange(n_g)

    fig, ax = plt.subplots(figsize=(10, 5))

    ax.bar(x - width, [our_mean.get(g, np.nan) for g in groups],
           width=width, label="Nuestro EPR (media)", color="#1565C0", zorder=3)

    ref_colors = ["#E65100", "#2E7D32"]
    for i, (src, vals) in enumerate(ref_sources.items()):
        ax.bar(x + width * i, [vals.get(g, np.nan) for g in groups],
               width=width, label=src, color=ref_colors[i], alpha=0.8, zorder=3)

    ax.axhline(0, color="black", linewidth=0.8, linestyle="--")
    ax.set_xticks(x)
    ax.set_xticklabels([_GROUP_LABELS.get(g, g) for g in groups], fontsize=9)
    ax.set_ylabel("EPR (m/año)")
    ax.set_title("Validación: EPR calculado vs. referencias bibliográficas", fontsize=12)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    _save(fig, "fig_8_validation")


# ── main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"Output dirs: {[str(d) for d in _fig_dirs()]}\n")
    fig_shoreline_series()
    fig_epr_by_transect()
    fig_nsm_by_transect()
    fig_validation()
    print("\nDone.")
