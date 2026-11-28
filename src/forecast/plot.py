"""Forecast figure — observed series, OLS trend, PI band, target-year projection."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from scipy import stats  # noqa: E402

from src.forecast.model import decimal_year  # noqa: E402

__all__ = ["plot_forecast"]

ZONE_COLORS = {
    "upstream_pier":   "#2a5d8a",
    "pier":            "#d96b3e",
    "downstream_pier": "#3a7a4a",
}
ZONE_LABELS = {
    "upstream_pier":   "upstream",
    "pier":            "muelle",
    "downstream_pier": "downstream",
}


def plot_forecast(series: pd.DataFrame, summary: pd.DataFrame, *,
                  target_year: float, out_path: Path) -> None:
    df = series.copy()
    df["year_dec"] = decimal_year(df["date"])

    fig, ax = plt.subplots(figsize=(12, 6.5), dpi=180)

    for _, row in summary.iterrows():
        zone = row["zone"]
        color = ZONE_COLORS.get(zone, "#555555")
        g = df[df["zone"] == zone].sort_values("year_dec")
        if g.empty:
            continue
        x, y = g["year_dec"].values, g["mean_change"].values
        n = int(row["n_full"])
        slope, intercept = row["slope_full_m_yr"], (
            row["proj_target_m"] - row["slope_full_m_yr"] * target_year
        )

        ax.scatter(x, y, s=8, alpha=0.35, color=color)

        x_line = np.linspace(x.min(), target_year, 200)
        y_line = slope * x_line + intercept

        x_mean = x.mean()
        sxx = np.sum((x - x_mean) ** 2)
        resid = y - (slope * x + intercept)
        s_resid = np.sqrt(np.sum(resid ** 2) / (n - 2))
        tval = stats.t.ppf(0.975, n - 2)
        pi_line = tval * s_resid * np.sqrt(1 + 1 / n + (x_line - x_mean) ** 2 / sxx)

        label = (f"{ZONE_LABELS.get(zone, zone)}: {slope:+.2f} m/año "
                 f"(R²={row['r2_full']:.2f})")
        ax.plot(x_line, y_line, color=color, linewidth=2.0, label=label)
        ax.fill_between(x_line, y_line - pi_line, y_line + pi_line,
                        color=color, alpha=0.10)
        ax.axvline(x.max(), color="grey", linewidth=0.6, linestyle=":")
        ax.errorbar([target_year], [row["proj_target_m"]],
                    yerr=[row["pi95_target_m"]], fmt="o", color=color,
                    markersize=5, capsize=4, linewidth=1.3)

    ax.axhline(0, color="grey", linewidth=0.8, linestyle="--")
    ax.set_xlabel("Año")
    ax.set_ylabel("Cambio acumulado de la línea de costa (m)\n"
                  "[− = retroceso, + = avance]")
    ax.set_title(
        f"Pronóstico lineal por zona — extrapolación a {int(target_year)} "
        f"con intervalo de predicción 95 %\n"
        f"Ajuste OLS sobre serie observada; línea punteada = fin de datos observados"
    )
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(True, linewidth=0.3, alpha=0.5)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)
