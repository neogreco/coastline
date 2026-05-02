"""Erosion timelapse — animated GIF of shoreline evolution over time.

Reads:
  data/processed/shorelines/*_<index>.geojson   (default: ndwi)
  data/aoi/baseline.geojson                     (reference baseline)
  data/aoi/necochea_coast.geojson               (AOI bbox)

Writes:
  data/qa/figuras/erosion_timelapse.gif

Each frame shows the shoreline of one date over a basemap, with the date label
and a fading trail of N previous shorelines so the viewer can see the "drift"
of the coastline over time.

Auto-detects available sensors and dates. Works with any subset (S2 only or
S2+Landsat) — caption updates automatically.

Tile basemap is added if internet is available; otherwise frames are saved
without basemap with a warning.
"""
from __future__ import annotations
import argparse
import logging
import re
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import contextily as cx
from matplotlib.animation import FuncAnimation, PillowWriter

ROOT = Path(__file__).resolve().parent.parent
SL_DIR  = ROOT / "data" / "processed" / "shorelines"
AOI_DIR = ROOT / "data" / "aoi"
OUT_DIR = ROOT / "data" / "qa" / "figuras"
OUT_DIR.mkdir(parents=True, exist_ok=True)

WEB = 3857
TRAIL_FRAMES = 6
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
SENSOR_RE = re.compile(r"_(S2|L5|L7|L8|L9)_")
log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(message)s")


def parse_meta(p: Path):
    md = DATE_RE.match(p.name)
    ms = SENSOR_RE.search(p.name)
    return (md.group(1), ms.group(1)) if md and ms else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="ndwi", choices=["ndwi", "mndwi", "aweinsh"])
    ap.add_argument("--basemap", default="positron",
                    choices=["positron", "imagery", "osm", "topo"])
    ap.add_argument("--fps", type=float, default=2.0,
                    help="Frames per second of the GIF (default: 2)")
    ap.add_argument("--zoom", type=int, default=14,
                    help="Tile zoom level (default: 14, ~9 m/pixel)")
    ap.add_argument("--max-frames", type=int, default=None,
                    help="Cap number of frames (default: all dates)")
    args = ap.parse_args()

    # Discover shoreline files for the chosen index, sorted by date
    files = []
    for p in SL_DIR.glob(f"*_{args.index}.geojson"):
        m = parse_meta(p)
        if m is None:
            continue
        date_s, sensor = m
        files.append((date_s, sensor, p))
    files.sort()
    if args.max_frames:
        files = files[:args.max_frames]
    log.info("Building timelapse with %d frames (index=%s)", len(files), args.index)
    if len(files) < 2:
        raise SystemExit("Need at least 2 shoreline files; run pipeline first.")

    # Load AOI for plot extent
    aoi = gpd.read_file(AOI_DIR / "necochea_coast.geojson").to_crs(WEB)
    bbox = aoi.total_bounds
    pad_x = (bbox[2] - bbox[0]) * 0.05
    pad_y = (bbox[3] - bbox[1]) * 0.05
    xmin, xmax = bbox[0] - pad_x, bbox[2] + pad_x
    ymin, ymax = bbox[1] - pad_y, bbox[3] + pad_y

    # Pre-load all shorelines (small files)
    shorelines = []
    for date_s, sensor, p in files:
        try:
            gdf = gpd.read_file(p).to_crs(WEB)
            shorelines.append((date_s, sensor, gdf))
        except Exception as e:
            log.warning("skip %s: %s", p.name, e)

    providers = {
        "positron": cx.providers.CartoDB.Positron,
        "imagery":  cx.providers.Esri.WorldImagery,
        "osm":      cx.providers.OpenStreetMap.Mapnik,
        "topo":     cx.providers.OpenTopoMap,
    }
    provider = providers[args.basemap]

    fig, ax = plt.subplots(figsize=(12, 6.5), dpi=140)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_axis_off()

    # Static basemap (rendered once, all frames reuse it)
    aoi.boundary.plot(ax=ax, color="black", linewidth=0.8, linestyle="--", alpha=0.4)
    try:
        cx.add_basemap(ax, source=provider, attribution=False, zoom=args.zoom)
    except Exception as e:
        log.warning("basemap unavailable (%s) — proceeding without", e.__class__.__name__)

    title = ax.set_title("", fontsize=12)
    sensors_seen = sorted({s for _, s, _ in shorelines})
    fig.text(0.5, 0.02,
             f"Sensores: {', '.join(sensors_seen)}  ·  Índice: {args.index.upper()}  ·  "
             f"{shorelines[0][0]} → {shorelines[-1][0]}",
             ha="center", fontsize=8, color="grey")
    fig.text(0.99, 0.02,
             "Mapa base © OSM contributors / proveedor seleccionado",
             ha="right", fontsize=6, color="grey")

    # Snapshot the basemap+AOI background once, restore each frame to clear shorelines
    fig.canvas.draw()
    background = fig.canvas.copy_from_bbox(ax.bbox)

    def _all_xy(gdf: gpd.GeoDataFrame):
        """Yield (xs, ys) for every line in a GeoDataFrame, exploding multi-parts."""
        for geom in gdf.geometry:
            if geom is None or geom.is_empty:
                continue
            geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
            for g in geoms:
                if hasattr(g, "xy"):
                    yield g.xy

    def animate(i: int):
        fig.canvas.restore_region(background)
        date_s, sensor, gdf = shorelines[i]
        new_artists = []
        # Trail: previous TRAIL_FRAMES frames with fading alpha (grey)
        for k in range(max(0, i - TRAIL_FRAMES), i):
            age = i - k
            alpha = max(0.05, 0.5 * (1 - age / (TRAIL_FRAMES + 1)))
            _, _, prev = shorelines[k]
            for xs, ys in _all_xy(prev):
                ln, = ax.plot(xs, ys, color="#888888",
                              linewidth=0.8, alpha=alpha)
                new_artists.append(ln)
        # Current shoreline (red, highlighted)
        for xs, ys in _all_xy(gdf):
            ln, = ax.plot(xs, ys, color="#d62728",
                          linewidth=1.8, alpha=0.9)
            new_artists.append(ln)
        title.set_text(f"Línea de costa — {date_s} ({sensor})")
        return new_artists + [title]

    interval_ms = int(1000.0 / args.fps)
    anim = FuncAnimation(fig, animate, frames=len(shorelines),
                         interval=interval_ms, blit=False, repeat=True)

    out_path = OUT_DIR / f"erosion_timelapse_{args.index}.gif"
    log.info("Writing %s (%d frames, %.1f fps)...", out_path.name,
             len(shorelines), args.fps)
    anim.save(str(out_path), writer=PillowWriter(fps=args.fps), dpi=140)
    plt.close(fig)
    log.info("Done — %s", out_path.relative_to(ROOT))


if __name__ == "__main__":
    main()
