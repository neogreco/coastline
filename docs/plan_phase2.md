# Phase 2 — Handoff for Claude Code / VSCode

Context: phase 1 is done (download, preprocess, shoreline, changes, validation, comparison modules + QA scripts + CLI). First pilot run over Necochea S2 2022–2024 revealed:
- AWEInsh shorelines not generated (0 files).
- MNDWI produced 234 shorelines vs NDWI 461 (inconsistent).
- Validation shows RMSE 14.84 m/yr against Merlotto et al. 2014 — off by an order of magnitude.
- Only `upstream_muelle` zone present in validation output; `muelle` and `downstream_muelle` missing.
- `src/superres/` is empty.
- Identifiers and YAML keys mix Spanish and English — must all be English.

**Rule from user:** all code identifiers (filenames, functions, classes, variables, YAML keys, log messages, docstrings) must be in English. Spanish stays only in the written thesis.

Execution order: **1 → 2 → 3 → 4 → 5**. Do not skip item 1 — every later change would add to the rename debt.

---

## 1. Refactor — Spanish identifiers to English (1 day)

**Goal:** all code reads as a single English codebase. Keys of `pipeline.yaml` and `pipeline_piloto.yaml` change accordingly.

### Rename map

**`src/config.py`**

| Current (ES) | New (EN) |
|---|---|
| class `AOI` | `AOI` (keep) |
| class `Periodo` | `Period` |
| class `SensorConfig` fields: `colecciones`, `coleccion`, `resolucion_m`, `muestreo`, `max_nubes_pct` | `collections`, `collection`, `resolution_m`, `sampling`, `max_cloud_pct` |
| `PipelineConfig.sensores` | `sensors` |
| `PipelineConfig.preproceso` | `preprocessing` |
| `PipelineConfig.superresolucion` | `superresolution` |
| `PipelineConfig.indices` | `indices` (keep) |
| `PipelineConfig.extraccion` | `extraction` |
| `PipelineConfig.transectas` | `transects` |
| `PipelineConfig.cambios` | `changes` |
| `PipelineConfig.validacion` | `validation` |
| `PipelineConfig.periodo` | `period` |
| field `crs_trabajo`, `crs_salida` | `working_crs`, `output_crs` |
| field `inicio`, `fin` | `start`, `end` |

**`src/download/gee.py`**
- `descargar` → `download`
- keep `build_coastsat_inputs`, `build_coastsat_settings` (already English)

**YAML files** (`config/pipeline.yaml`, `config/pipeline_piloto.yaml`)

| Current key | New key |
|---|---|
| `sensores` | `sensors` |
| `periodo` | `period` → `start`, `end` |
| `preproceso` | `preprocessing` |
| `superresolucion` | `superresolution` → `enable` inside it (was `activar`) |
| `extraccion` | `extraction` → inner keys: `umbralizacion`→`thresholding`, `subpixel`→keep, `suavizado_m`→`smoothing_m`, `min_longitud_m`→`min_length_m` |
| `transectas` | `transects` → `separacion_m`→`spacing_m`, `longitud_m`→`length_m`, `agrupamientos`→`groups`, `rango_km`→`range_km`, group names `upstream_muelle`/`muelle`/`downstream_muelle`→`upstream_pier`/`pier`/`downstream_pier` |
| `cambios` | `changes` → `metricas`→`metrics`, `referencia_epr`→`epr_reference` |
| `validacion` | `validation` → `referencias_bibliograficas`→`literature_references`, `metricas`→`metrics`, `distancia_media`→`mean_distance` |
| `indices.calcular` | `indices.compute` |
| `indices.principal` | `indices.primary` |
| `sensor.coleccion`/`resolucion_m`/`muestreo`/`max_nubes_pct` | `collection`/`resolution_m`/`sampling`/`max_cloud_pct` |
| sampling values `mensual`/`estacional` | `monthly`/`seasonal` |

**Preprocessing keys** (`cloud_mask`, `coregistracion`→`coregistration`, `pansharpening_L8_L9` keep, `armonizacion_inter_sensor`→`inter_sensor_harmonization`)

**`src/preprocess/`, `src/shoreline/`, `src/changes/`, `src/validation/`, `src/comparison/`** — audit every file; rename any Spanish identifier you find. Keep existing public functions English-named (they already follow the handoff spec).

