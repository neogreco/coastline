# Phase 3 v2 — Migración a CoastSat como base

Reemplaza `plan_phase3.md`. La motivación es estructural: hoy CoastSat se usa **solo** en `src/download/gee.py`; todo el resto (preprocess, shoreline, transects, tides) son reimplementaciones desde cero. Esto suma deuda técnica, debilita el aporte académico y nos obliga a debuggear cosas que CoastSat ya tiene resueltas y citadas.

**Pivote:** delegar en CoastSat las piezas estándar y mantener custom solo lo que es nuestro aporte real.

---

## Estado actual verificado (2026-04-25)

Lo que ya está hecho de Phase 3 v1 (no re-trabajar):

- ✓ `data/aoi/baseline.geojson` digitalizada (Phase 3 v1 item 1).
- ✓ `tests/test_changes_smoke.py` existe (Phase 3 v1 item 2 — diagnóstico de regresión iniciado).
- ✓ `transects.seaward_side: right` corregido en YAML.
- ✓ AWEInsh: 1 escena generada (parcial — falta re-download masivo con B12).
- ✗ `data/external/tides_quequen.csv` no existe (Phase 3 v1 item 4 pendiente).
- ✗ `models/dsen2_s2_weights.pth` no existe (Phase 3 v1 item 5 pendiente).
- ⚠ `tide.seaward_side: left` ≠ `transects.seaward_side: right` — inconsistencia de convención que hay que reconciliar al migrar.

---

## Mapa de migración: custom → CoastSat

| Módulo actual | Acción | Reemplazo |
|---|---|---|
| `src/download/gee.py` | **Mantener** (ya usa `SDS_download.retrieve_images`) | — |
| `src/preprocess/` | **Reemplazar** | `coastsat.SDS_preprocess.preprocess_single` |
| `src/shoreline/extract.py` | **Reemplazar (núcleo)** | `coastsat.SDS_shoreline.extract_shorelines` |
| `src/shoreline/threshold.py` | **Mantener como monkey-patch** | inyectar NDWI/MNDWI/AWEInsh en CoastSat (CoastSat solo usa MNDWI por defecto) |
| `src/shoreline/subpixel.py` | **Eliminar** | CoastSat ya hace marching squares sub-píxel |
| `src/shoreline/smoothing.py` | **Eliminar** | parámetros de CoastSat (`min_length_sl`) |
| `src/changes/transects.py` | **Reemplazar** | `coastsat.SDS_transects.compute_intersection` |
| `src/changes/metrics.py` | **Mantener** | NSM/EPR/LRR son post-proceso, no los hace CoastSat |
| `src/changes/aggregate.py` | **Mantener** | agregación por zona pier (custom) |
| `src/tides/model.py` | **Reemplazar** | `coastsat.SDS_tides` (FES2014) o loader de SHN CSV adaptado a la firma de CoastSat |
| `src/tides/correction.py` | **Reemplazar** | `coastsat.SDS_slope.tidal_correction` con `beach_slope` |
| `src/superres/` | **Mantener** | preprocesador propio (NO existe en CoastSat — aporte real) |
| `src/indices/spectral.py` | **Mantener** | usado por superres y por el monkey-patch |
| `src/validation/` | **Mantener** | comparación con Merlotto/Isla — específico de la tesis |
| `src/comparison/` | **Mantener** | multi-índice — específico |

**Resultado:** se elimina ~40% del código custom, se gana algoritmos validados (Vos et al. 2019 cita > 200), y el aporte académico queda **más fuerte**: 4 contribuciones específicas (super-res, multi-índice, zona-muelle, validación bibliográfica) sobre una base estándar.

---

## Orden de ejecución

### 1. Wrapper de CoastSat para preprocess + shoreline (1.5 días)

Crear `src/coastsat_adapter/` con:

- `adapter.py` — convierte `PipelineConfig` (YAML) → `inputs` dict que CoastSat espera (`sitename`, `polygon`, `dates`, `sat_list`, `filepath`).
- `shoreline_multi_index.py` — wrapper que llama `SDS_shoreline.extract_shorelines` 3 veces, monkey-patchando el cálculo del índice antes de cada llamada (NDWI, MNDWI, AWEInsh).
- `tests/test_coastsat_adapter.py` — verifica que un YAML produce inputs válidos para CoastSat y que el monkey-patch del índice efectivamente cambia el resultado.

**Borrar tras validar:** `src/preprocess/`, `src/shoreline/extract.py`, `src/shoreline/subpixel.py`, `src/shoreline/smoothing.py`. Mantener `src/shoreline/threshold.py` solo si CoastSat no expone Otsu directamente (verificar).

**Acceptance:** `python -m src.run --stage shoreline` corre vía CoastSat, genera GeoJSONs en `data/processed/shorelines/` con los 3 índices con paridad de conteo (±5%). AWEInsh ya no es 1 sino ~230.

### 2. Wrapper de transects + reconciliación de convención (0.5 día)

- `src/coastsat_adapter/transects.py` — carga `data/aoi/baseline.geojson`, genera transectas perpendiculares con `SDS_transects.create_transect`, agrega columna `group` (upstream/pier/downstream) según `range_km` del YAML.
- Llama `SDS_transects.compute_intersection(shorelines, transects, settings)` para distancias signadas.
- **Reconciliar `seaward_side`:** CoastSat infiere desde la geometría de la transecta (no es config); eliminar las dos keys del YAML (`transects.seaward_side`, `tide.seaward_side`) y documentar en el README que la convención de signo viene del orden de vértices de la transecta.

