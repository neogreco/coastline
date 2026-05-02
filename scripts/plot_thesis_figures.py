"""Generate publication-ready figures for thesis §4 and §8.

Outputs go to `data/qa/figuras/`. Each figure layers project results over an
OSM-family basemap via contextily, with explicit attribution.

Run:
    python scripts/plot_thesis_figures.py

Optional CLI:
    --date YYYY-MM-DD       sample date for multi-index figure (default: 2018-06-15
                            or nearest available)
    --basemap {osm,positron,topo,imagery}  preferred basemap (default: positron)
"""
from __future__ import annotations
import argparse
import logging
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import contextily as cx
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parent.parent
AOI_DIR  = ROOT / "data" / "aoi"
SL_DIR   = ROOT / "data" / "processed" / "shorelines"
RES_DIR  = ROOT / "data" / "results"
OUT_DIR  = ROOT / "data" / "qa" / "figuras"
OUT_DIR.mkdir(parents=True, exist_ok=True)

WEB = 3857  # Web Mercator for tile basemaps

# Tile zoom levels — higher = sharper tiles but more requests.
# Provider tile usage policies: OSM caps ~zoom 19, ESRI/CartoDB ~zoom 18.
ZOOM_OVERVIEW = 8    # location map (regional context)
ZOOM_AOI      = 14   # AOI 4 km — gives ~9-10 m/pixel tiles
ZOOM_DETAIL   = 16   # multi-index single-date — ~2.5 m/pixel tiles, sharp

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(message)s")

PROVIDERS = {
    "osm":      (cx.providers.OpenStreetMap.Mapnik,
                 "Mapa base © OpenStreetMap contributors (ODbL)"),
    "positron": (cx.providers.CartoDB.Positron,
                 "Mapa base © OpenStreetMap contributors, © CartoDB"),
    "topo":     (cx.providers.OpenTopoMap,
                 "Mapa base © OpenTopoMap (CC-BY-SA), datos OSM (ODbL)"),
    "imagery":  (cx.providers.Esri.WorldImagery,
                 "Imagen: Esri, Maxar, Earthstar Geographics, GIS User Community"),
}

GROUP_COLORS = {
    "upstream_pier":   "#2a5d8a",
    "pier":            "#d96b3e",
    "downstream_pier": "#3a7a4a",
    "unassigned":      "#999999",
}
INDEX_COLORS = {"ndwi": "#1f77b4", "mndwi": "#ff7f0e", "aweinsh": "#2ca02c"}


def _add_basemap(ax, key: str, zoom: int | str = "auto") -> str:
    """Add basemap; zoom can be int (force) or 'auto' (contextily decides)."""
    provider, attribution = PROVIDERS[key]
    kwargs: dict = {"source": provider, "attribution": False}
    if zoom != "auto":
        kwargs["zoom"] = int(zoom)
    try:
        cx.add_basemap(ax, **kwargs)
    except Exception as e:                                           # noqa: BLE001
        log.warning("Basemap %s unavailable (%s) — saving without basemap",
                    key, e.__class__.__name__)
        attribution = "(sin basemap — verificar acceso a internet del proveedor)"
    return attribution


def _save(fig, name: str, attribution: str, dpi: int = 250) -> Path:
    fig.text(0.01, 0.005, attribution, fontsize=6, color="grey")
    out = OUT_DIR / name
    fig.savefig(out, bbox_inches="tight", dpi=dpi)
    plt.close(fig)
    log.info("Saved %s", out.relative_to(ROOT))
    return out


# ── Figure 1: AOI overview with zones ────────────────────────────────────────

def fig_aoi_zones(basemap: str = "positron") -> Path:
    aoi      = gpd.read_file(AOI_DIR / "necochea_coast.geojson").to_crs(WEB)
    baseline = gpd.read_file(AOI_DIR / "baseline.geojson").to_crs(WEB)
    transects = gpd.read_file(RES_DIR / "transects.geojson").to_crs(WEB)
    transects = transects[transects["group"] != "unassigned"]

    fig, ax = plt.subplots(figsize=(10, 6), dpi=150)
    aoi.boundary.plot(ax=ax, color="black", linewidth=1.0, linestyle="--")
    baseline.plot(ax=ax, color="black", linewidth=1.5)
    for grp, sub in transects.groupby("group"):
        sub.plot(ax=ax, color=GROUP_COLORS.get(grp, "#999"),
                 linewidth=0.6, alpha=0.7)
    handles = [Line2D([0], [0], color=GROUP_COLORS[g], lw=2, label=g)
               for g in ["upstream_pier", "pier", "downstream_pier"]]
    handles.append(Line2D([0], [0], color="black", lw=1.5, label="Baseline (manual)"))
    handles.append(Line2D([0], [0], color="black", lw=1.0, ls="--", label="AOI"))
    ax.legend(handles=handles, loc="lower right", fontsize=8, framealpha=0.9)
    ax.set_title("AOI Necochea–Quequén — transectos por zona del muelle")
    ax.set_axis_off()
    attr = _add_basemap(ax, basemap, zoom=ZOOM_AOI)
    return _save(fig, f"fig_aoi_zones_{basemap}.png", attr)


# ── Figure 2: multi-index shorelines on a single date ────────────────────────

