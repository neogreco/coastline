"""Cloud coverage audit for downloaded Sentinel-2 scenes.

Uses two complementary metrics:
  - cc_mask:     fraction of pixels flagged by QA60 (CoastSat)
  - cc_spectral: spectral estimate (detects what QA60 misses)

Usage:
    python scripts/audit_clouds.py [--site necochea] [--sensor S2]

Output:
    - Console report (totals, stats, temporal gaps, QA60 discrepancies)
    - data/qa/cloud_cover.png
    - data/qa/cloud_cover_report.csv
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import rasterio

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
DATA_RAW = ROOT / "data" / "raw"
QA_DIR = ROOT / "data" / "qa"

# CoastSat S2 ms bands: 0=Blue, 1=Green, 2=Red, 3=NIR, 4=SWIR1
# Empirical thresholds for S2 TOA reflectance (uint16, scale ~10000)
_CC_BRIGHT_MIN = 1800
_CC_NIR_MIN = 1200
_CC_BLUE_OVER_GREEN = 0.85


def _parse_date(filename: str) -> pd.Timestamp:
    date_str = Path(filename).stem.split("_")[0]
    date_only = "-".join(date_str.split("-")[:3])
    return pd.Timestamp(date_only)


def _cloud_cover_mask(mask_path: Path) -> float:
    """Cloud cover from QA60 mask [0–100]."""
    with rasterio.open(mask_path) as src:
        mask = src.read(1)
    return float((mask > 0).sum() / mask.size * 100) if mask.size else np.nan


def _cloud_cover_spectral(ms_path: Path) -> float:
    """Spectral cloud cover estimate: bright pixels in visible+NIR that are not water [0–100].

    Uses the fact that water absorbs NIR even when turbid, while clouds reflect it strongly.
    """
    with rasterio.open(ms_path) as src:
        data = src.read()  # (5, H, W) uint16: B, G, R, NIR, SWIR1

    blue, green, red, nir = data[0], data[1], data[2], data[3]

    valid = (red > 0) & (nir > 0)
    if valid.sum() == 0:
        return np.nan

    cloud = (
        valid
        & (red > _CC_BRIGHT_MIN)
        & (nir > _CC_NIR_MIN)
        & (blue.astype(float) >= green.astype(float) * _CC_BLUE_OVER_GREEN)
    )
    return float(cloud.sum() / valid.sum() * 100)


def load_scenes(site: str, sensor: str) -> pd.DataFrame:
    meta_dir = DATA_RAW / site / sensor / "meta"
    mask_dir = DATA_RAW / site / sensor / "mask"
    ms_dir   = DATA_RAW / site / sensor / "ms"

    if not meta_dir.exists():
        log.error("Metadata directory not found: %s", meta_dir)
        sys.exit(1)

    records = []
    for txt in sorted(meta_dir.glob("*.txt")):
        date = _parse_date(txt.name)
        stem = txt.stem
        mask_path = mask_dir / f"{stem}_mask.tif"
        ms_path   = ms_dir   / f"{stem}_ms.tif"

        if not mask_path.exists() or not ms_path.exists():
            log.warning("Missing files for %s — skipping", txt.name)
            continue

        cc_mask = _cloud_cover_mask(mask_path)
        cc_spec = _cloud_cover_spectral(ms_path)
        records.append({
            "date": date,
            "file": txt.name,
            "cc_mask": cc_mask,
            "cc_spectral": cc_spec,
            "cc_max": max(cc_mask, cc_spec),
            "qa60_miss": max(0.0, cc_spec - cc_mask),
        })

    if not records:
        log.error("No scenes found.")
        sys.exit(1)

    df = pd.DataFrame(records).sort_values("date").reset_index(drop=True)
    df["month"] = df["date"].dt.to_period("M")
    return df


def report(df: pd.DataFrame, max_cc: float = 15.0) -> bool:
    log.info("=" * 65)
    log.info("CLOUD COVERAGE AUDIT — Sentinel-2")
    log.info("=" * 65)
    log.info("Total scenes  : %d", len(df))
    log.info("Period        : %s → %s", df["date"].min().date(), df["date"].max().date())
    log.info("")
    log.info("              mean     max     min")
    log.info("  cc_mask  :  %5.1f%%  %5.1f%%  %5.1f%%  (QA60)",
             df["cc_mask"].mean(), df["cc_mask"].max(), df["cc_mask"].min())
    log.info("  cc_spec  :  %5.1f%%  %5.1f%%  %5.1f%%  (spectral)",
             df["cc_spectral"].mean(), df["cc_spectral"].max(), df["cc_spectral"].min())

    flagged = df[df["cc_max"] > max_cc].sort_values("cc_max", ascending=False)
    log.info("")
    log.info("Scenes with cc_max > %.0f%%: %d", max_cc, len(flagged))
    for _, row in flagged.iterrows():
        note = "⚠ QA60 miss" if row["qa60_miss"] > 10 else ""
        log.warning("  %s  mask=%4.1f%%  spec=%4.1f%%  %s",
                    row["file"], row["cc_mask"], row["cc_spectral"], note)

    underestimates = df[df["qa60_miss"] > 10].sort_values("qa60_miss", ascending=False)
    if not underestimates.empty:
        log.warning("")
        log.warning("Scenes where QA60 underestimates >10pp (undetected clouds): %d",
                    len(underestimates))
        for _, row in underestimates.iterrows():
            log.warning("  %s  mask=%.1f%%  spec=%.1f%%  (Δ=%.1f%%)",
                        row["file"], row["cc_mask"], row["cc_spectral"], row["qa60_miss"])

    per_month = df.groupby("month").size()
    log.info("")
    log.info("Scenes per month:")
    for month, n in per_month.items():
        log.info("  %s: %d", month, n)

    date_range = pd.period_range(df["month"].min(), df["month"].max(), freq="M")
    months_missing = [str(m) for m in date_range if m not in per_month.index]
    if months_missing:
        log.warning("Months without scenes (%d): %s", len(months_missing), ", ".join(months_missing))
    else:
        log.info("No temporal gaps.")

    monthly_coverage = len(per_month) / len(date_range) * 100
    no_excess = (df["cc_max"] <= max_cc).all()
    coverage_ok = monthly_coverage >= 80.0

    log.info("")
    log.info("Acceptance criteria:")
    log.info("  ≥1 scene in ≥80%% of months : %.1f%% → %s",
             monthly_coverage, "OK" if coverage_ok else "FAIL")
    log.info("  No scene with cc_max > %.0f%%  : %s",
             max_cc, "OK" if no_excess else "FAIL — see list above")

    return coverage_ok and no_excess


def plot(df: pd.DataFrame, max_cc: float, output_path: Path) -> None:
    fig, axes = plt.subplots(3, 1, figsize=(13, 10),
                             gridspec_kw={"height_ratios": [3, 2, 1]})

    ax = axes[0]
    ax.scatter(df["date"], df["cc_mask"],     s=14, alpha=0.6, color="steelblue",  label="cc_mask (QA60)")
    ax.scatter(df["date"], df["cc_spectral"], s=14, alpha=0.6, color="darkorange", label="cc_spectral")
    ax.axhline(max_cc, color="red", linestyle="--", linewidth=1, label=f"Threshold {max_cc}%")
    ax.set_ylabel("Cloud cover (%)")
    ax.set_title("Cloud coverage — Sentinel-2 Necochea (2022–2024)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha="right")
    ax.legend(fontsize=9)
    ax.set_ylim(-1, max(df[["cc_mask", "cc_spectral"]].max().max() + 5, max_cc + 5))
    ax.grid(True, alpha=0.3)

    ax2 = axes[1]
    colors = ["crimson" if v > 10 else "gray" for v in df["qa60_miss"]]
    ax2.bar(df["date"], df["qa60_miss"], width=1.5, color=colors, alpha=0.8)
    ax2.axhline(10, color="crimson", linestyle=":", linewidth=1, label="Discrepancy threshold 10pp")
    ax2.set_ylabel("QA60 miss (pp)")
    ax2.set_title("QA60 underestimation (cc_spectral − cc_mask)", fontsize=10)
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax2.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    plt.setp(ax2.xaxis.get_majorticklabels(), rotation=45, ha="right")
    ax2.legend(fontsize=8)
    ax2.grid(True, alpha=0.3)

    ax3 = axes[2]
    per_month = df.groupby("month").size()
    ax3.bar([m.to_timestamp() for m in per_month.index], per_month.values, width=20,
            color="teal", alpha=0.7)
    ax3.axhline(1, color="orange", linestyle=":", linewidth=1)
    ax3.set_ylabel("Scenes/month")
    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax3.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    plt.setp(ax3.xaxis.get_majorticklabels(), rotation=45, ha="right")
    ax3.grid(True, alpha=0.3)

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    log.info("Plot saved to: %s", output_path)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Cloud coverage audit")
    parser.add_argument("--site", default="necochea")
    parser.add_argument("--sensor", default="S2")
    parser.add_argument("--max-cc", type=float, default=15.0)
    parser.add_argument("--output", type=Path, default=QA_DIR / "cloud_cover.png")
    args = parser.parse_args()

    df = load_scenes(args.site, args.sensor)
    ok = report(df, max_cc=args.max_cc)

    df.to_csv(QA_DIR / "cloud_cover_report.csv", index=False)
    log.info("CSV saved to: %s", QA_DIR / "cloud_cover_report.csv")

    plot(df, max_cc=args.max_cc, output_path=args.output)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
