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
import os
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import contextily as cx
import numpy as np
import rasterio
from skimage import measure
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parent.parent
# THESIS_DATA_ROOT lets you point figure generation at an alternate results
# tree (e.g. "data/full" for the final multi-sensor 1986-2026 run) without
# touching the pilot run under "data". AOI/baseline are shared across runs.
DATA_ROOT = ROOT / os.environ.get("THESIS_DATA_ROOT", "data")
AOI_DIR  = ROOT / "data" / "aoi"
SL_DIR   = (DATA_ROOT / "processed" / "shorelines_corrected"
            if (DATA_ROOT / "processed" / "shorelines_corrected").exists()
            else DATA_ROOT / "processed" / "shorelines")
RES_DIR  = DATA_ROOT / "results"
RAW_MS_DIR = DATA_ROOT / "raw" / "necochea" / "S2" / "ms"
OUT_DIR  = DATA_ROOT / "qa" / "figuras"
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

# The keys upstream_pier / pier / downstream_pier are the historical config
# identifiers; the thesis text calls these zones proximal / intermedia / distal
# (see section 5.2.8, "Nota sobre nomenclatura en el codigo"). Figures must use
# the thesis names, never the internal keys.
# High-visibility hues (none occurring naturally in the scene) so the transects
# still read against a real satellite background: blue water, green vegetation,
# tan/white sand.
GROUP_COLORS = {
    "upstream_pier":   "#ffe100",  # yellow
    "pier":            "#ff2ec4",  # magenta
    "downstream_pier": "#ff5a00",  # orange-red
    "unassigned":      "#d9d9d9",  # light grey
}
GROUP_LABELS = {
    "upstream_pier":   "Proximal (≈1,7–2,5 km)",
    "pier":            "Intermedia (≈2,5–3,0 km)",
    "downstream_pier": "Distal (≈3,0–5,1 km)",
    "unassigned":      "Sin asignar (>5,1 km)",
}
GROUP_ORDER = ["upstream_pier", "pier", "downstream_pier", "unassigned"]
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

def fig_aoi_zones(basemap: str = "positron", scene_date: str | None = None) -> Path:
    use_scene = basemap == "scene"
    baseline = gpd.read_file(AOI_DIR / "baseline.geojson")
    target_crs = baseline.crs if use_scene else WEB
    aoi = gpd.read_file(AOI_DIR / "necochea_coast.geojson").to_crs(target_crs)
    baseline = baseline.to_crs(target_crs)
    transects = gpd.read_file(RES_DIR / "transects.geojson").to_crs(target_crs)

    figsize = (11, 5.8) if use_scene else (10, 6)
    fig, ax = plt.subplots(figsize=figsize, dpi=150)
    scene_bounds = None
    if use_scene:
        prefix = _pick_date_with_three_indices(scene_date)
        attr, scene_bounds = _add_scene_background(ax, prefix)

    # Unassigned transects first, so the three analysed zones draw over them.
    for grp in GROUP_ORDER[::-1]:
        sub = transects[transects["group"] == grp]
        if sub.empty:
            continue
        sub.plot(ax=ax, color=GROUP_COLORS[grp], linewidth=1.0,
                 alpha=0.65 if grp == "unassigned" else 0.9)
    aoi.boundary.plot(ax=ax, color="black", linewidth=1.1, linestyle="--")
    baseline.plot(ax=ax, color="black", linewidth=1.6)

    handles = [Line2D([0], [0], color=GROUP_COLORS[g], lw=2.4, label=GROUP_LABELS[g])
               for g in GROUP_ORDER]
    handles.append(Line2D([0], [0], color="black", lw=1.6,
                          label="Línea de base (trazado manual)"))
    handles.append(Line2D([0], [0], color="black", lw=1.1, ls="--", label="AOI"))
    ax.legend(handles=handles, loc="lower right", fontsize=8, framealpha=0.92)
    ax.set_title("Área de estudio: transectas agrupadas por distancia a las "
                 "escolleras del puerto de Quequén", fontsize=11)
    ax.set_axis_off()

    if use_scene:
        # The breakwaters themselves sit ~1,7 km west of the first transect,
        # outside this frame; the title already states the grouping criterion,
        # so no in-figure marker is drawn for them.
        ax.set_xlim(scene_bounds.left, scene_bounds.right)
        ax.set_ylim(scene_bounds.bottom, scene_bounds.top)
    else:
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