**Borrar tras validar:** `src/changes/transects.py`. Mantener `src/changes/metrics.py` (NSM/EPR/LRR/SCE) y `src/changes/aggregate.py`.

**Acceptance:** `data/results/transects.geojson` cubre las 3 zonas; smoke test (`test_changes_smoke.py`) pasa con dos líneas paralelas separadas 10 m → EPR ≈ −10 m/yr (signo correcto).

### 3. Wrapper de tides usando SHN CSV (1 día, parte manual)

- Descargar predicción SHN Quequén 2022–2024 → `data/external/tides_quequen.csv` (manual, 30 min, https://www.hidro.gov.ar).
- `src/coastsat_adapter/tides.py` — adaptador que lee SHN CSV y produce el formato que `SDS_slope.tidal_correction` espera (timestamps UTC + height_m).
- Aplica corrección con `beach_slope` del YAML (0.025 default).
- **Borrar:** `src/tides/correction.py`, `src/tides/model.py`. Mantener firmas de tests reapuntadas al wrapper.

**Acceptance:** `data/qa/tide_correction_effect.md` con tabla antes/después por zona × índice. RMSE puede o no bajar — resultado publicable en cualquier caso.

### 4. Ablación de super-resolución (1 día)

- Descargar pesos DSen2 → `models/dsen2_s2_weights.pth` (gitignored).
- Correr 3 configs: native (sin SR), bicúbico (control), DSen2.
- Comparar shoreline RMSE vs Merlotto en `data/qa/superres_ablation.md`.
- **No tocar `src/superres/`** — es nuestro aporte, va sobre CoastSat aguas arriba (preprocesa la imagen antes de pasarla al wrapper).

**Acceptance:** tabla de ablación poblada; statement claro sobre si DSen2 mejora, iguala o empeora.

### 5. Análisis de sesgo AWEInsh — sistemático vs zonal (0.5 día)

**Motivación:** AWEInsh tiende a dar RMSE alto frente a NDWI/MNDWI porque es más agresivo en agua turbia y detecta más el frente de saturación. El interés científico es saber si ese sesgo es **uniforme** (offset constante → corregible) o **zona-dependiente** (proxy de pluma turbia ligada al muelle → resultado de fondo). Cualquiera de los dos outcomes es publicable.

**Procedimiento:**
1. Pre-requisito: items 1–3 hechos (AWEInsh con paridad).
2. Por transecta × fecha: calcular `Δ = posición_AWEInsh − posición_NDWI` (NDWI como referencia).
3. Agregar por zona (upstream_pier / pier / downstream_pier): media, desvío, IQR.
4. Test estadístico: Kruskal-Wallis sobre Δ entre las 3 zonas (H0: misma distribución).
5. Plots: boxplot de Δ por zona + scatter Δ vs distancia al muelle (km de baseline) con línea de tendencia.
6. Persistir en `data/qa/aweinsh_bias.md` con: tabla de estadísticas, p-value KW, interpretación en 1 párrafo.

**Test:** `tests/test_index_bias.py::test_compute_signed_offset` — sintético con offset conocido de 5 m → recupera 5±0.1.

**Acceptance:** markdown poblado + figuras `data/qa/figuras/aweinsh_bias_boxplot.png` y `aweinsh_bias_scatter.png`. Statement explícito: "el sesgo de AWEInsh resultó {sistemático con offset = X m | zona-dependiente con gradiente Y m/km hacia el muelle}".

### 6. Limpieza y documentación (0.5 día)

- Borrar módulos marcados.
- Actualizar `docs/install.md` con nueva dependencia explícita de CoastSat.
- Actualizar diagrama de arquitectura: "CoastSat (download + preprocess + shoreline + transects + tides) ← wrappers ← `PipelineConfig` (YAML) + custom (super-res, multi-índice, zona-muelle, validación)".
- Tests verdes: `pytest -q`.

---

## Criterios de salida Phase 3 v2

- 3 zonas pobladas en transects, changes, validation.
- EPR con signo correcto (−3 a −20 m/yr) y magnitud plausible.
- 3 índices con paridad (±5% de escenas).
- `tide_correction_effect.md` y `superres_ablation.md` con números reales.
- `pytest -q` verde.
- Código custom reducido en ≥30% (eliminados: preprocess/, shoreline/extract+subpixel+smoothing, changes/transects, tides/correction+model).
- README/diagrama refleja la nueva arquitectura "extensión de CoastSat".

---

## Costo estimado

| Item | Días |
|---|---|
| 1. Wrapper preprocess+shoreline | 1.5 |
| 2. Wrapper transects + convención | 0.5 |
| 3. Wrapper tides + SHN CSV | 1.0 |
| 4. Ablación super-res | 1.0 |
| 5. Análisis sesgo AWEInsh | 0.5 |
| 6. Limpieza + docs | 0.5 |
| **Total** | **5.0 días** |

vs Phase 3 v1 (3–4 días) → **+1.5 días** de costo, pero deuda técnica resuelta + aporte académico más defendible + análisis multi-índice con interpretación física, no solo descriptivo.

---

## Por qué este pivote fortalece la tesis

§3 (Estado del arte) ahora puede decir literalmente: "Esta tesis extiende CoastSat (Vos et al. 2019) con cuatro contribuciones: (i) super-resolución espacial previa a la extracción, (ii) extracción multi-índice paralela con análisis de paridad, (iii) agregación por zona-muelle para análisis de impacto de obra costera, (iv) validación cruzada contra fuentes bibliográficas independientes."

Es un claim verificable, citable, y deja la puerta abierta para PRs upstream (ver `OPEN_SOURCE_PLAN.md`).