def _pick_date_with_three_indices(target: str | None) -> str:
    """Return the scene prefix (everything before the index) shared by all 3 indices."""
    files = list(SL_DIR.glob("*_necochea_*.geojson"))
    by_prefix: dict[str, set[str]] = {}
    for f in files:
        # filename: <date>_<sat>_<tile>_<site>_<index>.geojson
        prefix, idx = f.stem.rsplit("_", 1)
        by_prefix.setdefault(prefix, set()).add(idx)
    triples = sorted(p for p, s in by_prefix.items()
                     if {"ndwi", "mndwi", "aweinsh"} <= s)
    if not triples:
        raise FileNotFoundError("No date with all three indices available.")
    if target:
        target_norm = target.replace("-", "")[:8]
        for p in triples:
            if target_norm in p.replace("-", "").replace("_", ""):
                return p
        log.warning("Target %s not found; falling back to %s",
                    target, triples[len(triples) // 2])
    return triples[len(triples) // 2]


def fig_multi_index(date_target: str | None = None,
                    basemap: str = "imagery") -> Path:
    prefix = _pick_date_with_three_indices(date_target)
    layers: dict[str, gpd.GeoDataFrame] = {}
    for idx in ["ndwi", "mndwi", "aweinsh"]:
        path = SL_DIR / f"{prefix}_{idx}.geojson"
        if not path.exists():
            continue
        layers[idx] = gpd.read_file(path).to_crs(WEB)
    date_key = prefix

    fig, ax = plt.subplots(figsize=(11, 6), dpi=150)
    for idx, gdf in layers.items():
        gdf.plot(ax=ax, color=INDEX_COLORS[idx], linewidth=1.4,
                 alpha=0.85, label=idx.upper())
    ax.legend(loc="lower right", fontsize=9, framealpha=0.9)
    pretty_date = "-".join(date_key.split("-")[:3])
    ax.set_title(f"Líneas de costa multi-índice — {pretty_date}")
    ax.set_axis_off()
    attr = _add_basemap(ax, basemap, zoom=ZOOM_DETAIL)
    return _save(fig, f"fig_multi_index_{pretty_date}_{basemap}.png", attr)


# ── Figure 3: transects coloured by EPR ──────────────────────────────────────

def fig_transects_epr(basemap: str = "positron") -> Path:
    t = gpd.read_file(RES_DIR / "transects.geojson").to_crs(WEB)
    t = t[(t["group"] != "unassigned") & t["EPR"].notna()]

    fig, ax = plt.subplots(figsize=(11, 6), dpi=150)
    vmax = max(abs(t["EPR"].quantile(0.05)), abs(t["EPR"].quantile(0.95)))
    norm = plt.Normalize(vmin=-vmax, vmax=+vmax)
    sc = t.plot(ax=ax, column="EPR", cmap="RdBu", linewidth=2.0,
                norm=norm, legend=False)
    cbar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="RdBu"),
                        ax=ax, fraction=0.025, pad=0.02)
    cbar.set_label("EPR (m/año) — rojo = erosión, azul = acreción")
    ax.set_title("Tasa de cambio costero (EPR) por transecto")
    ax.set_axis_off()
    attr = _add_basemap(ax, basemap, zoom=ZOOM_AOI)
    return _save(fig, f"fig_transects_epr_{basemap}.png", attr)


# ── Figure 4: location map (small-scale, contextual) ─────────────────────────

def fig_location() -> Path:
    aoi = gpd.read_file(AOI_DIR / "necochea_coast.geojson").to_crs(WEB)
    bbox = aoi.total_bounds
    pad_x = (bbox[2] - bbox[0]) * 8
    pad_y = (bbox[3] - bbox[1]) * 8

    fig, ax = plt.subplots(figsize=(8, 8), dpi=150)
    aoi.boundary.plot(ax=ax, color="red", linewidth=2.0)
    ax.set_xlim(bbox[0] - pad_x, bbox[2] + pad_x)
    ax.set_ylim(bbox[1] - pad_y, bbox[3] + pad_y)
    ax.set_title("Ubicación del área de estudio — costa atlántica argentina")
    ax.set_axis_off()
    attr = _add_basemap(ax, "osm", zoom=ZOOM_OVERVIEW)
    return _save(fig, "fig_location_osm.png", attr)


def main() -> None:
    global ZOOM_AOI, ZOOM_DETAIL
    p = argparse.ArgumentParser()
    p.add_argument("--date", default=None,
                   help="Sample date (YYYY-MM-DD) for multi-index figure")
    p.add_argument("--basemap", default="positron",
                   choices=list(PROVIDERS.keys()))
    p.add_argument("--zoom-aoi", type=int, default=ZOOM_AOI,
                   help=f"Tile zoom for AOI/transects figures (default: {ZOOM_AOI})")
    p.add_argument("--zoom-detail", type=int, default=ZOOM_DETAIL,
                   help=f"Tile zoom for multi-index figure (default: {ZOOM_DETAIL})")
    p.add_argument("--dpi", type=int, default=250,
                   help="Output DPI (default: 250 — sufficient for A4 print)")
    args = p.parse_args()
    ZOOM_AOI    = args.zoom_aoi
    ZOOM_DETAIL = args.zoom_detail

    fig_location()
    fig_aoi_zones(basemap=args.basemap)
    fig_multi_index(date_target=args.date, basemap="imagery")
    fig_transects_epr(basemap=args.basemap)


if __name__ == "__main__":
    main()