# Raw Sentinel-2 stack band order (see src/preprocess/cloud_mask.py):
# 0 = Blue (B2), 1 = Green (B3), 2 = Red (B4)
_S2_BLUE, _S2_GREEN, _S2_RED = 0, 1, 2


def _stretch(band: np.ndarray, low: float = 2.0, high: float = 98.0) -> np.ndarray:
    lo, hi = np.nanpercentile(band, [low, high])
    return np.clip((band.astype(np.float32) - lo) / max(hi - lo, 1e-6), 0, 1)


def _add_scene_background(ax, prefix: str):
    """Draw the actual Sentinel-2 scene used for this date as a true-colour
    background, in its native UTM CRS — the real acquisition the shorelines
    were extracted from, instead of a generic web-tile basemap.
    Returns (attribution, raster_bounds)."""
    scene = RAW_MS_DIR / f"{prefix}_ms.tif"
    with rasterio.open(scene) as src:
        data = src.read()
        bounds = src.bounds
    rgb = np.dstack([
        _stretch(data[_S2_RED]),
        _stretch(data[_S2_GREEN]),
        _stretch(data[_S2_BLUE]),
    ])
    ax.imshow(rgb, extent=(bounds.left, bounds.right, bounds.bottom, bounds.top),
              origin="upper")
    return "Imagen: Copernicus Sentinel-2 (ESA) — escena de la propia adquisición", bounds


def _pick_divergence_window(lines: dict[str, list[np.ndarray]], bounds,
                            width_m: float) -> tuple[float, float]:
    """Centre (x, y) of the stretch of coast where the three index lines
    diverge the most, averaged over a window of `width_m` along x. Scene
    edges are excluded so the inset never lands on a clipped contour."""
    from scipy.spatial import cKDTree
    ref = np.vstack(lines["aweinsh"])
    trees = [cKDTree(np.vstack(lines[k])) for k in ("ndwi", "mndwi") if lines[k]]
    spread = np.max([t.query(ref)[0] for t in trees], axis=0)
    margin = 0.1 * (bounds.right - bounds.left)
    best, best_score = None, -1.0
    for x0 in np.arange(bounds.left + margin, bounds.right - margin - width_m, width_m / 4):
        sel = (ref[:, 0] >= x0) & (ref[:, 0] < x0 + width_m)
        if sel.sum() < 10:
            continue
        score = float(np.median(spread[sel]))
        if score > best_score:
            best_score, best = score, (x0 + width_m / 2, float(np.median(ref[sel, 1])))
    return best


