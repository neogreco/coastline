"""Generate thesis figures from pipeline results.

Produces four figures:
  fig_8_shoreline_series     — all 234 shorelines overlaid, coloured by year
  fig_8_epr_by_transect      — EPR bar chart per transect, grouped by zone
  fig_8_nsm_by_transect      — NSM bar chart per transect, grouped by zone
  fig_8_validation           — our mean EPR by group vs. bibliographic reference

Output: data/qa/figuras/  (and /mnt/Documents--Tesis/figuras/ if available)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.cm as cm
import numpy as np
import pandas as pd
import rasterio

BASE_DIR = Path(__file__).resolve().parent.parent
# THESIS_DATA_ROOT lets you point at an alternate results tree (e.g.
# "data/full" for the final multi-sensor 1986-2026 run) without touching
# the pilot run under "data".
DATA_ROOT = BASE_DIR / os.environ.get("THESIS_DATA_ROOT", "data")

RESULTS_DIR   = DATA_ROOT / "results"
SHORELINES_DIR = (DATA_ROOT / "processed" / "shorelines_corrected"
                   if (DATA_ROOT / "processed" / "shorelines_corrected").exists()
                   else DATA_ROOT / "processed" / "shorelines")
LOCAL_FIG_DIR  = DATA_ROOT / "qa" / "figuras"
MOUNT_FIG_DIR  = Path("/mnt/Documents--Tesis/figuras")
RAW_S2_DIR     = DATA_ROOT / "raw" / "necochea" / "S2" / "ms"

# Zone names match the "group" column produced by the transect-grouping step.
# NOTE: the keys upstream_pier / pier / downstream_pier are historical and do
# NOT denote up-/down-drift position: the whole AOI lies downdrift (east) of the
# Quequen port breakwaters. They encode order of proximity to the structure and
# map to the proximal / intermedia / distal zones used in the thesis text.
# See thesis section 5.2.8 ("Nota sobre nomenclatura en el codigo").
_GROUP_COLORS = {
    "upstream_pier":   "#1F6FB2",   # blue   — proximal
    "pier":            "#A8720E",   # ochre  — intermedia
    "downstream_pier": "#1B8A6B",   # green  — distal
}
_GROUP_LABELS = {
    "upstream_pier":   "Proximal (~1,7-2,5 km)",
    "pier":            "Intermedia (~2,5-3,0 km)",
    "downstream_pier": "Distal (~3,0-5,1 km)",
}
_GROUP_ORDER = ["upstream_pier", "pier", "downstream_pier"]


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


def _pick_reference_scene() -> "Path | None":
    """Pick a single, roughly mid-series Sentinel-2 scene to use as a
    true-colour geographic reference behind the shoreline overlay. It is
    purely illustrative context (no one scene is authoritative for a
    40-year series) — the acquisition date is stated in the attribution
    text so it is never mistaken for the date of any plotted line."""
    if not RAW_S2_DIR.exists():
        return None
    candidates = sorted(RAW_S2_DIR.glob("*_ms.tif"))
    if not candidates:
        return None
    return candidates[len(candidates) // 2]


def _stretch_band(band: np.ndarray, low: float = 2.0, high: float = 98.0) -> np.ndarray:
    lo, hi = np.nanpercentile(band, [low, high])
    return np.clip((band.astype(np.float32) - lo) / max(hi - lo, 1e-6), 0, 1)


def _draw_reference_scene(ax: plt.Axes, scene_path: Path, fade_alpha: float = 0.45) -> str:
    """Draw a real Sentinel-2 true-colour scene as a faded background so the
    overlaid shorelines read against actual coastal geography (water, beach,
    breakwaters) instead of a blank canvas. The fade is a plain alpha blend
    against the white axes background, not a change to the colour stretch
    itself, so the underlying imagery stays a faithful (just lightened)
    rendering. Returns the attribution string."""
    with rasterio.open(scene_path) as src:
        data = src.read()
        bounds = src.bounds
    # Raw Sentinel-2 stack band order (see src/preprocess/cloud_mask.py):
    # 0 = Blue (B2), 1 = Green (B3), 2 = Red (B4)
    rgb = np.dstack([
        _stretch_band(data[2]),
        _stretch_band(data[1]),
        _stretch_band(data[0]),
    ])
    ax.imshow(rgb, extent=(bounds.left, bounds.right, bounds.bottom, bounds.top),
              origin="upper", alpha=fade_alpha, zorder=0)
    date = scene_path.name[:10]
    return (f"Imagen de fondo: Copernicus Sentinel-2 (ESA), escena de referencia "
            f"{date} (atenuada) — no corresponde a una fecha puntual de la serie")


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

    attribution = None
    scene_path = _pick_reference_scene()
    if scene_path is not None:
        attribution = _draw_reference_scene(ax, scene_path)

    for fpath, year in zip(files, years):
        gdf = gpd.read_file(fpath)
        if gdf.empty:
            continue
        # Slightly thicker/opaquer than the original blank-canvas version so
        # the lines still stand out once the reference scene is behind them.
        gdf.plot(ax=ax, color=cmap(norm(year)), linewidth=0.6, alpha=0.75, zorder=2)

    sm = cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax, pad=0.01, aspect=40)
    cbar.set_label("Año", fontsize=10)

    ax.set_title("Serie temporal de líneas de costa — Necochea/Quequén (MNDWI)", fontsize=12)
    ax.set_xlabel("Easting (m)"); ax.set_ylabel("Northing (m)")
    ax.ticklabel_format(style="sci", axis="both", scilimits=(5, 5))
    ax.set_aspect("equal")
    if attribution:
        fig.text(0.01, 0.005, attribution, fontsize=6, color="grey")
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
        .query(f"{group_col} != 'unassigned'")
        .groupby(group_col)["EPR"]
        .mean()
        .rename_axis("group")
    )

    # Per-zone reference values from Merlotto et al. (2014), Table 1, period
    # 1967-2004. The whole AOI lies EAST (downdrift) of the port, between ~1.7
    # and ~7.7 km from the breakwaters, so every zone is matched against a
    # Quequen sector; the "West of the port" accretion value (+0.65 m/yr) is
    # NOT comparable and is deliberately excluded. See thesis section 6.5,
    # "Criterio de emparejamiento geografico con la referencia".
    #   proximal   -> "East of the port"                       -0.40
    #   intermedia -> East-of-port / Bahia de los Vientos       -0.43 (midpoint)
    #   distal     -> "Bahia de los Vientos"                    -0.46
    # Isla et al. (2009) is NOT used as a quantitative reference: that paper
    # does not tabulate per-sector shoreline change rates.
    ref_sources = {
        "Merlotto et al. 2014 (sectores de Quequén)": {
            "upstream_pier":   -0.40,
            "pier":            -0.43,
            "downstream_pier": -0.46,
        },
    }
    rmse_note = ("RMSE vs. Merlotto et al. (2014): 0,39 m/año sobre la serie con corrección mareal · "
                 "0,08 m/año sobre la serie sin corregir (ver apartado 6.4)")

    groups  = [g for g in _GROUP_ORDER if g in our_mean.index]
    n_g     = len(groups)
    n_refs  = len(ref_sources)
    width   = 0.32
    x       = np.arange(n_g)

    fig, ax = plt.subplots(figsize=(9, 5.5))

    ax.bar(x - width / 2, [our_mean.get(g, np.nan) for g in groups],
           width=width, label="Nuestro EPR (media, 1986–2026)", color="#1F6FB2", zorder=3)

    ref_colors = ["#C4452E"]
    for i, (src, vals) in enumerate(ref_sources.items()):
        ax.bar(x + width / 2, [vals.get(g, np.nan) for g in groups],
               width=width, label=src, color=ref_colors[i], alpha=0.85, zorder=3)

    ax.axhline(0, color="black", linewidth=0.8, linestyle="--")
    ax.set_xticks(x)
    ax.set_xticklabels([_GROUP_LABELS.get(g, g) for g in groups], fontsize=9)
    ax.set_ylabel("EPR (m/año)")
    ax.set_title("Validación: EPR calculado vs. referencia bibliográfica\npor zona de distancia a las escolleras (Merlotto et al. 2014)", fontsize=12)
    ax.set_xlabel("Distancia creciente a las escolleras del puerto de Quequén  →", fontsize=9)
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.text(0.01, -0.02, rmse_note, fontsize=8, color="grey")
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
