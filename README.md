# Análisis espacio-temporal de la línea de costa — Necochea/Quequén

Sistema semiautomático para extraer y analizar la línea de costa a partir de imágenes satelitales multiespectrales (Landsat 5/7/8/9 + Sentinel-2), con corrección mareal, análisis de cambios DSAS-like, super-resolución y validación contra referencias bibliográficas.

**Tesis:** Ing. de Sistemas — UNICEN (Tandil).  
**Alumno:** Emiliano Matías Greco · **Directora:** Paula Tristán.  
**Área de estudio:** Necochea–Quequén (Buenos Aires, AR). AOI en `data/aoi/necochea_coast.geojson`.

---

## Base

Este proyecto **extiende** [CoastSat](https://github.com/kvos/CoastSat) (Vos et al. 2019, UNSW). CoastSat provee descarga vía GEE, preprocesamiento inicial y extracción sub-píxel. Extensiones propias:

1. **Máscara de nubes refinada**: combina QA60 (CoastSat) con heurística espectral propia.
2. **Coregistración sub-píxel**: phase cross-correlation (scikit-image) sobre banda NIR.
3. **Armonización radiométrica**: `src/preprocess/harmonize.py` convierte reflectancia L8/L9 ↔ S2 reutilizando los coeficientes lineales por banda de Roy et al. (2016, Tabla 2) — un paper que caracteriza la continuidad espectral L7↔L8, no L8↔S2. Se reutilizan como aproximación estándar (igual que hace CoastSat/Vos et al.) porque OLI-2 (L9) ≈ OLI (L8) espectralmente y no hay coeficientes L8↔S2 igual de validados; L5/L7 → S2 no tiene coeficientes soportados y la armonización se omite para esos pares (ver `harmonize()`).
4. **Super-resolución**: DSen2 (CNN residual, Lanaras 2018) o bicúbica — 10 m → 2.5 m.
5. **Corrección mareal**: normalización a NMM con tabla SHN o modelo FES2014.
6. **Comparación de índices**: NDWI vs MNDWI vs AWEInsh sobre la misma serie.
7. **Análisis DSAS-like**: transectas agrupadas upstream / pier / downstream con NSM, EPR, LRR, SCE.
8. **Validación independiente** contra Merlotto et al. (2014) e Isla et al. (2009).

---

## Uso rápido

```bash
# Instalar dependencias (ver docs/install.md para detalles completos)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Pipeline completa (piloto: S2 2022-2024, sin super-res ni corrección mareal)
python -m src.run --config config/pipeline_piloto.yaml

# Pipeline completa con corrección mareal activa
python -m src.run --config config/pipeline_piloto.yaml   # (tide.enable: true en YAML)

# Por etapa
python -m src.run --config config/pipeline_piloto.yaml --stage download
python -m src.run --config config/pipeline_piloto.yaml --stage preprocess
python -m src.run --config config/pipeline_piloto.yaml --stage superres   # opcional
python -m src.run --config config/pipeline_piloto.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto.yaml --stage tide        # opcional
python -m src.run --config config/pipeline_piloto.yaml --stage changes
python -m src.run --config config/pipeline_piloto.yaml --stage compare
python -m src.run --config config/pipeline_piloto.yaml --stage validate
python -m src.run --config config/pipeline.yaml        --stage forecast   # §9.7 (requiere erosion_timeseries.csv)

# Verificar sin ejecutar
python -m src.run --config config/pipeline_piloto.yaml --dry-run

# Tests
source .venv/bin/activate && pytest
```

---

## Estructura

```
src/
  config.py          # PipelineConfig: carga y validación del YAML
  run.py             # Orquestador: --stage [download|preprocess|superres|
                     #   shoreline|tide|changes|compare|validate|forecast|all]
  download/          # Wrapper sobre CoastSat / GEE
  preprocess/        # cloud_mask · coregister · harmonize · prepare_scene()
  indices/           # NDWI, MNDWI, AWEInsh
  shoreline/         # threshold · subpixel · smoothing · extract_shoreline()
  superres/          # DSen2 · bicubic · upsample_scene() · upsample_scenes()
  tides/             # SHNCsvModel · FES2014Model · correct_shorelines()
  changes/           # transects · metrics · aggregate · calculate_changes()
  validation/        # reference · compare · report · validate()
  comparison/        # compare_indices(): posición por transecta × índice
  forecast/          # model (OLS + IP 95%) · plot · run_forecast() — §9.7

config/
  pipeline_piloto.yaml   # piloto: S2 · 2022-2024
  pipeline.yaml          # producción: L5/7/8/9 + S2 · 1984-2026

data/
  aoi/                       # necochea_coast.geojson
  external/
    tides_quequen.csv        # predicciones SHN (a descargar, ver install.md)
  raw/                       # output de CoastSat/GEE (no modificar)
  processed/
    preprocessed/            # {stem}_ms.tif · _cloud.tif · _meta.json
    superres/                # ídem, upsampled 4× (si superresolution.enabled)
    shorelines/              # {stem}_{index}.geojson
    shorelines_corrected/    # ídem, corregidas marealmente (si tide.enable)
  results/
    changes.csv              # NSM, EPR, n_obs por transecta
    transects.geojson        # geometrías + métricas
    comparison_*.csv         # comparación NDWI vs MNDWI vs AWEInsh
  qa/
    valid_scenes.csv
    validation.md            # EPR vs. referencias bibliográficas (§8 tesis)
    tide_correction_effect.md  # before/after con corrección mareal (§8)
    superres_ablation.md       # ablación nativo vs. SR (§8)
    index_parity.md            # conteo de escenas por índice (§8)

tests/                   # 97 tests unitarios e integración
docs/
  install.md             # instrucciones de instalación completas
```

---

## Flujo de artefactos

```
data/raw/
  └─[preprocess]──► preprocessed/
                        └─[superres]────► superres/          (opcional)
                        └─[shoreline]──► shorelines/
                                             └─[tide]────► shorelines_corrected/  (opcional)
                                             └─[changes]─► results/changes.csv
                                                           results/transects.geojson
                                             └─[compare]─► results/comparison_*.csv
                                             └─[validate]► qa/validation.md
                                             └─[forecast]► qa/forecast_shoreline.csv
                                                           qa/figuras/fig9_7_forecast.png
```

> **Nota — forecast:** el stage `forecast` consume `qa/erosion_timeseries.csv`,
> que se genera con `scripts/erosion_timeseries.py` (correr después de `changes`).
> Ver `docs/forecast.md`.

Cada etapa lee del output anterior en disco — pueden correrse de forma independiente.

---

## Configuración (`config/pipeline_piloto.yaml`)

| Sección | Parámetros clave |
|---|---|
| `aoi` | `geojson`, `working_crs`, `output_crs` |
| `period` | `start`, `end` |
| `sensors` | `resolution_m`, `max_cloud_pct` |
| `preprocess` | `coregistration`, `inter_sensor_harmonization` |
| `superresolution` | `enabled`, `model` (`dsen2`\|`bicubic`\|`none`), `factor` |
| `indices` | `compute: [ndwi, mndwi, aweinsh]`, `primary` |
| `extraction` | `smoothing_m`, `min_length_m` |
| `transects` | `spacing_m`, `length_m`, `groups: [{name, range_km}]` |
| `tide` | `enable`, `source` (`shn_csv`\|`fes2014`), `beach_slope`, `reference_level_m` |
| `changes` | `metrics: [NSM, EPR, LRR, SCE]` |
| `validation` | `bibliographic_references` |

### Activar corrección mareal

```yaml
tide:
  enable: true
  source: shn_csv
  csv_path: data/external/tides_quequen.csv
  beach_slope: 0.025        # playa arenosa Necochea
  reference_level_m: 0.0    # NMM
  seaward_side: left        # norte (camino W→E a lo largo de la costa)
```

Ver `docs/install.md §4` para instrucciones de descarga del CSV del SHN.

### Activar super-resolución

```yaml
superresolution:
  enabled: true
  model: dsen2              # o "bicubic" si no hay pesos entrenados
  factor: 4
  weights_path: models/dsen2_s2_weights.pth
```

Ver `docs/install.md §5` para descarga de pesos DSen2.

---

## Validación para la tesis (§8 Resultados)

### Ejecutar la ablación super-resolución

```bash
# Corrida 1 — sin SR (baseline nativo 10 m)
# superresolution.enabled: false en YAML
python -m src.run --config config/pipeline_piloto.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto.yaml --stage changes
python -m src.run --config config/pipeline_piloto.yaml --stage validate
# Anotar RMSE en data/qa/superres_ablation.md — columna "sin SR"

# Corrida 2 — con SR bicúbico (2.5 m)
# superresolution.enabled: true, model: bicubic
python -m src.run --config config/pipeline_piloto.yaml --stage superres
python -m src.run --config config/pipeline_piloto.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto.yaml --stage changes
python -m src.run --config config/pipeline_piloto.yaml --stage validate
# Anotar RMSE en data/qa/superres_ablation.md — columna "SR bicúbico"
```

### Ejecutar la validación mareal

```bash
# Corrida sin corrección
# tide.enable: false
python -m src.run --config config/pipeline_piloto.yaml --stage changes
python -m src.run --config config/pipeline_piloto.yaml --stage validate
# Anotar en data/qa/tide_correction_effect.md — fila "sin corrección"

# Corrida con corrección
# tide.enable: true
python -m src.run --config config/pipeline_piloto.yaml --stage tide
python -m src.run --config config/pipeline_piloto.yaml --stage changes
python -m src.run --config config/pipeline_piloto.yaml --stage validate
# Anotar en data/qa/tide_correction_effect.md — fila "con corrección"
```

### Verificar las 3 zonas en validation.md

```bash
grep -E "upstream_pier|pier|downstream_pier" data/qa/validation.md
```

Debe haber al menos una fila por zona × índice (9 filas mínimo).

---

## Resultados del piloto (S2 · 2022-2024)

| Métrica | Valor |
|---|---|
| Escenas descargadas | 338 |
| Escenas válidas (cc ≤ 15 %) | 234 (69 %) |
| Período cubierto | 2022-01-05 → 2024-12-20 |
| Transectas generadas | ~84 (baseline union ~4.2 km) |
| EPR medio upstream_pier | pendiente re-corrida |
| RMSE vs Merlotto 2014 | pendiente re-corrida |

> **Nota**: los resultados anteriores (16 transectas, RMSE 14.8 m/yr) correspondían a un bug en la selección del baseline. El fix en `src/changes/__init__.py` usa la unión de todas las líneas de costa para construir el baseline, generando transectas en las 3 zonas. Re-correr `--stage changes` y `--stage validate` para actualizar.

---

## Estado del desarrollo

- [x] Módulos implementados: `download` · `preprocess` · `indices` · `shoreline` · `superres` · `tides` · `changes` · `validation` · `comparison`
- [x] Pipeline end-to-end con 8 stages (`src/run.py`)
- [x] Corrección de identifiers ES→EN (Phase 2 Task 1)
- [x] Fix generación multi-índice AWEInsh/MNDWI (Phase 2 Task 2)
- [x] Módulo de corrección mareal — `src/tides/` (Phase 2 Task 3)
- [x] Validación 3 zonas: upstream_pier · pier · downstream_pier (Phase 2 Task 4)
- [x] Super-resolución DSen2 + ablación (Phase 2 Task 5)
- [x] 97 tests unitarios e integración
- [ ] Descargar CSV mareas SHN y pesos DSen2 → actualizar tablas en `data/qa/`
- [ ] Re-correr pipeline completa con baseline corregido → actualizar resultados en README
- [ ] Corrida producción `pipeline.yaml` (L5/7/8/9 + S2 · 1984-2026)
- [ ] Comparación tri-índice con Landsat (AWEInsh)

---

## Tests

```bash
source .venv/bin/activate

pytest                            # 97 tests (suite completa)
pytest tests/test_tides.py -v    # corrección mareal (16 tests)
pytest tests/test_superres.py -v # super-resolución (8 tests)
pytest tests/test_changes.py -v  # transectas y métricas (14 tests)
pytest tests/test_validation.py -v
```

---

## Referencias

- Vos et al. 2019 — CoastSat: A Google Earth Engine-enabled Python toolkit. *Environmental Modelling & Software*, 122.
- Roy et al. 2016 — Characterization of Landsat-7 to Landsat-8 reflective wavelength. *Remote Sensing of Environment*, 185.
- Lanaras et al. 2018 — Super-Resolution of Sentinel-2 Images. *ECCV*.
- Merlotto et al. 2014 — Erosion and accretion on the beaches of Necochea and Quequén. *J. Coastal Research*, 30(2).
- Isla et al. 2009 — Variabilidad de playas de la provincia de Buenos Aires. *LAJSBA*, 16(1).
- Pardo-Pascual et al. 2012 — Automatic extraction of shorelines from Landsat TM. *Remote Sensing of Environment*, 123.
