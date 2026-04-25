# Phase 3 — Pilot consolidation (before scaling to Landsat)

Context: phase 2 delivered code (tides + superres + refactor) but pilot numbers are not defensible yet:
- Validation RMSE got **worse** after the refactor (14.84 → 38.23 m/yr) and `upstream_pier` sign flipped (−16.64 → +52.15 m/yr) — regression, not a legit result.
- Transects cover only ~750 m of the 4.2 km AOI (auto baseline picks the longest contiguous segment, which sits entirely inside `upstream_pier`).
- AWEInsh still 0 shorelines (S2 downloads lack B12).
- Tide correction: code ready, no SHN CSV, not executed.
- Superres ablation: code ready, not executed.

**Goal of phase 3:** ship a pilot whose numbers are defensible in §8 Results. No Landsat, no new features — only fix what's broken.

Execution order: **1 → 2 → 3 → 4 → 5**. Items 3 and 5 can run in parallel with 4 if convenient.

---

## 1. Manual baseline for transects (0.5 day)

**Problem:** `src/changes/transects.py` uses the longest LineString from the first scene's shoreline as the reference baseline. That picks a ~750 m fragment inside `upstream_pier`, leaving `pier` and `downstream_pier` with zero transects.

**Fix — code + data:**

1. **Digitize baseline in QGIS** (manual, 20 min):
   - Load an S2 true-color mosaic of the AOI.
   - Create `data/aoi/baseline.geojson` (EPSG:32721) with a single LineString tracing the mean high-water line over the full 4.2 km AOI.
   - Traverse W→E so station 0 km is at the upstream end (consistent with `transects.groups.range_km` in YAML).

2. **Add `baseline` key to YAML**:
   ```yaml
   transects:
     baseline: data/aoi/baseline.geojson   # new
     spacing_m: 50
     length_m: 500
     groups: [...]
   ```

3. **Patch `src/changes/transects.py`:**
   - If `cfg.transects.baseline` is set → load and use that LineString.
   - Else (back-compat) → fall back to current auto-pick.
   - Add log: `log.info("Using manual baseline: %s (length=%.0f m)", path, baseline.length)`.

4. **Test** (`tests/test_changes.py`):
   - `test_manual_baseline_covers_all_groups`: load synthetic baseline of 5 km, verify `generate_transects(cfg)` returns ≥ 1 transect per group.

**Acceptance:** `data/results/transects.geojson` contains transects in all 3 zones. Count check:
```
python -c "import geopandas as gpd; df=gpd.read_file('data/results/transects.geojson'); print(df.groupby('group').size())"
```
should show all of `upstream_pier`, `pier`, `downstream_pier`.

---

## 2. Debug validation regression (0.5 day)

**Problem:** post-refactor run gives `upstream_pier = +52.15 m/yr` (was `−16.64`) — sign flip + magnitude ×3. Something broke during rename or a sign convention was lost.

**Diagnosis protocol:**

1. **Unit-level sanity check first — write a deterministic smoke test.**
   File: `tests/test_changes_smoke.py`:
   ```python
   def test_epr_two_parallel_lines_known_distance():
       """Two parallel shorelines 10 m apart, 1 year apart.
       If the second one is landward, EPR must be NEGATIVE (erosion)."""
       # Build two LineStrings in EPSG:32721, offset by 10 m landward.
       # Run changes pipeline; assert EPR ≈ -10.0 m/yr.
   ```
   Run it. If it fails, the bug is in `metrics.py` or `aggregate.py` — fix there.

2. **If the unit test passes but the real pilot still gives +52:**
   - Bug is in transect orientation or distance signing. Check `transects.py`:
     - `seaward_side` convention: `left` or `right` of the baseline traversal direction.
     - For a W→E baseline in Necochea (south coast, Southern Hemisphere, ocean to the south), seaward = **right**, not left.
     - The current YAML has `tide.seaward_side: left` — that's for the tide module; the transect module may use its own convention. Audit both.
   - Print signed distances for 3 transects on 2 known dates; compare manually with a GIS measurement.

3. **Fix the convention, add a test pinning it**: `test_seaward_side_right_for_southern_coast`.

**Acceptance:** pilot rerun produces EPR values in the **same order of magnitude and sign** as pre-refactor (−10 to −20 m/yr for upstream); RMSE vs Merlotto < 20 m/yr (still large because of the 2-yr vs 30-yr window, but no longer a sign-flip regression).

---

## 3. AWEInsh parity — re-download with B12 (1 day)

**Problem:** S2 downloads have 5 bands (B2, B3, B4, B8, B11). AWEInsh needs B12 (SWIR2).

**Fix:**

1. Patch `src/download/gee.py` — pass explicit band list to CoastSat or monkey-patch the band list CoastSat uses for S2. Confirm in CoastSat source which dict to override (`SDS_download.py` has a `bands_dict` for S2).
2. Add a migration flag: `download.force_redownload: false` in YAML; when `true`, skip the "already downloaded" cache check.
3. Re-run `--stage download` for the pilot period. Expect ~340 scenes.
4. Re-run `--stage preprocess`, `--stage shoreline`.
5. Confirm `ls data/processed/shorelines/*_aweinsh.geojson | wc -l` ≥ 200.
6. Update `data/qa/index_parity.md` with the new table and a note: "AWEInsh parity achieved after adding B12 to the S2 band list."

