#!/usr/bin/env bash
# Super-resolution ablation study — runs three pipeline variants and collects results.
#
# Prerequisites:
#   - Preprocessed scenes already in data/processed/preprocessed/  (run preprocess first)
#   - .venv activated (done below)
#   - DSen2 weights at models/dsen2_s2_weights.pth for run C (optional)
#
# Usage:
#   bash scripts/run_superres_ablation.sh
#
# Outputs:
#   data/results/ablation/changes_native.csv
#   data/results/ablation/changes_bicubic.csv
#   data/results/ablation/changes_dsen2.csv   (only if weights present)
#   data/qa/superres_ablation.md              (updated with results)

set -euo pipefail

BASE="$(cd "$(dirname "$0")/.." && pwd)"
ABLATION_DIR="$BASE/data/results/ablation"
WEIGHTS="$BASE/models/dsen2_s2_weights.pth"

source "$BASE/.venv/bin/activate"

mkdir -p "$ABLATION_DIR"

echo "============================================================"
echo "  Super-resolution ablation — Necochea/Quequén S2 2010-2019"
echo "============================================================"

PRE_DIR="$BASE/data/processed/preprocessed"
if [ -z "$(ls -A "$PRE_DIR" 2>/dev/null)" ]; then
    echo "ERROR: no preprocessed scenes found in $PRE_DIR"
    echo "  Run: python -m src.run --config config/pipeline_piloto_native.yaml --stage preprocess"
    exit 1
fi
echo "Found preprocessed scenes in $PRE_DIR"

# ── Run A: native (10 m, no superresolution) ─────────────────────────────────
echo ""
echo "--- Run A: native 10 m ---"
rm -rf "$BASE/data/processed/shorelines"
python -m src.run --config config/pipeline_piloto_native.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto_native.yaml --stage changes
cp "$BASE/data/results/changes.csv" "$ABLATION_DIR/changes_native.csv"
echo "Run A done → changes_native.csv"

# ── Run B: SR bicubic (2.5 m) ────────────────────────────────────────────────
echo ""
echo "--- Run B: SR bicubic 2.5 m ---"
rm -rf "$BASE/data/processed/superres" "$BASE/data/processed/shorelines_sr"
python -m src.run --config config/pipeline_piloto_sr_bicubic.yaml --stage superres
python -m src.run --config config/pipeline_piloto_sr_bicubic.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto_sr_bicubic.yaml --stage changes
cp "$BASE/data/results/changes.csv" "$ABLATION_DIR/changes_bicubic.csv"
echo "Run B done → changes_bicubic.csv"

# ── Run C: SR DSen2 (2.5 m) ──────────────────────────────────────────────────
echo ""
echo "--- Run C: SR DSen2 2.5 m ---"
if [ ! -f "$WEIGHTS" ]; then
    echo "SKIP: DSen2 weights not found at $WEIGHTS"
    echo "  Download from https://github.com/lanha/DSen2 and place at models/dsen2_s2_weights.pth"
    echo "  Then re-run this script — runs A and B will be skipped (CSVs already exist)."
else
    rm -rf "$BASE/data/processed/superres" "$BASE/data/processed/shorelines_sr"
    python -m src.run --config config/pipeline_piloto_sr_dsen2.yaml --stage superres
    python -m src.run --config config/pipeline_piloto_sr_dsen2.yaml --stage shoreline
    python -m src.run --config config/pipeline_piloto_sr_dsen2.yaml --stage changes
    cp "$BASE/data/results/changes.csv" "$ABLATION_DIR/changes_dsen2.csv"
    echo "Run C done → changes_dsen2.csv"
fi

# ── Generate report ───────────────────────────────────────────────────────────
echo ""
echo "--- Generating ablation report ---"
python scripts/compare_superres_ablation.py
echo ""
echo "Done. Report: data/qa/superres_ablation.md"