**Data directories/files** — keep lowercase English: `data/processed/preprocessed/`, `data/qa/cloud_cover.png`, `data/qa/validation.md`, `data/results/changes.csv`, etc. Rename `data/qa/escenas_validas.csv` → `valid_scenes.csv` (already exists as `valid_scenes.csv`; drop the ES duplicate).

**Log messages** currently in Spanish → translate to English.

### Validation of refactor
- `pytest -q` all green.
- `grep -rE "(descargar|sensores|periodo|preproceso|superresolucion|extraccion|transectas|cambios|validacion|muestreo|mensual|estacional|nubes|suavizado|longitud|separacion|agrupamientos|referencia|metricas)" src/ tests/ scripts/ config/` returns zero hits.
- One full `--stage all` run on pilot produces the same artifacts (count + schema) as before.

### Commit strategy
One commit per layer: (a) YAML + config loader, (b) download module, (c) each processing module, (d) tests, (e) CLI + logs. Keeps the diff reviewable.

---

## 2. Fix multi-index generation — AWEInsh + MNDWI gap (0.5 day)

**Goal:** 3 shorelines per valid scene (one per index), matching counts across indices.

### Diagnosis steps
1. Check `src/shoreline/extract.py`: ensure the loop iterates over `cfg.indices.compute` (after rename) and does not short-circuit on exceptions per index.
2. Wrap per-index extraction in `try/except` that logs `WARNING` and continues instead of skipping the whole scene.
3. Check `src/indices/spectral.py.aweinsh` — confirm the bands passed (green, nir, swir1, swir2) match S2 band ordering in `scene["array"]` (S2 bands: B3, B8, B11, B12 respectively). If band indices are hard-coded for a different sensor layout, AWEInsh will silently fail.
4. For MNDWI gap: confirm SWIR1 (B11, 20 m native) is resampled to 10 m before the index call; a shape mismatch would throw and skip MNDWI only.

### Acceptance
- `ls data/processed/shorelines/*_aweinsh.geojson | wc -l` ≥ `ls data/processed/shorelines/*_ndwi.geojson | wc -l` × 0.9
- Same for MNDWI.
- `pytest tests/test_shoreline.py -q` covers a `test_all_indices_produced` case.

---

## 3. Tide correction module (2–3 days)

**Goal:** normalize every shoreline to a reference tide level so EPR is not biased by tide timing.

### New module `src/tides/`

Files:
- `src/tides/model.py` — tide height lookup.
- `src/tides/correction.py` — horizontal displacement from Δz using beach slope.
- `src/tides/__init__.py` — `correct_shorelines(shorelines, scenes_meta, cfg) -> list[gpd.GeoSeries]`.

### Approach

Two options; implement A first, keep B as fallback:

