"""Shoreline change analysis module.

Pipeline:
  1. Generate transects     — transects.generate_transects()
  2. Intersect shorelines   — metrics.shoreline_position()
  3. Compute per-transect   — aggregate.compute_transect_metrics()
  4. Aggregate by group     — aggregate.aggregate_by_group()
"""
from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.ops import linemerge, unary_union

from src.changes.aggregate import (
    aggregate_by_group,
    compute_transect_metrics,
    export_csv,
    export_geojson,
)
from src.changes.metrics import shoreline_position
from src.changes.transects import generate_transects
from src.config import PipelineConfig

log = logging.getLogger(__name__)

__all__ = ["calculate_changes", "generate_transects"]


def calculate_changes(
    dated_shorelines: list[tuple[str, gpd.GeoDataFrame]],
    cfg: PipelineConfig,
    baseline: gpd.GeoDataFrame | None = None,
    output_dir: Path | None = None,
) -> tuple[pd.DataFrame, gpd.GeoDataFrame]:
    """Computes DSAS-like shoreline change metrics over a time series.

    Args:
        dated_shorelines: List of (date_str, GeoDataFrame) sorted by date.
                          Each GDF is the output of extract_shoreline().
        cfg:              Pipeline configuration.
        baseline:         Reference GeoDataFrame for transect origin.
                          Defaults to the first shoreline in the series.
        output_dir:       If given, writes changes.csv and transects.geojson.

    Returns:
        (metrics_df, transects_gdf):
          metrics_df    — transect_id, group, n_obs, NSM, EPR, … per transect.
          transects_gdf — GeoDataFrame with transect geometries.
    """
    if not dated_shorelines:
        raise ValueError("dated_shorelines is empty")

    # ── 0. Period filter ──────────────────────────────────────────────────────
    # Excludes any shoreline dated outside cfg.period (e.g. the 1989 L5 test
    # scene when the declared series window is 2007-2026 — see
    # docs/plan_code_review_fixes.md P1-6). ISO date strings ("YYYY-MM-DD")
    # sort/compare lexicographically the same as chronologically.
    period_start = getattr(cfg.period, "start", None)
    period_end   = getattr(cfg.period, "end", None)
    if period_start or period_end:
        before = len(dated_shorelines)
        dated_shorelines = [
            (date_str, gdf) for date_str, gdf in dated_shorelines
            if (not period_start or date_str >= period_start)
            and (not period_end or date_str <= period_end)
        ]
        n_dropped = before - len(dated_shorelines)
        if n_dropped:
            log.warning(
                "Period filter [%s, %s]: dropped %d/%d dated shorelines outside range",
                period_start, period_end, n_dropped, before,
            )
        if not dated_shorelines:
            raise ValueError(
                f"All dated_shorelines fall outside cfg.period [{period_start}, {period_end}]"
            )

    # ── 1. Baseline geometry ──────────────────────────────────────────────────
    if baseline is not None:
        crs = str(baseline.crs) if baseline.crs else cfg.aoi.working_crs
        raw_geom = unary_union(baseline.geometry)
    else:
        first_nonempty = next((gdf for _, gdf in dated_shorelines if not gdf.empty), None)
        if first_nonempty is None:
            raise ValueError("All shorelines are empty — cannot generate transects.")
        crs = str(first_nonempty.crs) if first_nonempty.crs else cfg.aoi.working_crs
        # Union all observed shorelines so the baseline spans the full coastal extent,
        # not just the (potentially fragmentary) first date.
        all_geoms = [g for _, gdf in dated_shorelines if not gdf.empty for g in gdf.geometry]
        raw_geom = linemerge(unary_union(all_geoms))

    if raw_geom.geom_type != "LineString" and hasattr(raw_geom, "geoms"):
        baseline_geom = max(raw_geom.geoms, key=lambda g: g.length)
    else:
        baseline_geom = raw_geom

    log.info("Baseline length for transects: %.0f m", baseline_geom.length)

    # ── 2. Generate transects ─────────────────────────────────────────────────
    transects_gdf = generate_transects(baseline_geom, cfg, crs=crs)
    log.info("Transects: %d", len(transects_gdf))

    # ── 3. Intersect each dated shoreline with every transect ─────────────────
    requested_metrics = cfg.changes.get("metrics", ["NSM", "EPR"])

    records = []
    for date_str, sl_gdf in dated_shorelines:
        if sl_gdf.empty:
            continue
        sl_geom = sl_gdf.geometry if str(sl_gdf.crs) == crs else sl_gdf.geometry.to_crs(crs)
        sl_union = unary_union(sl_geom)

        for _, row in transects_gdf.iterrows():
            pos = shoreline_position(row.geometry, sl_union)
            records.append({
                "transect_id": row["transect_id"],
                "group":       row["group"],
                "date":        date_str,
                "position_m":  pos,
            })

    positions_df = pd.DataFrame(records)

    # ── 4. Metrics ────────────────────────────────────────────────────────────
    metrics_df = compute_transect_metrics(positions_df, requested_metrics)

    # ── 5. Optional export ────────────────────────────────────────────────────
    if output_dir is not None:
        output_dir = Path(output_dir)
        export_csv(metrics_df, output_dir / "changes.csv")
        export_geojson(metrics_df, transects_gdf, output_dir / "transects.geojson")

    return metrics_df, transects_gdf
