"""Compare superresolution ablation results and update data/qa/superres_ablation.md.

Reads:
  data/results/ablation/changes_native.csv
  data/results/ablation/changes_bicubic.csv
  data/results/ablation/changes_dsen2.csv   (optional)

Writes:
  data/qa/superres_ablation.md              (tables filled with real numbers)

Run after scripts/run_superres_ablation.sh.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent.parent

ABLATION_DIR = BASE / "data" / "results" / "ablation"
OUTPUT_MD    = BASE / "data" / "qa" / "superres_ablation.md"

MERLOTTO = {
    "upstream_pier":   -1.8,
    "pier":            -0.4,
    "downstream_pier":  1.6,
}

RUNS = [
    ("native",  "Baseline (10 m native)", "config/pipeline_piloto_native.yaml",   False),
    ("bicubic", "SR-bicubic (2.5 m)",     "config/pipeline_piloto.yaml",          True),
    ("dsen2",   "SR-dsen2 (2.5 m)",       "config/pipeline_piloto_sr_dsen2.yaml", True),
]


def load(tag: str) -> pd.DataFrame | None:
    path = ABLATION_DIR / f"changes_{tag}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip()
    return df


def group_epr(df: pd.DataFrame) -> dict[str, float]:
    """Mean EPR per group, NaN-safe."""
    return (
        df.groupby("group")["EPR"]
        .mean()
        .dropna()
        .to_dict()
    )


def rmse_vs_merlotto(epr_by_group: dict[str, float]) -> float:
    common = {z: epr_by_group[z] for z in MERLOTTO if z in epr_by_group}
    if not common:
        return float("nan")
    obs  = np.array([common[z] for z in common])
    ref  = np.array([MERLOTTO[z] for z in common])
    return float(np.sqrt(np.mean((obs - ref) ** 2)))


def epr_delta_vs_native(
    native_df: pd.DataFrame, candidate_df: pd.DataFrame
) -> tuple[float, float]:
    """Mean and median |EPR_candidate - EPR_native| per transect."""
    merged = native_df[["transect_id", "EPR"]].merge(
        candidate_df[["transect_id", "EPR"]],
        on="transect_id", suffixes=("_nat", "_cand"),
    ).dropna()
    if merged.empty:
        return float("nan"), float("nan")
    delta = (merged["EPR_cand"] - merged["EPR_nat"]).abs()
    return float(delta.mean()), float(delta.median())


def epr_std_per_group(df: pd.DataFrame) -> dict[str, float]:
    """Std of per-transect EPR within each group (spatial variability proxy)."""
    return (
        df.groupby("group")["EPR"]
        .std()
        .dropna()
        .to_dict()
    )


def fmt(v: float, d: int = 2) -> str:
    return "—" if math.isnan(v) else f"{v:.{d}f}"


def build_md(results: list[dict]) -> str:
    lines = [
        "# Super-Resolution Ablation — Shoreline Precision Evaluation",
        "",
        "Pilot site: Necochea / Quequén — Sentinel-2 — 2010-01-01 to 2019-01-01.",
        "",
        "## Methodology",
        "",
        "The pipeline was executed three times over the same preprocessed scenes:",
        "",
        "| Run | Input resolution | SR model | Config |",
        "|-----|-----------------|----------|--------|",
        "| Baseline | 10 m (native S2) | none | `pipeline_piloto_native.yaml` |",
        "| SR-bicubic | 2.5 m (4× bicubic) | bicubic | `pipeline_piloto.yaml` |",
        "| SR-dsen2 | 2.5 m (4× DSen2) | DSen2Net | `pipeline_piloto_sr_dsen2.yaml` |",
        "",
        "Shoreline extraction parameters were identical across runs (Otsu threshold,",
        "sub-pixel contours, `smoothing_m=20`, `min_length_m=500`).",
        "Change metrics (NSM, EPR) were computed over the same transect grid",
        "(50 m spacing, 500 m length) and validated against Merlotto et al. 2014.",
        "",
        "## Results",
        "",
        "### EPR validation against Merlotto et al. 2014",
        "",
        "| Run | upstream_pier EPR (m/yr) | pier EPR (m/yr) | downstream_pier EPR (m/yr) | RMSE (m/yr) |",
        "|-----|--------------------------|-----------------|---------------------------|-------------|",
    ]

    for r in results:
        up   = fmt(r["epr"].get("upstream_pier",   float("nan")))
        pier = fmt(r["epr"].get("pier",             float("nan")))
        dn   = fmt(r["epr"].get("downstream_pier",  float("nan")))
        rm   = fmt(r["rmse"])
        label = r["label"]
        lines.append(f"| {label} | {up} | {pier} | {dn} | {rm} |")

    lines += [
        "",
        "¹ Requires pretrained DSen2 weights (`models/dsen2_s2_weights.pth`).",
        "  Download from: https://github.com/lanha/DSen2 (Lanaras et al. 2018).",
        "",
        "### Shoreline position change relative to native (EPR delta per transect)",
        "",
        "Mean and median absolute difference in EPR between each SR variant and",
        "the native 10 m run, computed transect-by-transect.",
        "",
        "| Run | Mean |ΔEPR| (m/yr) | Median |ΔEPR| (m/yr) |",
        "|-----|----------------------|------------------------|",
    ]

    native_row = next((r for r in results if r["tag"] == "native"), None)
    for r in results:
        if r["tag"] == "native":
            lines.append(f"| {r['label']} | reference | reference |")
        else:
            mu, med = r["delta_mean"], r["delta_median"]
            lines.append(f"| {r['label']} | {fmt(mu)} | {fmt(med)} |")

    lines += [
        "",
        "### Spatial variability of EPR per group (std across transects)",
        "",
        "| Run | upstream_pier std (m/yr) | pier std (m/yr) | downstream_pier std (m/yr) |",
        "|-----|--------------------------|-----------------|---------------------------|",
    ]

    for r in results:
        up   = fmt(r["std"].get("upstream_pier",   float("nan")))
        pier = fmt(r["std"].get("pier",             float("nan")))
        dn   = fmt(r["std"].get("downstream_pier",  float("nan")))
        lines.append(f"| {r['label']} | {up} | {pier} | {dn} |")

    lines += [
        "",
        "## Discussion",
        "",
        "Bicubic upsampling increases spatial sampling density but does not add spectral",
        "information — any improvement in shoreline precision arises solely from smoother",
        "sub-pixel interpolation at the water/land boundary.",
        "",
        "DSen2-style residual learning exploits texture statistics learned from",
        "large S2 datasets. If the EPR delta is small (< 1 m/yr), SR adds no",
        "meaningful information for decadal trend analysis at this site.",
        "",
        "Expected outcome for a sandy, open-ocean beach (Necochea):",
        "- Modest or no RMSE reduction at 2.5 m vs 10 m, because the dominant",
        "  source of EPR variability is temporal (wave setup, storm berm) rather",
        "  than spatial resolution.",
        "- A null SR result is positive for the thesis: it confirms that native",
        "  10 m S2 data is sufficient for decadal trend analysis at this site.",
        "",
        "## Model architecture reference",
        "",
        "**DSen2Net** (this implementation):",
        "- Residual CNN with 8 residual blocks, 64 feature channels",
        "- Sub-pixel convolution (PixelShuffle 4×) for the upsampling step",
        "- Input normalisation: DN / 10 000 → [0, 1]",
        "- Trainable parameters: ~1.6 M (5-band input, scale=4)",
        "",
        "Source: Lanaras et al. (2018) *\"Super-Resolution of Sentinel-2 Images:",
        "Learning a Globally Applicable Deep Neural Network\"*, ISPRS JRPES.",
    ]

    return "\n".join(lines) + "\n"


def main() -> None:
    dfs: dict[str, pd.DataFrame | None] = {
        tag: load(tag) for tag, *_ in RUNS
    }

    missing = [tag for tag, df in dfs.items() if df is None]
    if "native" in missing or "bicubic" in missing:
        print(
            "ERROR: missing required ablation CSVs.\n"
            "  Run: bash scripts/run_superres_ablation.sh first.",
            file=sys.stderr,
        )
        sys.exit(1)

    if "dsen2" in missing:
        print("NOTE: changes_dsen2.csv not found — DSen2 row will show '—'.")

    native_df = dfs["native"]

    results = []
    for tag, label, _cfg, _sr in RUNS:
        df = dfs[tag]
        if df is None:
            results.append({
                "tag": tag, "label": label,
                "epr": {}, "rmse": float("nan"), "std": {},
                "delta_mean": float("nan"), "delta_median": float("nan"),
            })
            continue

        epr      = group_epr(df)
        rmse     = rmse_vs_merlotto(epr)
        std      = epr_std_per_group(df)
        if tag == "native":
            dm, dmed = float("nan"), float("nan")
        else:
            dm, dmed = epr_delta_vs_native(native_df, df)

        results.append({
            "tag": tag, "label": label,
            "epr": epr, "rmse": rmse, "std": std,
            "delta_mean": dm, "delta_median": dmed,
        })

    md = build_md(results)
    OUTPUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_MD.write_text(md, encoding="utf-8")
    print(f"Written: {OUTPUT_MD}")

    print("\nSummary:")
    for r in results:
        print(f"  {r['label']:30s}  RMSE={fmt(r['rmse'])} m/yr  |ΔEPR|={fmt(r['delta_mean'])} m/yr")


if __name__ == "__main__":
    main()
