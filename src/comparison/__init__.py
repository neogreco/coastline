"""Multi-index shoreline comparison module.

Pipeline:
  1. Load shorelines per (date, index) from GeoJSON files.
  2. Intersect with transects → position_m per (date, transect_id, index).
  3. Compute pairwise RMSE / mean_dist between indices.
  4. Compute per-transect mean difference.
"""
from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.ops import unary_union

from src.changes.metrics import shoreline_position
from src.comparison.stats import pairwise_rmse, position_differences

log = logging.getLogger(__name__)

__all__ = ["compare_indices"]


def _load_dated_index(
    shorelines_dir: Path,
    index: str,
) -> dict[str, gpd.GeoDataFrame]:
    """Returns {date_str: GeoDataFrame} for a given index."""
    result = {}
    for path in sorted(shorelines_dir.glob(f"*_{index}.geojson")):
        date = path.stem[:10]
        gdf  = gpd.read_file(path)
        if not gdf.empty:
            result[date] = gdf
    return result


def compare_indices(
    shorelines_dir: Path,
    transects_gdf: gpd.GeoDataFrame,
    indices: list[str],
    crs: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compares shoreline positions across spectral indices using transect intersections.

    Args:
        shorelines_dir: Directory containing {date}_{index}.geojson files.
        transects_gdf:  GeoDataFrame with transect geometries (from calculate_changes).
        indices:        List of index names to compare (e.g. ["ndwi", "mndwi", "aweinsh"]).
        crs:            CRS string of transects_gdf.

    Returns:
        Tuple (positions_df, summary_df, per_transect_df):
          positions_df   — date, transect_id, group, index_name, position_m
          summary_df     — index_a, index_b, RMSE, mean_dist, n_obs
          per_transect_df — transect_id, index_a, index_b, mean_diff_m, std_diff_m, n_obs
    """
    shorelines_dir = Path(shorelines_dir)

    # Load all shorelines per index
    by_index: dict[str, dict[str, gpd.GeoDataFrame]] = {
        idx: _load_dated_index(shorelines_dir, idx) for idx in indices
    }

    available_counts = {idx: len(v) for idx, v in by_index.items()}
    log.info("Shorelines loaded: %s", available_counts)

    # Find dates present in at least two indices
    all_dates = sorted(set().union(*[set(v) for v in by_index.values()]))
    log.info("Total unique dates: %d", len(all_dates))

    # group column may be 'group' or 'group_x' depending on GeoJSON version
    group_col = "group" if "group" in transects_gdf.columns else "group_x"

    # Intersect each (date, index) shoreline with every transect
    records = []
    for date in all_dates:
        for idx in indices:
            gdf = by_index[idx].get(date)
            if gdf is None:
                continue
            sl_geom = gdf.geometry if str(gdf.crs) == crs else gdf.to_crs(crs).geometry
            sl_union = unary_union(sl_geom)

            for _, row in transects_gdf.iterrows():
                pos = shoreline_position(row.geometry, sl_union)
                records.append({
                    "date":        date,
                    "transect_id": row["transect_id"],
                    "group":       row[group_col],
                    "index_name":  idx,
                    "position_m":  pos,
                })

    positions_df = pd.DataFrame(records)
    log.info("Positions computed: %d rows", len(positions_df))

    summary_df      = pairwise_rmse(positions_df)
    per_transect_df = position_differences(positions_df)

    for _, r in summary_df.iterrows():
        log.info(
            "%s vs %s — RMSE=%.2f m  mean_dist=%.2f m  n=%d",
            r["index_a"], r["index_b"], r["RMSE"], r["mean_dist"], r["n_obs"],
        )

    return positions_df, summary_df, per_transect_df