def fig_multi_index_concept(date_target: str | None = None,
                            inset_width_m: float = 450.0,
                            inset_center: tuple[float, float] | None = None,
                            inset_basemap: str = "imagery") -> Path:
    """Illustrative-only version of the multi-index comparison: computes the
    three indices directly from the raw scene and extracts their zero-crossing
    contour across the FULL frame, to show visually how they agree/diverge
    along the whole visible coastline. Not tied to the project's AOI or the
    real extraction pipeline (masking, tide correction, etc.) — see
    fig_multi_index() for the pipeline-accurate figure. Intended purely to
    convey the concept with a clearer, richer stretch of coast.
    """
    prefix = _pick_date_with_three_indices(date_target)
    ms_path = RAW_MS_DIR / f"{prefix}_ms.tif"
    sw_path = RAW_MS_DIR.parent / "swir" / f"{prefix}_swir.tif"

    with rasterio.open(ms_path) as src:
        ms = src.read().astype(np.float32)
        transform = src.transform
        scene_crs = src.crs
        bounds = src.bounds
    with rasterio.open(sw_path) as src:
        sw = src.read().astype(np.float32)

    # The SWIR product has a few fully no-data rows along the top/bottom edge
    # of this tile (all-zero) — left in, they read as a spurious water/land
    # step and trace a straight artifact line across the whole frame. Crop to
    # the rows that actually have SWIR data before computing MNDWI/AWEInsh.
    invalid_row = (sw[0] == 0).all(axis=1) | (sw[1] == 0).all(axis=1)
    valid_rows = np.where(~invalid_row)[0]
    r0, r1 = int(valid_rows.min()), int(valid_rows.max()) + 1

    scale = 10_000.0
    blue, green, red, nir = (ms[i, r0:r1] / scale for i in range(4))
    swir1, swir2 = sw[0, r0:r1] / scale, sw[1, r0:r1] / scale

    def _nd(a, b):
        return (a - b) / (a + b)

    indices = {
        "ndwi": _nd(green, nir),
        "mndwi": _nd(green, swir1),
        "aweinsh": 4.0 * (green - swir1) - (0.25 * nir + 2.75 * swir2),
    }

    rgb = np.dstack([_stretch(ms[2]), _stretch(ms[1]), _stretch(ms[0])])

    fig, ax = plt.subplots(figsize=(11, 6), dpi=150)
    ax.imshow(rgb, extent=(bounds.left, bounds.right, bounds.bottom, bounds.top),
              origin="upper")

    lines: dict[str, list[np.ndarray]] = {k: [] for k in indices}
    for idx_name, arr in indices.items():
        contours = measure.find_contours(arr, level=0.0)
        if not contours:
            continue
        max_len = max(len(c) for c in contours)
        for c in contours:
            if len(c) < 0.3 * max_len:
                continue  # drop small noise loops (turbidity patches, shadow)
            # c rows are relative to the r0:r1 crop — offset back before
            # applying the scene's affine transform.
            xs, ys = zip(*(transform * (col, row + r0) for row, col in c))
            lines[idx_name].append(np.column_stack([xs, ys]))
            ax.plot(xs, ys, color=INDEX_COLORS[idx_name], linewidth=0.9, alpha=0.75)

    handles = [Line2D([0], [0], color=INDEX_COLORS[k], lw=2, label=k.upper())
               for k in indices]
    ax.legend(handles=handles, loc="lower right", fontsize=9, framealpha=0.9)

    pretty_date = "-".join(prefix.split("-")[:3])
    ax.set_title(f"Líneas de costa multi-índice (umbral = 0) — {pretty_date}")
    ax.set_axis_off()
    ax.set_xlim(bounds.left, bounds.right)
    ax.set_ylim(bounds.bottom, bounds.top)

    attr = "Imagen: Copernicus Sentinel-2 (ESA) — escena de la propia adquisición"
    if inset_width_m <= 0:
        return _save(fig, f"fig_multi_index_concept_{pretty_date}.png", attr)

    # Zoom inset: magnifies a short stretch of coast so the sub-pixel
    # separation between the three lines is readable. The rest of the figure
    # is unchanged. Background: high-resolution imagery (different date and
    # tide than the S2 scene — reference only), falling back to the S2 pixels.
    cx0, cy0 = inset_center or _pick_divergence_window(lines, bounds, inset_width_m)
    inset_pos = [0.30, 0.03, 0.44, 0.44]  # over open water, clear of the coast and legend
    fig_w, fig_h = fig.get_size_inches()
    ax_box = ax.get_position()
    aspect = (inset_pos[3] * ax_box.height * fig_h) / (inset_pos[2] * ax_box.width * fig_w)
    half_w, half_h = inset_width_m / 2, inset_width_m * aspect / 2
    axins = ax.inset_axes(inset_pos, xlim=(cx0 - half_w, cx0 + half_w),
                          ylim=(cy0 - half_h, cy0 + half_h))
    axins.set_xticks([]); axins.set_yticks([])
    inset_note = ""
    try:
        provider, provider_attr = PROVIDERS[inset_basemap]
        cx.add_basemap(axins, source=provider, crs=scene_crs, zoom=18, attribution=False)
        inset_note = f" | Recuadro: {provider_attr} (fecha distinta, solo referencia)"
    except Exception as e:                                           # noqa: BLE001
        log.warning("Inset basemap unavailable (%s) — using S2 pixels", e.__class__.__name__)
        axins.imshow(rgb, extent=(bounds.left, bounds.right, bounds.bottom, bounds.top),
                     origin="upper", interpolation="nearest")
    for idx_name, segs in lines.items():
        for seg in segs:
            axins.plot(seg[:, 0], seg[:, 1], color=INDEX_COLORS[idx_name], linewidth=1.8)
    axins.set_xlim(cx0 - half_w, cx0 + half_w)
    axins.set_ylim(cy0 - half_h, cy0 + half_h)
    for sp in axins.spines.values():
        sp.set_edgecolor("white"); sp.set_linewidth(1.5)
    ax.indicate_inset_zoom(axins, edgecolor="white", linewidth=1.2, alpha=1.0)
    axins.text(0.02, 0.97, f"≈{inset_width_m:.0f} m", transform=axins.transAxes,
               va="top", fontsize=8, color="white",
               bbox=dict(facecolor="black", alpha=0.5, pad=2, lw=0))
    return _save(fig, f"fig_multi_index_concept_{pretty_date}_inset.png", attr + inset_note)


