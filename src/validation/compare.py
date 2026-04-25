"""Comparison metrics between our EPR rates and bibliographic references."""
from __future__ import annotations

import numpy as np


def rmse(observed: np.ndarray, predicted: np.ndarray) -> float:
    """Root Mean Square Error between observed and predicted values."""
    return float(np.sqrt(np.mean((observed - predicted) ** 2)))


def mean_distance(observed: np.ndarray, predicted: np.ndarray) -> float:
    """Mean absolute difference between observed and predicted values."""
    return float(np.mean(np.abs(observed - predicted)))


def compare_to_reference(
    our_rates: dict[str, float],
    ref_rates: dict[str, float],
) -> dict:
    """Compares our zone-level EPR rates to a bibliographic reference.

    Only zones present in both dicts are compared.

    Args:
        our_rates: {zone_name: our_epr_m_yr} — from calculate_changes output.
        ref_rates: {zone_name: reported_rate_m_yr} — from load_reference().

    Returns:
        Dict with keys:
          zones         — list of matched zone names
          RMSE          — float
          mean_distance — float
          zone_diffs    — {zone: our_rate − ref_rate}
          our_rates     — subset of our_rates for matched zones
          ref_rates     — subset of ref_rates for matched zones

    Raises:
        ValueError: If there are no zones in common.
    """
    common = sorted(set(our_rates) & set(ref_rates))
    if not common:
        raise ValueError(
            f"No common zones between our rates {list(our_rates)} "
            f"and reference {list(ref_rates)}."
        )

    obs  = np.array([our_rates[z] for z in common], dtype=float)
    pred = np.array([ref_rates[z] for z in common], dtype=float)

    return {
        "zones":         common,
        "RMSE":          rmse(obs, pred),
        "mean_distance": mean_distance(obs, pred),
        "zone_diffs":    {z: float(our_rates[z] - ref_rates[z]) for z in common},
        "our_rates":     {z: our_rates[z] for z in common},
        "ref_rates":     {z: ref_rates[z] for z in common},
    }
