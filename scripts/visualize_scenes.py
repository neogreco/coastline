"""Visual inspection of Sentinel-2 scenes with cloud mask overlay.

By default reads data/qa/cloud_cover_report.csv and shows the N scenes
with the highest QA60 discrepancy (clouds missed by QA60) alongside
clean reference scenes.

Usage:
    # Auto: top-6 problematic from report + 4 clean reference scenes
    python scripts/visualize_scenes.py

    # Specific dates
    python scripts/visualize_scenes.py --scenes 2022-07-22 2022-03-19

    # Only the specified dates
    python scripts/visualize_scenes.py --scenes 2022-07-22 --only-these

    # Control how many scenes per category
    python scripts/visualize_scenes.py --top-problematic 8 --n-clean 4

Output: data/qa/visual_check.png
"""

import argparse
import logging
import random
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import rasterio

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
MS_DIR = ROOT / "data/raw/necochea/S2/ms"
MASK_DIR = ROOT / "data/raw/necochea/S2/mask"
QA_DIR = ROOT / "data/qa"
REPORT_CSV = QA_DIR / "cloud_cover_report.csv"

RGB_BANDS = (2, 1, 0)  # R, G, B (CoastSat S2 ms: B=0, G=1, R=2, NIR=3, SWIR1=4)


def _stem_to_paths(date_prefix: str) -> tuple[Path, Path]:
    ms_matches   = sorted(MS_DIR.glob(f"{date_prefix}*_ms.tif"))
    mask_matches = sorted(MASK_DIR.glob(f"{date_prefix}*_mask.tif"))
    if not ms_matches or not mask_matches:
        raise FileNotFoundError(f"No scene found for: {date_prefix}")
    return ms_matches[0], mask_matches[0]


def _read_rgb(ms_path: Path) -> np.ndarray:
    with rasterio.open(ms_path) as src:
        data = src.read([b + 1 for b in RGB_BANDS]).astype(np.float32)
    rgb = np.zeros((data.shape[1], data.shape[2], 3), dtype=np.float32)
    for i in range(3):
        band = data[i]
        vals = band[band > 0]
        p2, p98 = (np.percentile(vals, (2, 98)) if vals.size else (0, 1))
        rgb[:, :, i] = np.clip((band - p2) / max(p98 - p2, 1e-6), 0, 1)
    return rgb


def _read_mask(mask_path: Path) -> np.ndarray:
    with rasterio.open(mask_path) as src:
        return src.read(1)


def _info_from_csv(date_prefix: str) -> dict | None:
    if not REPORT_CSV.exists():
        return None
    df = pd.read_csv(REPORT_CSV)
    match = df[df["file"].str.startswith(date_prefix)]
    if match.empty:
        return None
    row = match.iloc[0]
    return {"cc_mask": row["cc_mask"], "cc_spectral": row["cc_spectral"]}


def _title(date: str) -> str:
    info = _info_from_csv(date)
    if info:
        return f"{date}\nmask={info['cc_mask']:.0f}%  spec={info['cc_spectral']:.0f}%"
    return date


def _title_color(date: str, max_cc: float) -> str:
    info = _info_from_csv(date)
    if not info:
        return "black"
    return "red" if max(info["cc_mask"], info["cc_spectral"]) > max_cc else "green"


def select_from_report(top_problematic: int, n_clean: int, max_cc: float) -> list[str]:
    if not REPORT_CSV.exists():
        log.warning("Report not found: %s — run audit_clouds.py first", REPORT_CSV)
        return []

    df = pd.read_csv(REPORT_CSV)
    df["date_str"] = df["file"].str[:10]

    problematic = (
        df[df["qa60_miss"] > 10]
        .sort_values("qa60_miss", ascending=False)
        .head(top_problematic)["date_str"]
        .tolist()
    )

    clean_candidates = df[df["cc_max"] <= max_cc]["date_str"].tolist()
    random.seed(42)
    clean = random.sample(clean_candidates, min(n_clean, len(clean_candidates)))

    return problematic + sorted(clean)


def plot(dates: list[str], output: Path, max_cc: float, cols: int = 4) -> None:
    n = len(dates)
    rows = (n + cols - 1) // cols

    fig, axes = plt.subplots(rows, cols, figsize=(cols * 4.5, rows * 4.5))
    axes_flat = np.array(axes).reshape(-1) if n > 1 else [axes]

    for ax, date in zip(axes_flat, dates):
        try:
            ms_path, mask_path = _stem_to_paths(date)
            rgb  = _read_rgb(ms_path)
            mask = _read_mask(mask_path)

            ax.imshow(rgb)

            overlay = np.zeros((*mask.shape, 4), dtype=np.float32)
            overlay[mask > 0] = [1.0, 0.2, 0.2, 0.5]
            ax.imshow(overlay)

            color = _title_color(date, max_cc)
            ax.set_title(_title(date), fontsize=8.5, color=color, fontweight="bold")
        except FileNotFoundError as e:
            log.warning(str(e))
            ax.set_title(f"{date}\nNot found", fontsize=8.5, color="gray")
        ax.axis("off")

    for ax in axes_flat[n:]:
        ax.set_visible(False)

    patch_mask = mpatches.Patch(color="red", alpha=0.5, label="QA60 masked")
    patch_ok   = mpatches.Patch(color="green", label=f"cc_max ≤ {max_cc}%")
    patch_bad  = mpatches.Patch(color="red",   label=f"cc_max > {max_cc}%")
    fig.legend(handles=[patch_mask, patch_ok, patch_bad],
               loc="lower center", ncol=3, fontsize=9, bbox_to_anchor=(0.5, 0.005))

    fig.suptitle(
        "Visual check — Sentinel-2 Necochea\n"
        "Red title = problematic  |  spec = spectral cloud estimate",
        fontsize=11, y=1.01,
    )
    fig.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=150, bbox_inches="tight")
    log.info("Plot saved to: %s", output)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenes", nargs="+", default=None,
                        help="Date prefixes YYYY-MM-DD. If omitted, reads from CSV report.")
    parser.add_argument("--top-problematic", type=int, default=6,
                        help="Top-N scenes with highest QA60-miss from report (default: 6)")
    parser.add_argument("--n-clean", type=int, default=4,
                        help="Clean reference scenes (default: 4)")
    parser.add_argument("--only-these", action="store_true")
    parser.add_argument("--max-cc", type=float, default=15.0)
    parser.add_argument("--output", type=Path, default=QA_DIR / "visual_check.png")
    args = parser.parse_args()

    if args.scenes and args.only_these:
        dates = args.scenes
    elif args.scenes:
        reporte = select_from_report(0, args.n_clean, args.max_cc)
        clean = [d for d in reporte if d not in args.scenes][:args.n_clean]
        dates = args.scenes + clean
    else:
        dates = select_from_report(args.top_problematic, args.n_clean, args.max_cc)

    log.info("Visualizing %d scenes", len(dates))
    plot(dates, args.output, max_cc=args.max_cc)


if __name__ == "__main__":
    main()
