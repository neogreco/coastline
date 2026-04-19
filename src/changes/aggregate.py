"""Aggregate shoreline change metrics per transect and per group."""
from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from src.changes.metrics import epr, lrr, nsm, sce

log = logging.getLogger(__name__)

_METRIC_FUNCS = {
    "NSM": lambda pos, dates: nsm(pos),
    "EPR": epr,
    "LRR": lrr,
    "SCE": lambda pos, dates: sce(pos),
}


def compute_transect_metrics(
    positions_df: pd.DataFrame,
    requested_metrics: list[str],
) -> pd.DataFrame:
    """Computes change metrics for each transect.

    Args:
        positions_df:       DataFrame with columns: transect_id, group, date,
                            position_m. Rows with NaN position_m are excluded.
        requested_metrics:  Subset of ["NSM", "EPR", "LRR", "SCE"].

    Returns:
        DataFrame with columns: transect_id, group, n_obs, <metric_cols...>.
    """
    rows = []
    for (tid, group), sub in positions_df.groupby(["transect_id", "group"]):
        valid = sub.dropna(subset=["position_m"]).sort_values("date")
        n   = len(valid)
        row = {"transect_id": tid, "group": group, "n_obs": n}

        if n >= 2:
            pos   = valid["position_m"].to_numpy(dtype=float)
            dates = pd.DatetimeIndex(valid["date"])
            for m in requested_metrics:
                fn = _METRIC_FUNCS.get(m)
                row[m] = fn(pos, dates) if fn else float("nan")
        else:
            for m in requested_metrics:
                row[m] = float("nan")

        rows.append(row)

    return pd.DataFrame(rows)


def aggregate_by_group(metrics_df: pd.DataFrame, metrics: list[str]) -> pd.DataFrame:
    """Mean ± std of each metric aggregated by group."""
    agg_dict = {}
    for m in metrics:
        if m in metrics_df.columns:
            agg_dict[f"{m}_mean"] = (m, "mean")
            agg_dict[f"{m}_std"]  = (m, "std")
    if not agg_dict:
        return pd.DataFrame()
    return metrics_df.groupby("group").agg(**agg_dict).reset_index()


def export_csv(df: pd.DataFrame, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    log.info("Saved %s (%d rows)", path, len(df))


def export_geojson(
    metrics_df: pd.DataFrame,
    transects_gdf: gpd.GeoDataFrame,
    path: Path,
) -> None:
    """Joins metrics onto transect geometries and saves as GeoJSON."""
    path = Path(path)
    joined = transects_gdf.merge(
        metrics_df.drop(columns=["group"], errors="ignore"),
        on="transect_id", how="left",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    joined.to_file(path, driver="GeoJSON")
    log.info("Saved %s (%d features)", path, len(joined))
