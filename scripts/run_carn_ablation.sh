#!/usr/bin/env bash
# CARN ablation study — compares three pipeline variants at scale=2 (10 m → 5 m).
#
# Runs:
#   A — Native 10 m (reuses changes_native.csv from the DSen2 ablation if it exists)
#   B — Bicubic 2× (10 m → 5 m, no learned SR)
#   C — CARNNet 2× (10 m → 5 m, trained by scripts/train_carn.py)
#
# Prerequisites:
#   - Preprocessed scenes in data/processed/preprocessed/
#   - .venv activated (done below)
#   - CARN weights at models/carn_s2_weights.pth
#     Train with: source .venv/bin/activate && python scripts/train_carn.py
#
# Outputs:
#   data/results/ablation/changes_native.csv      (may already exist)
#   data/results/ablation/changes_bicubic2.csv
#   data/results/ablation/changes_carn.csv
#   data/qa/carn_ablation.md                      (updated by compare_carn_ablation.py)

set -euo pipefail

BASE="$(cd "$(dirname "$0")/.." && pwd)"
ABLATION_DIR="$BASE/data/results/ablation"
WEIGHTS="$BASE/models/carn_s2_weights.pth"

source "$BASE/.venv/bin/activate"

mkdir -p "$ABLATION_DIR"

echo "============================================================"
echo "  CARN ablation — Necochea/Quequén S2 scale=2 (10m → 5m)"
echo "============================================================"

PRE_DIR="$BASE/data/processed/preprocessed"
if [ -z "$(ls -A "$PRE_DIR" 2>/dev/null)" ]; then
    echo "ERROR: no preprocessed scenes found in $PRE_DIR"
    exit 1
fi
echo "Found preprocessed scenes in $PRE_DIR"

# ── Run A: native 10 m ────────────────────────────────────────────────────────
# Reuse from DSen2 ablation when available to avoid re-running the extraction.
if [ -f "$ABLATION_DIR/changes_native.csv" ]; then
    echo ""
    echo "--- Run A: native 10 m (reusing existing changes_native.csv) ---"
else
    echo ""
    echo "--- Run A: native 10 m ---"
    rm -rf "$BASE/data/processed/shorelines"
    python -m src.run --config config/pipeline_piloto_native.yaml --stage shoreline
    python -m src.run --config config/pipeline_piloto_native.yaml --stage changes
    cp "$BASE/data/results/changes.csv" "$ABLATION_DIR/changes_native.csv"
    echo "Run A done → changes_native.csv"
fi

# ── Run B: bicubic 2× ─────────────────────────────────────────────────────────
echo ""
echo "--- Run B: bicubic 2× (5 m) ---"
rm -rf "$BASE/data/processed/superres" "$BASE/data/processed/shorelines_sr"
python -m src.run --config config/pipeline_piloto_sr_bicubic2.yaml --stage superres
python -m src.run --config config/pipeline_piloto_sr_bicubic2.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto_sr_bicubic2.yaml --stage changes
cp "$BASE/data/results/changes.csv" "$ABLATION_DIR/changes_bicubic2.csv"
echo "Run B done → changes_bicubic2.csv"

# ── Run C: CARN 2× ────────────────────────────────────────────────────────────
echo ""
echo "--- Run C: CARN 2× (5 m) ---"
if [ ! -f "$WEIGHTS" ]; then
    echo "ERROR: CARN weights not found at $WEIGHTS"
    echo "  Train first: source .venv/bin/activate && python scripts/train_carn.py"
    exit 1
fi
rm -rf "$BASE/data/processed/superres" "$BASE/data/processed/shorelines_sr"
python -m src.run --config config/pipeline_piloto_sr_carn.yaml --stage superres
python -m src.run --config config/pipeline_piloto_sr_carn.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto_sr_carn.yaml --stage changes
cp "$BASE/data/results/changes.csv" "$ABLATION_DIR/changes_carn.csv"
echo "Run C done → changes_carn.csv"

# ── Generate report ───────────────────────────────────────────────────────────
echo ""
echo "--- Generating CARN ablation report ---"
python scripts/compare_carn_ablation.py
echo ""
echo "Done. Report: data/qa/carn_ablation.md"