**A. FES2014 / pyfes** (CoastSat's canonical path)
- Requires `pyfes` (not on PyPI; install from CoastSat fork or Aviso).
- Read scene timestamps from CoastSat metadata → query tide height at AOI centroid for each timestamp.
- Reference level `z_ref = MSL` (0 m in FES).
- Horizontal correction: `dx = (z_ref - z_scene) / tan(beach_slope)`. Slope from cfg (typical 0.02–0.04 for sandy beaches; config as `tide.beach_slope`).
- Displace each shoreline vertex by `dx` along the transect-perpendicular direction (use local azimuth from the closest transect).

**B. Static SHN Quequén table** (fallback if pyfes install fails)
- Download official SHN (Servicio de Hidrografía Naval, AR) tide predictions for Puerto Quequén for the pilot period. Manual CSV in `data/external/tides_quequen.csv` with columns `datetime, height_m`.
- Linear-interpolate `z_scene` at each scene timestamp.
- Same `dx` formula.

### YAML additions

```yaml
tide:
  enable: true
  source: fes2014          # or "shn_quequen"
  beach_slope: 0.025
  reference_level_m: 0.0   # MSL
```

### CLI
Add `--stage tide` (runs after `shoreline`, before `changes`). Output: `data/processed/shorelines_corrected/{date}_{index}.geojson`. `changes` stage must consume the corrected ones when `tide.enable: true`.

### Tests (`tests/test_tides.py`)
- `test_dx_zero_when_at_reference`: `z_scene == z_ref` → no displacement.
- `test_dx_sign_convention`: positive Δz (higher tide) → landward shift; negative → seaward.
- `test_correction_preserves_topology`: corrected LineString has same vertex count and no self-intersections.

### Acceptance
- Running `changes` with `tide.enable: true` cuts the Merlotto RMSE materially (target < 5 m/yr; if not achieved, the pilot window is too short vs Merlotto's 30-yr series — document it and plan Landsat extension).

---

## 4. Complete validation — all three zones (0.5 day)

**Goal:** `data/qa/validation.md` reports upstream_pier + pier + downstream_pier.

### Steps
1. `src/validation/reference.py`: confirm `MERLOTTO_2014 = {"upstream_pier": -1.80, "pier": <value>, "downstream_pier": <value>}`. Values for `pier` and `downstream_pier`: extract from Merlotto et al. 2014 manually (or from thesis notes) and fill in — mark any missing as `None` and have `compare.py` skip with a warning, not error.
2. `src/changes/aggregate.py`: verify it emits EPR for all three groups from `transects.groups` in the YAML. If `calculate_changes` only aggregates the first group, fix the groupby.
3. `src/validation/report.py`: loop over every zone in the reference dict and include a row per zone + per index.

### Acceptance
`data/qa/validation.md` has at least 3 rows × 3 indices = 9 rows, one RMSE value per index, one mean_distance per index.

---

## 5. Super-resolution module (3–5 days)

**Goal:** upsample S2 10-m bands to 2.5 m (4×) and evaluate whether shoreline precision improves.

### New module `src/superres/`

Files:
- `src/superres/models.py` — model factory: `load_model(name: str) -> Callable[[np.ndarray], np.ndarray]`.
- `src/superres/dsen2.py` — DSen2 wrapper (Lanaras et al. 2018); loads pretrained weights.
- `src/superres/sr4rs.py` — SR4RS wrapper (Cresson, CNES) — optional, second model for ablation.
- `src/superres/apply.py` — batch apply to scenes: `upsample_scenes(input_dir, output_dir, model_name, cfg)`.
- `src/superres/__init__.py` — `run_superresolution(cfg) -> Path`.

### YAML

```yaml
superresolution:
  enable: true
  model: dsen2            # "dsen2" | "sr4rs" | "none"
  scale: 4                # 10 m -> 2.5 m
  weights_path: models/dsen2_s2_weights.pth
```

### CLI
Add `--stage superres` between `preprocess` and `shoreline`. Downstream stages must accept the upsampled arrays (same `scene` dict shape; the `array` field just has smaller pixel size + updated geotransform).

### Weights
- DSen2 pretrained weights: download from the authors' GitHub (Lanaras) into `models/` (gitignore the folder).
- SR4RS: CNES published TF2 weights; may require adapter if we stay in PyTorch.

### Tests (`tests/test_superres.py`)
- `test_model_output_shape`: input (H, W, C) → (4H, 4W, C).
- `test_geotransform_updated`: pixel size / 4, upper-left corner unchanged.
- `test_identity_when_disabled`: `enable: false` leaves arrays untouched.

### Evaluation (feeds thesis §8)
- Run the full pilot pipeline twice: with and without superresolution.
- Compare shoreline RMSE vs Merlotto for both runs.
- Produce `data/qa/superres_ablation.md` with the comparison table.
- Save sample visualizations to `data/qa/figures/sr_{scene_id}.png` (side-by-side native vs upsampled crops).

### Acceptance
- Ablation table present, with at least one metric where SR improves (or, if it doesn't, a clean negative result with discussion points for §8).

---

## Dependencies to add to `requirements.txt`

```
pyfes ; python_version < '3.13'   # tide correction, optional
# or fallback: scipy.interpolate (already present) for SHN CSV path
torch>=2.11.0                      # already in file; confirm
# DSen2 weights: not a package — download manually, see docs
```

## Writing artefacts for §8 Resultados

Each of the five tasks must leave **one** artifact in the project ready to be cited in the thesis:
1. Refactor: commit log / migration note in `docs/refactor_english.md`.
2. Multi-index fix: `data/qa/index_parity.md` with per-index scene counts.
3. Tide correction: `data/qa/tide_correction_effect.md` (before/after EPR per zone).
4. Validation: `data/qa/validation.md` completed with all zones × indices.
5. Superresolution: `data/qa/superres_ablation.md`.

These five markdowns + the CSVs + figures feed the Resultados chapter directly.
