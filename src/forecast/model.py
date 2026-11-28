"""OLS linear-trend fit and extrapolation with prediction intervals.

Deliberately a simple, transparent regression model (thesis §6.10 / §9.7):
the short, irregularly sampled, multi-sensor series does not support more
complex time-series or ML models without over-fitting. See Fenster et al.
(1993) and Genz et al. (2007) for the underlying methodology discussion.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

__all__ = ["TrendFit", "fit_linear_trend", "forecast_zones", "decimal_year"]

MIN_OBS = 4  # minimum observations for a meaningful OLS fit


@dataclass
class TrendFit:
    """Result of an OLS linear-trend fit with a projection to target_x."""
    n: int
    slope: float           # m/yr
    slope_ci95: float      # half-width of the 95% CI on the slope
    intercept: float
    r2: float
    p_value: float
    y_target: float        # projected position at target_x (m)
    pi95: float            # half-width of the 95% prediction interval at target_x
    s_resid: float         # residual standard deviation


def decimal_year(dates: pd.Series) -> pd.Series:
    """Converts a datetime series to decimal years (e.g. 2020-07-01 → 2020.5)."""
    dates = pd.to_datetime(dates)
    return dates.dt.year + (dates.dt.dayofyear - 1) / 365.25


def fit_linear_trend(x: np.ndarray, y: np.ndarray, target_x: float) -> TrendFit:
    """Fits y = a + b·x by OLS and projects to target_x.

    The 95% prediction interval accounts for both the uncertainty of the
    fitted line and the residual scatter of individual observations —
    i.e. it is the interval for a single future observation, not for the
    mean trend.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(x)
    if n < MIN_OBS:
        raise ValueError(f"Need at least {MIN_OBS} observations, got {n}")

    res = stats.linregress(x, y)
    tval = stats.t.ppf(0.975, n - 2)

    x_mean = x.mean()
    sxx = float(np.sum((x - x_mean) ** 2))
    resid = y - (res.slope * x + res.intercept)
    s_resid = float(np.sqrt(np.sum(resid ** 2) / (n - 2)))
    se_pred = s_resid * np.sqrt(1 + 1 / n + (target_x - x_mean) ** 2 / sxx)

    return TrendFit(
        n=n,
        slope=float(res.slope),
        slope_ci95=float(tval * res.stderr),
        intercept=float(res.intercept),
        r2=float(res.rvalue ** 2),
        p_value=float(res.pvalue),
        y_target=float(res.slope * target_x + res.intercept),
        pi95=float(tval * se_pred),
        s_resid=s_resid,
    )


def forecast_zones(series: pd.DataFrame, *, target_year: float,
                   recent_start: float) -> pd.DataFrame:
    """Per-zone forecast summary from the erosion time-series table.

    Expects columns: date, zone, mean_change (cumulative offset in metres
    relative to the first observed date of each zone).
    """
    df = series.copy()
    df["year_dec"] = decimal_year(df["date"])

    rows = []
    for zone, g in df.groupby("zone"):
        g = g.sort_values("year_dec")
        full = fit_linear_trend(g["year_dec"].values, g["mean_change"].values,
                                target_year)

        gr = g[g["year_dec"] >= recent_start]
        recent = None
        if len(gr) >= MIN_OBS:
            recent = fit_linear_trend(gr["year_dec"].values,
                                      gr["mean_change"].values, target_year)

        rows.append({
            "zone": zone,
            "n_full": full.n,
            "slope_full_m_yr": full.slope,
            "slope_full_ci95": full.slope_ci95,
            "r2_full": full.r2,
            "p_full": full.p_value,
            "proj_target_m": full.y_target,
            "pi95_target_m": full.pi95,
            "target_year": target_year,
            "n_recent": recent.n if recent else np.nan,
            "slope_recent_m_yr": recent.slope if recent else np.nan,
            "r2_recent": recent.r2 if recent else np.nan,
            "p_recent": recent.p_value if recent else np.nan,
            "recent_window_start": recent_start,
        })
    return pd.DataFrame(rows)
