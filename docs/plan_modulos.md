# Plan de desarrollo de módulos — handoff a Claude Code / VSCode

Contexto: el piloto (`config/pipeline_piloto.yaml`) ya descargó imágenes Sentinel-2 para Necochea (2022-01-01 → 2024-01-01). Falta verificar el filtro de nubes y avanzar con `preprocess`, `shoreline` y `changes`.

Orden recomendado: **0 → 1 → 2 → 3 → 4**. No saltear el paso 0.

---

## 0. Verificación del filtro de nubes (1 día)

**Objetivo**: confirmar que `max_cloud_pct: 15` en el piloto dejó afuera las escenas con cobertura alta y que las que quedaron son utilizables.

**Tareas**:
- Leer `data/raw/necochea/S2/meta/*.txt` (CoastSat genera un metadata por escena con `cloud_cover`).
- Script rápido `scripts/audit_clouds.py`:
  - Carga metadata de todas las escenas descargadas.
  - Reporta: total descargadas, media/máximo de `cloud_cover`, escenas por mes.
  - Detecta gaps temporales (meses sin escenas).
  - Genera plot `cloud_cover` vs fecha → `data/qa/cloud_cover.png`.
- Criterio de aceptación: ≥ 1 escena por mes en ≥ 80% de los meses; ninguna con `cloud_cover > 15%`.

**Si falla**: ajustar `max_cloud_pct` o revisar máscara de nubes de CoastSat (problema conocido con S2 sobre agua).

---

## 1. Módulo `src/preprocess` (3-5 días)

**Objetivo**: dejar cada escena lista para extracción (máscara de nubes limpia, coregistrada, armonizada entre sensores).

**Archivos**:
- `src/preprocess/cloud_mask.py` — refina máscara de CoastSat (QA60 para S2, CFMask para Landsat).
- `src/preprocess/coregister.py` — coregistración sub-píxel contra imagen de referencia (usar `arosics` o `scikit-image.registration.phase_cross_correlation`).
- `src/preprocess/harmonize.py` — armonización radiométrica inter-sensor (L8 ↔ S2) mediante coeficientes de Roy et al. 2016. **Solo si el pipeline completo usa ambos sensores**; el piloto lo omite (`inter_sensor_harmonization: false`).
- `src/preprocess/__init__.py` — función `prepare(scene) → ready_scene`.

**Firma sugerida**:
```python
def prepare_scene(img_path: Path, cfg: PipelineConfig) -> dict:
    """Returns dict with {array, cloud_mask, initial_water_mask, metadata}."""
```

**Tests** (`tests/test_preprocess.py`):
- `test_cloud_mask_preserves_water`: sobre una escena con nubes conocidas, verificar que no enmascara agua costera.
- `test_coregistration_synthetic_shift`: aplicar shift de 2 píxeles y verificar que lo detecta con error < 0.5 px.
- `test_harmonize_identity`: L8 → L8 debe ser identidad.

---

## 2. Módulo `src/shoreline` (5-7 días) — **núcleo de la tesis**

**Objetivo**: extraer la línea de costa sub-píxel desde un índice espectral.

**Archivos**:
- `src/shoreline/threshold.py` — Otsu adaptativo sobre histograma del índice.
- `src/shoreline/subpixel.py` — extracción sub-píxel tipo Pardo-Pascual (MDF, Marching squares interpolado).
- `src/shoreline/smoothing.py` — suavizado morfológico + `min_length_m` del YAML.
- `src/shoreline/extract.py` — orquestador: `extract(ready_scene, index) → LineString`.

**Firma sugerida**:
```python
def extract_shoreline(
    scene: dict,
    index: str,  # "ndwi" | "mndwi" | "aweinsh"
    cfg: PipelineConfig,
) -> gpd.GeoSeries:
    """Returns geometry (EPSG:32721) of the shoreline."""
```

**Orden interno**:
1. Calcular índice (reusar `src/indices/spectral.py`).
2. Enmascarar nubes + pixeles fuera de buffer costero.
3. Otsu → umbral `t`.
4. Extraer contorno sub-píxel en `t` (marching squares).
5. Suavizar (Savitzky-Golay sobre vértices) + filtrar por longitud.
6. Reproyectar a `output_crs`.

**Tests** (`tests/test_shoreline.py`):
- `test_otsu_bimodal_synthetic`: histograma bimodal conocido → umbral esperado.
- `test_subpixel_precision`: línea recta sintética con ruido → error < 0.5 píxel.
- `test_extract_integration`: una escena del piloto → LineString no vacía, longitud ≥ AOI coast length × 0.8.

**Comparación multi-índice**: generar `data/processed/shorelines/{date}_{index}.geojson` para NDWI, MNDWI y AWEInsh. Esto alimenta el aporte (iii) de la tesis.

---

## 3. Módulo `src/changes` (3-4 días)

**Objetivo**: métricas DSAS-like sobre la serie temporal de líneas.

**Archivos**:
- `src/changes/transects.py` — generar transectas perpendiculares según `transects:` del YAML, agrupadas upstream/pier/downstream.
- `src/changes/metrics.py` — NSM, EPR, LRR, SCE por transecta.
- `src/changes/aggregate.py` — agregados por grupo (muelle) + exports CSV/GeoJSON.

**Firma sugerida**:
```python
def calculate_changes(
    shorelines: list[gpd.GeoSeries],  # sorted by date
    cfg: PipelineConfig,
) -> pd.DataFrame:
    """DataFrame with columns: transect_id, group, start_date, end_date, NSM, EPR, LRR, SCE."""
```

**Tests**: EPR con dos líneas a distancia conocida → valor exacto; LRR sobre serie sintética lineal → pendiente exacta.

---

## 4. Módulo `src/validation` (2-3 días)

- `src/validation/reference.py` — carga de valores de Merlotto et al. 2014 / Isla et al. 2009 como dict `{zone: reported_rate}`.
- `src/validation/compare.py` — RMSE + distancia media entre nuestras EPR y las reportadas.
- `src/validation/report.py` — tabla markdown `data/qa/validation.md`.

---

## Estructura de salida esperada

```
data/
├── raw/                    # CoastSat output (no tocar)
├── qa/
│   ├── cloud_cover.png
│   └── validation.md
├── processed/
│   ├── preprocessed/{date}.tif
│   ├── shorelines/{date}_{index}.geojson
│   └── transects.geojson
└── results/
    ├── changes.csv
    └── figures/
```

## Convenciones

- Todos los módulos reciben `PipelineConfig` (no hardcodear).
- Logging con `logging` (no `print`), nivel `INFO` por defecto.
- Cada módulo expone 1 función pública de alto nivel + internas como `_foo`.
- Type hints obligatorios.
- Tests unitarios por módulo; test de integración por etapa al final.

## Orquestación

Extender `src/run.py` con etapas: `--stage [download|preprocess|shoreline|changes|validation|all]`.
Cada etapa lee del output de la anterior (artefactos en disco, no en memoria).

## Antes de empezar cada módulo

1. Reactivar venv y `pip install -r requirements.txt` si faltan libs (`arosics`, por ej.).
2. Correr `pytest` — todo verde antes de tocar nada.
3. Crear rama `feat/<modulo>` (si usás git).

## Output para la tesis

- §8 Resultados se alimenta de `data/results/` + `data/qa/validation.md`.
- Guardar figuras en `/mnt/Documents--Tesis/figuras/` con nombres `fig_<section>_<topic>.png`.
