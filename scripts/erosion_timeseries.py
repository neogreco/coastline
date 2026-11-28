"""Erosion time series — shoreline position by zone over time.

Reads:
  data/processed/shorelines/*.geojson   (extracted shorelines per date × index)
  data/results/transects.geojson        (transect grid with group + EPR)
  data/aoi/baseline.geojson             (manual reference baseline)

Writes:
  data/qa/figuras/erosion_timeseries_by_zone.png
  data/qa/figuras/erosion_cumulative_by_zone.png
  data/qa/erosion_timeseries.csv        (per-date × zone signed mean position)

Methodology: for every date with a valid shoreline, project each shoreline
intersection onto each transect, average per zone (upstream / pier /
downstream), and report the signed offset relative to the position at the
earliest available date (= cumulative shoreline change in metres).

Auto-detects sensors present in filenames (S2, L5, L7, L8, L9) and reports
counts per sensor in the figure caption. Works with any subset.
"""
from __future__ import annotations
import os
import re
from pathlib import Path
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from shapely.geometry import LineString
from shapely.ops import nearest_points

ROOT = Path(__file__).resolve().parent.parent
# THESIS_DATA_ROOT lets you point at an alternate results tree (e.g.
# "data/full" for the final multi-sensor 1986-2026 run) without touching
# the pilot run under "data".
DATA_ROOT = ROOT / os.environ.get("THESIS_DATA_ROOT", "data")
SL_DIR  = (DATA_ROOT / "processed" / "shorelines_corrected"
           if (DATA_ROOT / "processed" / "shorelines_corrected").exists()
           else DATA_ROOT / "processed" / "shorelines")
RES_DIR = DATA_ROOT / "results"
OUT_FIG = DATA_ROOT / "qa" / "figuras"
OUT_CSV = DATA_ROOT / "qa" / "erosion_timeseries.csv"
OUT_FIG.mkdir(parents=True, exist_ok=True)

INDEX_PRIMARY = os.environ.get("THESIS_INDEX_PRIMARY", "ndwi")  # canonical index for position
ZONE_COLORS = {
    "upstream_pier":   "#2a5d8a",
    "pier":            "#d96b3e",
    "downstream_pier": "#3a7a4a",
}
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
SENSOR_RE = re.compile(r"_(S2|L5|L7|L8|L9)_")


def parse_filename(p: Path) -> tuple[str, str, str] | None:
    m_date = DATE_RE.match(p.name)
    m_sens = SENSOR_RE.search(p.name)
    if not m_date or not m_sens:
        return None
    parts = p.stem.rsplit("_", 1)
    if len(parts) != 2:
        return None
    return m_date.group(1), m_sens.group(1), parts[1]


def signed_distance(pt, line: LineString) -> float:
    """Return |distance| from pt to line; sign by relative position to baseline midpoint."""
    return float(pt.distance(line))


def project_shoreline_on_transects(sl: gpd.GeoDataFrame,
                                    transects: gpd.GeoDataFrame) -> pd.Series:
    """For each transect, return the signed offset of the shoreline intersection
    relative to the transect midpoint. Negative = landward; positive = seaward."""
    out = {}
    for _, t in transects.iterrows():
        tid = t["transect_id"]
        tline = t.geometry
        mid = tline.interpolate(tline.length / 2)
        # Find any shoreline geometry that crosses this transect
        hits = sl[sl.intersects(tline)]
        if hits.empty:
            out[tid] = np.nan
            continue
        # Take first intersection point
        inter = hits.geometry.iloc[0].intersection(tline)
        if inter.is_empty:
            out[tid] = np.nan
            continue
        # If MultiPoint, take the one closest to midpoint
        pt = inter.centroid if hasattr(inter, "centroid") else inter
        signed = mid.distance(pt)
        # Sign: positive if pt is on seaward half (use distance from line start as proxy)
        proj_pt  = tline.project(pt)
        proj_mid = tline.project(mid)
        if proj_pt < proj_mid:
            signed = -signed
        out[tid] = float(signed)
    return pd.Series(out)