**Test:** `tests/test_indices.py::test_aweinsh_requires_6_bands` — fails on 5-band input with a clear ValueError, passes on 6-band.

**Acceptance:** all three indices have parity (±5% of scene counts).

---

## 4. Tide correction — run it end-to-end (1 day, partly manual)

**Blocker removed:** only the SHN CSV is missing.

1. **Download SHN Quequén tide predictions 2022–2024** (manual, ~30 min):
   - Source: https://www.hidro.gov.ar (Servicio de Hidrografía Naval, Argentina). Use the tide prediction tool for Puerto Quequén.
   - Save as `data/external/tides_quequen.csv` with header `datetime,height_m`.
   - Cover hourly for the full pilot period.
   - `datetime` in ISO-8601, **local time ART (UTC−3)** — confirm which one `src/tides/model.py` expects; convert to UTC in the loader if needed.

2. **Run the tide-off / tide-on comparison:**
   ```bash
   # baseline (already have it — copy current outputs)
   cp data/results/changes.csv data/results/changes_no_tide.csv

   # with tide
   # set tide.enable: true in pipeline_piloto.yaml
   python -m src.run --config config/pipeline_piloto.yaml --stage changes
   python -m src.run --config config/pipeline_piloto.yaml --stage validate
   cp data/results/changes.csv data/results/changes_with_tide.csv
   ```

3. **Fill `data/qa/tide_correction_effect.md`** with before/after table per zone × index:
   - EPR, RMSE vs Merlotto, number of transects.
   - Narrative paragraph: "Tide correction reduced EPR variance from σ=X to σ=Y. Magnitude of horizontal correction ranged from Δ to Δ m for tide heights spanning the SHN prediction envelope."

**Acceptance:** markdown populated with real numbers; RMSE expected to drop but **even if it doesn't drop** the result is publishable (negative results are fine, they explain why super-resolution might be the more impactful lever).

---

## 5. Super-resolution ablation — run it end-to-end (1 day)

**Blocker:** DSen2 weights.

1. **Download DSen2 weights** (one-time):
   - From the authors' repo: https://github.com/lanha/DSen2 → `weights/s2_to_10m.pth` (or the 4× variant if they ship one).
   - Save to `models/dsen2_s2_weights.pth` (gitignored).
2. **Run three configs** with `pipeline_piloto.yaml`:
   - Run A — `superresolution.enabled: false` → save outputs with `_native` suffix.
   - Run B — `superresolution.enabled: true, model: bicubic` (sanity baseline).
   - Run C — `superresolution.enabled: true, model: dsen2`.
3. **Compare** shoreline RMSE vs Merlotto across the 3 runs in `data/qa/superres_ablation.md`.
4. **Write 2 paragraphs** for §8 Resultados interpreting whether SR helps over native 10 m, using bicubic as a "is it the model or just more pixels?" control.

**Acceptance:** ablation table populated; clear statement in the markdown on whether DSen2 improved, matched, or hurt precision.

---

## Phase 3 exit criteria (ready to scale to Landsat)

When all 5 items land:

- 3 zones populated in every output (transects, changes, validation).
- EPR values have the correct sign and plausible magnitude (−3 to −20 m/yr erosion depending on zone, vs Merlotto's ~−1.8 m/yr over 30 yrs — expected to be higher in 2-yr window).
- `index_parity.md` shows all three indices with similar scene counts.
- `tide_correction_effect.md` filled with real numbers.
- `superres_ablation.md` filled with real numbers.
- All tests green (`pytest -q`).
- `data/qa/validation.md` reports all 3 zones × 3 indices × (tide on / tide off) = 18 rows.

Only **then** promote `pipeline.yaml` (40-year, multi-sensor) and start the long download.

---

## Estimated time: 3–4 work days

Split: items 1, 2, 3 are coding-heavy (1.5 days). Items 4, 5 are running-heavy (1 day, mostly waiting). Item 4 has manual SHN step that you can do while item 3 re-downloads in background.

## Artifacts populated for thesis §8 after Phase 3

| File | Populated? | Thesis section |
|------|-----------|----------------|
| `data/qa/validation.md` | ✓ all 3 zones | §8.4 Validation |
| `data/qa/index_parity.md` | ✓ all 3 indices | §8.2 Multi-index comparison |
| `data/qa/tide_correction_effect.md` | ✓ before/after | §8.3 Tide correction |
| `data/qa/superres_ablation.md` | ✓ 3 runs | §8.5 Super-resolution |
| `docs/hallazgo_qa60_cloud_masking.md` | already ✓ | §8.1 Cloud masking findings |
| `docs/resultados_piloto.md` | update at end | §8 overview |