def fig_multi_index(date_target: str | None = None,
                    basemap: str = "imagery") -> Path:
    prefix = _pick_date_with_three_indices(date_target)
    use_scene = basemap == "scene"
    layers: dict[str, gpd.GeoDataFrame] = {}
    for idx in ["ndwi", "mndwi", "aweinsh"]:
        path = SL_DIR / f"{prefix}_{idx}.geojson"
        if not path.exists():
            continue
        gdf = gpd.read_file(path)
        # Native UTM CRS matches the raw scene raster exactly — no reprojection
        # needed when drawing over the real image; the tile basemaps need Web
        # Mercator instead.
        layers[idx] = gdf if use_scene else gdf.to_crs(WEB)
    date_key = prefix

    fig, ax = plt.subplots(figsize=(11, 6), dpi=150)
    scene_bounds = None
    if use_scene:
        attr, scene_bounds = _add_scene_background(ax, prefix)
    for idx, gdf in layers.items():
        gdf.plot(ax=ax, color=INDEX_COLORS[idx], linewidth=1.4,
                 alpha=0.85, label=idx.upper())
    ax.legend(loc="lower right", fontsize=9, framealpha=0.9)
    pretty_date = "-".join(date_key.split("-")[:3])
    ax.set_title(f"Líneas de costa multi-índice — {pretty_date}")
    ax.set_axis_off()
    if use_scene:
        # Show the full scene — this figure is illustrating the *concept*
        # (how the three indices agree/disagree on the same coastline), not
        # standing in for the study-area map, so the wider geographic context
        # matters more here than pixel-level zoom on the AOI.
        ax.set_xlim(scene_bounds.left, scene_bounds.right)
        ax.set_ylim(scene_bounds.bottom, scene_bounds.top)
    else:
        attr = _add_basemap(ax, basemap, zoom=ZOOM_DETAIL)
    return _save(fig, f"fig_multi_index_{pretty_date}_{basemap}.png", attr)


# ── Figure 3: transects coloured by EPR ──────────────────────────────────────

def fig_transects_epr(basemap: str = "positron", scene_date: str | None = None) -> Path:
    use_scene = basemap == "scene"
    t = gpd.read_file(RES_DIR / "transects.geojson")
    if not use_scene:
        t = t.to_crs(WEB)
    t = t[(t["group"] != "unassigned") & t["EPR"].notna()]

    figsize = (11, 5.8) if use_scene else (11, 6)
    fig, ax = plt.subplots(figsize=figsize, dpi=150)
    scene_bounds = None
    if use_scene:
        prefix = _pick_date_with_three_indices(scene_date)
        attr, scene_bounds = _add_scene_background(ax, prefix)

    vmax = max(abs(t["EPR"].quantile(0.05)), abs(t["EPR"].quantile(0.95)))
    norm = plt.Normalize(vmin=-vmax, vmax=+vmax)
    t.plot(ax=ax, column="EPR", cmap="RdBu", linewidth=2.0,
           norm=norm, legend=False)
    cbar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="RdBu"),
                        ax=ax, fraction=0.025, pad=0.02)
    cbar.set_label("EPR (m/año) — rojo = erosión, azul = acreción")
    ax.set_title("Tasa de cambio costero (EPR) por transecta")
    ax.set_axis_off()
    if use_scene:
        ax.set_xlim(scene_bounds.left, scene_bounds.right)
        ax.set_ylim(scene_bounds.bottom, scene_bounds.top)
    else:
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
    p.add_argument("--concept-inset", action="store_true",
                   help="Only regenerate the multi-index concept figure with zoom inset")
    args = p.parse_args()
    if args.concept_inset:
        fig_multi_index_concept(date_target=args.date)
        return
    ZOOM_AOI    = args.zoom_aoi
    ZOOM_DETAIL = args.zoom_detail

    fig_location()
    fig_aoi_zones(basemap=args.basemap)
    fig_multi_index(date_target=args.date, basemap="scene")
    fig_transects_epr(basemap=args.basemap)


if __name__ == "__main__":
    main()