def main() -> None:
    transects = gpd.read_file(RES_DIR / "transects.geojson")
    transects = transects[transects["group"].isin(ZONE_COLORS.keys())]

    # Index files
    files_idx = []
    for p in SL_DIR.glob(f"*_{INDEX_PRIMARY}.geojson"):
        meta = parse_filename(p)
        if meta is None:
            continue
        date_s, sensor, idx = meta
        if idx != INDEX_PRIMARY:
            continue
        files_idx.append((date_s, sensor, p))
    files_idx.sort()
    print(f"Found {len(files_idx)} shoreline files (index={INDEX_PRIMARY})")
    if not files_idx:
        raise SystemExit("No shoreline files; run pipeline first.")

    # Per-date × zone mean position
    rows = []
    for date_s, sensor, p in files_idx:
        try:
            sl = gpd.read_file(p).to_crs(transects.crs)
        except Exception as e:
            print(f"  skipping {p.name}: {e}")
            continue
        offsets = project_shoreline_on_transects(sl, transects)
        merged = transects.assign(offset=offsets.values).dropna(subset=["offset"])
        if merged.empty:
            continue
        for grp, sub in merged.groupby("group"):
            rows.append({
                "date":   date_s,
                "sensor": sensor,
                "zone":   grp,
                "n":      len(sub),
                "mean":   float(sub["offset"].mean()),
                "median": float(sub["offset"].median()),
                "std":    float(sub["offset"].std()),
            })

    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["zone", "date"])

    # Re-baseline each zone to its earliest mean (so y-axis = cumulative change)
    df["mean_change"] = df.groupby("zone")["mean"].transform(lambda s: s - s.iloc[0])

    df.to_csv(OUT_CSV, index=False)
    print(f"Wrote {OUT_CSV} ({len(df)} rows)")

    # ── Figure 1: per-date scatter + rolling median per zone
    fig, ax = plt.subplots(figsize=(13, 6), dpi=180)
    for zone, color in ZONE_COLORS.items():
        sub = df[df["zone"] == zone].sort_values("date")
        if sub.empty:
            continue
        ax.scatter(sub["date"], sub["mean_change"],
                   s=8, alpha=0.4, color=color)
        # 6-month rolling median to denoise
        sub_r = sub.set_index("date").rolling("180D", min_periods=3)["mean_change"].median()
        ax.plot(sub_r.index, sub_r.values, color=color, linewidth=2.0,
                label=f"{zone} (n={len(sub)})")
    ax.axhline(0, color="grey", linewidth=0.8, linestyle="--")
    ax.set_xlabel("Fecha")
    ax.set_ylabel("Cambio acumulado de la línea de costa (m)\n[− = retroceso, + = avance]")
    sensors_seen = sorted(df["sensor"].unique())
    span = f"{df['date'].min().year}–{df['date'].max().year}"
    ax.set_title(f"Evolución de la línea de costa por zona — Necochea\n"
                 f"Período {span} · sensores: {', '.join(sensors_seen)}")
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(loc="best", fontsize=9)
    ax.grid(True, linewidth=0.3, alpha=0.5)
    fig.tight_layout()
    out1 = OUT_FIG / "erosion_timeseries_by_zone.png"
    fig.savefig(out1)
    plt.close(fig)
    print(f"Wrote {out1.relative_to(ROOT)}")

    # ── Figure 2: cumulative annual mean (less noisy summary)
    df["year"] = df["date"].dt.year
    yearly = (df.groupby(["zone", "year"])["mean_change"]
                .mean().reset_index())
    fig, ax = plt.subplots(figsize=(11, 5.5), dpi=180)
    for zone, color in ZONE_COLORS.items():
        sub = yearly[yearly["zone"] == zone]
        if sub.empty:
            continue
        ax.plot(sub["year"], sub["mean_change"],
                marker="o", color=color, linewidth=1.8, label=zone)
    ax.axhline(0, color="grey", linewidth=0.8, linestyle="--")
    ax.set_xlabel("Año")
    ax.set_ylabel("Cambio acumulado anual medio (m)")
    ax.set_title(f"Tendencia interanual por zona — {span}")
    ax.legend(loc="best", fontsize=9)
    ax.grid(True, linewidth=0.3, alpha=0.5)
    fig.tight_layout()
    out2 = OUT_FIG / "erosion_cumulative_by_zone.png"
    fig.savefig(out2)
    plt.close(fig)
    print(f"Wrote {out2.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
