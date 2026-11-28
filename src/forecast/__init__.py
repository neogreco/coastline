"""Forecast module — linear shoreline-position forecast with uncertainty.

Implements the §9.7 analysis: per-zone OLS regression of cumulative mean
shoreline position vs. decimal year, extrapolated to a target year with a
95% prediction interval, plus a recent-window sensitivity refit.

Pipeline:
  1. Load per-date × zone series — {output_dir}/qa/erosion_timeseries.csv
     (produced by scripts/erosion_timeseries.py after the changes stage)
  2. Fit OLS trend per zone     — model.fit_linear_trend()
  3. Project to target year     — model.forecast_zones()
  4. Plot trend + PI band       — plot.plot_forecast()

Outputs (under {output_dir}/qa/):
  forecast_shoreline.csv
  figuras/fig9_7_forecast.png
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from src.config import PipelineConfig
from src.forecast.model import forecast_zones
from src.forecast.plot import plot_forecast

log = logging.getLogger(__name__)

__all__ = ["run_forecast"]

DEFAULT_TARGET_YEAR = 2050
DEFAULT_RECENT_START = 2011.0


def run_forecast(cfg: PipelineConfig, data_dir: Path) -> pd.DataFrame | None:
    """Runs the forecast stage. Returns the per-zone summary DataFrame,
    or None when the input series is missing."""
    fc_cfg = cfg.forecast or {}
    target_year = float(fc_cfg.get("target_year", DEFAULT_TARGET_YEAR))
    recent_start = float(fc_cfg.get("recent_window_start", DEFAULT_RECENT_START))

    in_csv = data_dir / "qa" / "erosion_timeseries.csv"
    if not in_csv.exists():
        log.warning(
            "forecast: %s not found — run scripts/erosion_timeseries.py "
            "(after the changes stage) to build the per-zone series first.",
            in_csv,
        )
        return None

    series = pd.read_csv(in_csv, parse_dates=["date"])
    summary = forecast_zones(series, target_year=target_year,
                             recent_start=recent_start)

    out_csv = data_dir / "qa" / "forecast_shoreline.csv"
    summary.to_csv(out_csv, index=False)
    log.info("forecast: wrote %s", out_csv)

    out_fig = data_dir / "qa" / "figuras" / "fig9_7_forecast.png"
    out_fig.parent.mkdir(parents=True, exist_ok=True)
    plot_forecast(series, summary, target_year=target_year, out_path=out_fig)
    log.info("forecast: wrote %s", out_fig)

    for _, row in summary.iterrows():
        log.info(
            "forecast: %-16s slope=%+.2f m/yr (95%%CI ±%.2f, R²=%.2f, p=%.3g) "
            "→ %d: %+.0f m (PI95 ±%.0f)",
            row["zone"], row["slope_full_m_yr"], row["slope_full_ci95"],
            row["r2_full"], row["p_full"], int(target_year),
            row["proj_target_m"], row["pi95_target_m"],
        )
    return summary
