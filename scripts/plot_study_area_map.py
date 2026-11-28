"""Locator map and Sentinel-2 view of the study area with the AOI and its zones.

    python3 plot_study_area_map.py --out fig.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.patches import Rectangle
from mpl_toolkits.basemap import Basemap
from rasterio.warp import transform_bounds

INK, MUTED = "#1A1A1A", "#8A8A8A"
BLUE, RED, PURPLE, GREEN = "#1F6FB2", "#C4452E", "#7B4EA8", "#1B8A6B"
LAND, SEA = "#EFEAE0", "#DCE7F5"

ZONE_COLOUR = {"upstream_pier": BLUE, "pier": PURPLE, "downstream_pier": RED}
ZONE_LABEL = {"upstream_pier": "upstream (Necochea)", "pier": "escolleras", "downstream_pier": "downstream (Quequén)"}


def stretch(band, lo=2, hi=98):
    a, b = np.percentile(band[band > 0], [lo, hi])
    return np.clip((band.astype(float) - a) / max(b - a, 1e-6), 0, 1)


def locator(ax, lon, lat):
    m = Basemap(projection="cyl", llcrnrlon=-74, llcrnrlat=-56,
                urcrnrlon=-52, urcrnrlat=-21, resolution="l", ax=ax)
    m.drawmapboundary(fill_color=SEA, linewidth=0.8, color="#BFCEDF")
    m.fillcontinents(color=LAND, lake_color=SEA)
    m.drawcountries(linewidth=0.7, color="#B5AA97")
    m.drawcoastlines(linewidth=0.7, color="#B5AA97")
    m.drawparallels([-25, -35, -45, -55], labels=[1, 0, 0, 0], fontsize=7,
                    color="#E0DACD", textcolor=MUTED, linewidth=0.5)
    m.drawmeridians([-70, -60], labels=[0, 0, 0, 1], fontsize=7,
                    color="#E0DACD", textcolor=MUTED, linewidth=0.5)
    ax.plot(lon, lat, marker="o", markersize=9, markerfacecolor=RED,
            markeredgecolor="white", markeredgewidth=1.8, zorder=6)
    ax.annotate("Necochea–Quequén", xy=(lon, lat), xytext=(lon + 5.2, lat + 3.4),
                fontsize=8.6, color=RED, fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=RED, linewidth=1.1), zorder=7)
    ax.text(-63.5, -34.2, "ARGENTINA", fontsize=8, color=MUTED, ha="center")
    ax.text(-56.5, -52.5, "Océano\nAtlántico", fontsize=7.6, color="#7E93AB",
            ha="center", linespacing=1.4)
    ax.set_title("a. Ubicación regional", fontsize=10.5, fontweight="bold",
                 color=INK, loc="left", pad=8)


def scene_panel(ax, tif, aoi, transects):
    from pyproj import Transformer
    with rasterio.open(tif) as r:
        rgb = np.dstack([stretch(r.read(i)) for i in (3, 2, 1)])   # B4,B3,B2 -> R,G,B
        left, bottom, right, top = r.bounds
        crs = r.crs
    ax.imshow(rgb, extent=[left, right, bottom, top], origin="upper",
              interpolation="bilinear", zorder=1)

    tf = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    poly = np.array(aoi["features"][0]["geometry"]["coordinates"][0])
    px, py = tf.transform(poly[:, 0], poly[:, 1])
    ax.plot(px, py, color="#FFD34D", linewidth=2.6, zorder=5)
    ax.text(np.mean(px), max(py) - 130, "área de interés (AOI)", ha="center",
            fontsize=8.8, color="#FFD34D", fontweight="bold", zorder=6,
            bbox=dict(boxstyle="round,pad=0.22", facecolor="#00000066", edgecolor="none"))

    seen = set()
    for f in transects["features"]:
        z = f["properties"].get("group")
        c = ZONE_COLOUR.get(z)
        if not c:
            continue
        xy = np.array(f["geometry"]["coordinates"])
        ax.plot(xy[:, 0], xy[:, 1], color=c, linewidth=1.6, alpha=0.95, zorder=4,
                label=ZONE_LABEL[z] if z not in seen else None)
        seen.add(z)

    ax.set_xlim(left, right); ax.set_ylim(bottom, top)
    ax.set_xlabel("este UTM 21S (m)", fontsize=8.6, color=MUTED)
    ax.set_ylabel("norte UTM 21S (m)", fontsize=8.6, color=MUTED)
    ax.tick_params(labelsize=7.4, colors=MUTED, length=0)
    ax.ticklabel_format(style="plain", useOffset=False)
    for s_ in ax.spines.values():
        s_.set_color("#D8D8D8")

    x0, y0 = left + 250, bottom + 190
    ax.plot([x0, x0 + 1000], [y0, y0], color="white", linewidth=5, solid_capstyle="butt", zorder=7)
    ax.plot([x0, x0 + 1000], [y0, y0], color=INK, linewidth=2.4, solid_capstyle="butt", zorder=8)
    ax.text(x0 + 500, y0 + 70, "1 km", ha="center", fontsize=8.2, color=INK,
            fontweight="bold", zorder=9,
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.8))
    ax.annotate("N", xy=(right - 220, top - 190), xytext=(right - 220, top - 620),
                ha="center", fontsize=11, fontweight="bold", color="white", zorder=9,
                arrowprops=dict(arrowstyle="-|>", color="white", linewidth=2.0))
    leg = ax.legend(loc="lower right", fontsize=7.8, frameon=True, framealpha=0.88,
                    facecolor="white", edgecolor="#D8D8D8")
    for t in leg.get_texts():
        t.set_color(INK)
    ax.set_title("b. Área de interés sobre imagen Sentinel-2", fontsize=10.5,
                 fontweight="bold", color=INK, loc="left", pad=8)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tif", required=True)
    ap.add_argument("--aoi", required=True)
    ap.add_argument("--transects", required=True)
    ap.add_argument("--date", default="")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    aoi = json.load(open(a.aoi))
    tr = json.load(open(a.transects))
    poly = np.array(aoi["features"][0]["geometry"]["coordinates"][0])

    fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.6),
                             gridspec_kw={"width_ratios": [0.72, 1.28]})
    locator(axes[0], poly[:, 0].mean(), poly[:, 1].mean())
    scene_panel(axes[1], a.tif, aoi, tr)
    fig.text(0.005, 0.005,
             f"Panel a: situación del área de estudio sobre la costa atlántica bonaerense. Panel b: composición en color verdadero (bandas roja, verde y azul) de una escena Sentinel-2 "
             f"del {a.date}, con el polígono del área de interés y las transectas de medición agrupadas por zona respecto de las escolleras del puerto de Quequén.",
             fontsize=8.3, color=MUTED, ha="left", va="bottom", linespacing=1.6)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=220, bbox_inches="tight", facecolor="white")
    print("saved", a.out)


if __name__ == "__main__":
    main()
