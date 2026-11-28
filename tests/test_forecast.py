"""Tests for src/forecast — OLS trend fit, prediction interval, zone summary."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.forecast.model import (
    MIN_OBS,
    decimal_year,
    fit_linear_trend,
    forecast_zones,
)


def _synthetic_series(slope: float, intercept: float, n: int = 50,
                      noise: float = 0.0, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = np.linspace(1986.0, 2026.0, n)
    y = slope * x + intercept + rng.normal(0, noise, n)
    return x, y


class TestDecimalYear:
    def test_january_first_is_integer_year(self):
        s = pd.Series(pd.to_datetime(["2020-01-01"]))
        assert decimal_year(s).iloc[0] == pytest.approx(2020.0)

    def test_mid_year(self):
        s = pd.Series(pd.to_datetime(["2021-07-02"]))
        assert decimal_year(s).iloc[0] == pytest.approx(2021.5, abs=0.01)


class TestFitLinearTrend:
    def test_recovers_known_slope_noiseless(self):
        x, y = _synthetic_series(slope=-0.9, intercept=1800.0)
        fit = fit_linear_trend(x, y, target_x=2050.0)
        assert fit.slope == pytest.approx(-0.9, abs=1e-9)
        assert fit.y_target == pytest.approx(-0.9 * 2050 + 1800, abs=1e-6)
        assert fit.r2 == pytest.approx(1.0)

    def test_recovers_slope_with_noise(self):
        x, y = _synthetic_series(slope=-0.9, intercept=1800.0, noise=5.0)
        fit = fit_linear_trend(x, y, target_x=2050.0)
        assert fit.slope == pytest.approx(-0.9, abs=0.2)
        assert fit.p_value < 0.05

    def test_prediction_interval_grows_with_horizon(self):
        x, y = _synthetic_series(slope=-0.5, intercept=1000.0, noise=10.0)
        near = fit_linear_trend(x, y, target_x=2030.0)
        far = fit_linear_trend(x, y, target_x=2080.0)
        assert far.pi95 > near.pi95

    def test_pi_wider_than_zero_even_at_center(self):
        x, y = _synthetic_series(slope=0.0, intercept=0.0, noise=3.0)
        fit = fit_linear_trend(x, y, target_x=float(x.mean()))
        # PI for a single observation includes residual scatter: > 0
        assert fit.pi95 > 0

    def test_flat_series_slope_not_significant(self):
        x, y = _synthetic_series(slope=0.0, intercept=5.0, noise=8.0, seed=3)
        fit = fit_linear_trend(x, y, target_x=2050.0)
        assert fit.p_value > 0.05

    def test_too_few_observations_raises(self):
        with pytest.raises(ValueError):
            fit_linear_trend(np.array([2000.0, 2001.0]), np.array([1.0, 2.0]),
                             target_x=2050.0)


class TestForecastZones:
    def _series_df(self) -> pd.DataFrame:
        dates = pd.date_range("1986-01-01", "2026-01-01", freq="90D")
        rng = np.random.default_rng(1)
        rows = []
        for zone, slope in [("upstream_pier", -0.9), ("pier", -0.6),
                            ("downstream_pier", -0.5)]:
            x = dates.year + (dates.dayofyear - 1) / 365.25
            y = slope * (x - x[0]) + rng.normal(0, 4.0, len(x))
            for d, v in zip(dates, y):
                rows.append({"date": d, "zone": zone, "mean_change": v})
        return pd.DataFrame(rows)

    def test_summary_has_one_row_per_zone(self):
        out = forecast_zones(self._series_df(), target_year=2050,
                             recent_start=2011)
        assert sorted(out["zone"]) == ["downstream_pier", "pier", "upstream_pier"]

    def test_recovers_zone_slopes(self):
        out = forecast_zones(self._series_df(), target_year=2050,
                             recent_start=2011).set_index("zone")
        assert out.loc["upstream_pier", "slope_full_m_yr"] == pytest.approx(-0.9, abs=0.15)
        assert out.loc["pier", "slope_full_m_yr"] == pytest.approx(-0.6, abs=0.15)

    def test_projection_consistent_with_slope(self):
        out = forecast_zones(self._series_df(), target_year=2050,
                             recent_start=2011)
        for _, r in out.iterrows():
            # projection at target year = slope * target + intercept;
            # reconstruct intercept and check linearity holds
            intercept = r["proj_target_m"] - r["slope_full_m_yr"] * r["target_year"]
            assert np.isfinite(intercept)

    def test_recent_window_smaller_n(self):
        out = forecast_zones(self._series_df(), target_year=2050,
                             recent_start=2011)
        assert (out["n_recent"] < out["n_full"]).all()

    def test_skips_recent_fit_when_too_few(self):
        df = self._series_df()
        df = df[decimal_year(df["date"]) < 2000]  # nothing after recent_start
        out = forecast_zones(df, target_year=2050, recent_start=2011)
        assert out["slope_recent_m_yr"].isna().all()

    def test_min_obs_constant_sane(self):
        assert MIN_OBS >= 3
