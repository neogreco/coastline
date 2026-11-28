"""Recompute tide-correction effect on EPR over the full multi-sensor run.

Corrected EPR comes from the existing results/changes.csv (tide-corrected run).
Uncorrected EPR is computed here by running calculate_changes on the raw
(un-corrected) shorelines with the same baseline/transects/config.

Outputs a per-zone comparison table to stdout.
"""
from __future__ import annotations

import sys
from pathlib import Path
from collections import defaultdict

import geopandas as gpd
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import load_config
from src.changes import calculate_changes

BASE = Path(__file__).resolve().parents[1]
cfg = load_config(BASE / "config" / "pipeline.yaml")
data_dir = BASE / cfg.output_dir
index = cfg.indices.get("primary", "mndwi")

# ── uncorrected shorelines ──────────────────────────────────────────────
sl_dir = data_dir / "processed" / "shorelines"
geojsons = sorted(sl_dir.glob(f"*_{index}.geojson"))
dated = []
for p in geojsons:
    stem = p.stem
    date = stem[:10]
    dated.append((date, gpd.read_file(p)))
print(f"uncorrected shorelines: {len(dated)}", file=sys.stderr)

baseline_gdf = gpd.read_file(BASE / cfg.transects["baseline"])
metrics_unc, _ = calculate_changes(dated, cfg, baseline=baseline_gdf, output_dir=None)

# ── corrected metrics from existing changes.csv ─────────────────────────
metrics_cor = pd.read_csv(data_dir / "results" / "changes.csv")


def epr_by_group(df):
    d = df[(df["n_obs"] > 0) & df["EPR"].notna()]
    return d.groupby("group")["EPR"].mean().to_dict(), d.groupby("group").size().to_dict()


unc, nunc = epr_by_group(metrics_unc)
cor, ncor = epr_by_group(metrics_cor)

REF_MERLOTTO = {"upstream_pier": 0.65, "pier": 0.13, "downstream_pier": -0.40}

print("group,n_unc,EPR_unc,n_cor,EPR_cor,dEPR,Merlotto")
for g in ["upstream_pier", "pier", "downstream_pier"]:
    u = unc.get(g, float("nan"))
    c = cor.get(g, float("nan"))
    print(f"{g},{nunc.get(g,0)},{u:.3f},{ncor.get(g,0)},{c:.3f},{c-u:.3f},{REF_MERLOTTO[g]:+.2f}")


# RMSE vs Merlotto for both
def rmse(vals):
    import math
    errs = [(vals[g] - REF_MERLOTTO[g]) ** 2 for g in REF_MERLOTTO if g in vals]
    return math.sqrt(sum(errs) / len(errs))


print(f"RMSE_unc_vs_Merlotto={rmse(unc):.3f}", file=sys.stderr)
print(f"RMSE_cor_vs_Merlotto={rmse(cor):.3f}", file=sys.stderr)
