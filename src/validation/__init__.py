"""Validation module — compares our EPR rates to bibliographic references.

Pipeline:
  1. Extract mean EPR per group   — from calculate_changes() output
  2. Load bibliographic reference — reference.load_reference()
  3. Compare rates                — compare.compare_to_reference()
  4. Generate Markdown report     — report.generate_report()
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from src.config import PipelineConfig
from src.validation.compare import compare_to_reference
from src.validation.reference import load_reference
from src.validation.report import generate_report

log = logging.getLogger(__name__)

__all__ = ["validate"]


def _mean_epr_by_group(metrics_df: pd.DataFrame) -> dict[str, float]:
    """Returns mean EPR per group, excluding NaN transects."""
    if "EPR" not in metrics_df.columns:
        return {}
    return (
        metrics_df.dropna(subset=["EPR"])
        .groupby("group")["EPR"]
        .mean()
        .to_dict()
    )


def validate(
    metrics_df: pd.DataFrame,
    cfg: PipelineConfig,
    output_dir: Path | None = None,
) -> list[dict]:
    """Validates our EPR rates against all bibliographic references in the config.

    Args:
        metrics_df:  Output of calculate_changes() — must contain 'group' and
                     'EPR' columns.
        cfg:         Pipeline configuration (reads validation section).
        output_dir:  If given, writes validation.md here.

    Returns:
        List of comparison result dicts (one per reference source).
        Each dict contains: source, zones, RMSE, mean_distance, zone_diffs,
        our_rates, ref_rates.
    """
    val_cfg    = cfg.validation
    sources    = val_cfg.get("bibliographic_references", [])
    our_rates  = _mean_epr_by_group(metrics_df)

    if not our_rates:
        log.warning("No EPR values found in metrics_df — validation skipped.")
        return []

    results = []
    for source in sources:
        try:
            ref_rates = load_reference(source)
            result    = compare_to_reference(our_rates, ref_rates)
            result["source"] = source
            results.append(result)
            log.info(
                "%s — RMSE=%.2f m/yr  mean_dist=%.2f m/yr",
                source, result["RMSE"], result["mean_distance"],
            )
        except ValueError as exc:
            # Two distinct cases handled with different log levels:
            #   - Reference exists but no zone overlap (e.g. cliff reference on
            #     sand AOI): expected, INFO level.
            #   - Unknown reference key: configuration mismatch, WARNING level.
            level = log.info if "No common zones" in str(exc) else log.warning
            level("Skipping reference '%s': %s", source, exc)

    if results and output_dir is not None:
        generate_report(results, Path(output_dir) / "validation.md")

    return results
