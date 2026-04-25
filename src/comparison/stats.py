"""Pairwise statistics between shorelines extracted with different spectral indices."""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd


def pairwise_rmse(positions_df: pd.DataFrame) -> pd.DataFrame:
    """Computes RMSE and mean absolute distance between every index pair.

    Args:
        positions_df: Long-format DataFrame with columns:
                      date, transect_id, index_name, position_m.
                      NaN position_m rows are excluded.

    Returns:
        DataFrame with columns: index_a, index_b, RMSE, mean_dist, n_obs.
    """
    valid  = positions_df.dropna(subset=["position_m"])
    pivot  = valid.pivot_table(
        index=["date", "transect_id"],
        columns="index_name",
        values="position_m",
    )
    indices = list(pivot.columns)
    rows = []
    for a, b in combinations(indices, 2):
        sub  = pivot[[a, b]].dropna()
        diff = sub[a] - sub[b]
        if len(diff) == 0:
            continue
        rows.append({
            "index_a":   a,
            "index_b":   b,
            "RMSE":      float(np.sqrt((diff ** 2).mean())),
            "mean_dist": float(diff.abs().mean()),
            "n_obs":     len(diff),
        })
    return pd.DataFrame(rows)


def position_differences(positions_df: pd.DataFrame) -> pd.DataFrame:
    """Per-transect mean difference between every index pair.

    Returns:
        DataFrame with columns: transect_id, index_a, index_b,
        mean_diff_m, std_diff_m, n_obs.
    """
    valid = positions_df.dropna(subset=["position_m"])
    pivot = valid.pivot_table(
        index=["date", "transect_id"],
        columns="index_name",
        values="position_m",
    )
    indices = list(pivot.columns)
    rows = []
    for a, b in combinations(indices, 2):
        sub  = pivot[[a, b]].dropna().reset_index()
        diff = sub[a] - sub[b]
        sub["diff"] = diff
        for tid, grp in sub.groupby("transect_id"):
            rows.append({
                "transect_id": tid,
                "index_a":     a,
                "index_b":     b,
                "mean_diff_m": float(grp["diff"].mean()),
                "std_diff_m":  float(grp["diff"].std()),
                "n_obs":       len(grp),
            })
    return pd.DataFrame(rows)
