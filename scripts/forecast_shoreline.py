"""Shoreline forecast — thin CLI wrapper around src.forecast (§9.7 / §6.10).

The actual logic lives in the pipeline module `src/forecast/` and normally
runs as the `forecast` stage:

    python -m src.run --config config/pipeline.yaml --stage forecast

This wrapper allows running it standalone against any results tree:

    THESIS_DATA_ROOT=data/full python scripts/forecast_shoreline.py
    python scripts/forecast_shoreline.py --data-root data/full --target-year 2050

Reads:
  {data_root}/qa/erosion_timeseries.csv   (scripts/erosion_timeseries.py)
Writes:
  {data_root}/qa/forecast_shoreline.csv
  {data_root}/qa/figuras/fig9_7_forecast.png
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.forecast.model import forecast_zones  # noqa: E402
from src.forecast.plot import plot_forecast    # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description="Per-zone OLS shoreline forecast")
    p.add_argument("--data-root", type=Path,
                   default=Path(os.environ.get("THESIS_DATA_ROOT", "data/full")),
                   help="Results tree (default: $THESIS_DATA_ROOT or data/full)")
    p.add_argument("--target-year", type=float, default=2050)
    p.add_argument("--recent-start", type=float, default=2011)
    args = p.parse_args()

    data_root = args.data_root if args.data_root.is_absolute() else ROOT / args.data_root
    in_csv = data_root / "qa" / "erosion_timeseries.csv"
    if not in_csv.exists():
        raise SystemExit(f"{in_csv} not found — run scripts/erosion_timeseries.py first.")

    series = pd.read_csv(in_csv, parse_dates=["date"])
    summary = forecast_zones(series, target_year=args.target_year,
                             recent_start=args.recent_start)

    out_csv = data_root / "qa" / "forecast_shoreline.csv"
    summary.to_csv(out_csv, index=False)
    print(f"Wrote {out_csv}")

    out_fig = data_root / "qa" / "figuras" / "fig9_7_forecast.png"
    out_fig.parent.mkdir(parents=True, exist_ok=True)
    plot_forecast(series, summary, target_year=args.target_year, out_path=out_fig)
    print(f"Wrote {out_fig}")

    pd.set_option("display.width", 160)
    print(summary.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
