# Análisis espacio-temporal de la línea de costa — Necochea/Quequén

Sistema semiautomático para extraer y comparar la línea de costa a partir de imágenes satelitales multiespectrales (Landsat 5/7/8/9 + Sentinel-2), con análisis de cambios DSAS-like y validación contra referencias bibliográficas.

**Tesis:** Ing. de Sistemas — UNICEN (Tandil).  
**Alumno:** Emiliano Matías Greco · **Directora:** Paula Tristán.  
**Área de estudio:** Necochea–Quequén (Buenos Aires, AR). AOI en `data/aoi/necochea_coast.geojson`.

---

## Base

Este proyecto **extiende** [CoastSat](https://github.com/kvos/CoastSat) (Vos et al. 2019, UNSW). CoastSat provee descarga vía GEE, preprocesamiento inicial y extracción sub-píxel. Nuestras extensiones:

1. **Máscara de nubes refinada**: combina QA60 (CoastSat) con heurística espectral propia.
2. **Coregistración sub-píxel**: phase cross-correlation (scikit-image) sobre banda NIR.
3. **Armonización radiométrica**: coeficientes Roy et al. 2016 para L8/L9 ↔ S2.
4. **Comparación de índices**: NDWI vs MNDWI vs AWEInsh sobre la misma serie.
5. **Análisis del muelle**: transectas agrupadas upstream / muelle / downstream para cuantificar acreción/erosión diferencial.
6. **Validación independiente** contra Merlotto et al. (2014) e Isla et al. (2009).

---

## Uso rápido

```bash
# 1. Instalar dependencias
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Correr la pipeline completa (piloto: S2 2022-2024)
python -m src.run --config config/pipeline_piloto.yaml

# 3. Correr por etapa
python -m src.run --config config/pipeline_piloto.yaml --stage preprocess
python -m src.run --config config/pipeline_piloto.yaml --stage shoreline
python -m src.run --config config/pipeline_piloto.yaml --stage changes
python -m src.run --config config/pipeline_piloto.yaml --stage validate

# 4. Verificar sin ejecutar
python -m src.run --config config/pipeline_piloto.yaml --dry-run

# 5. Generar figuras (después de completar la pipeline)
python scripts/plot_results.py

# 6. Tests
pytest
```

---

## Estructura

```
src/
  config.py          # PipelineConfig: carga y validación del YAML
  run.py             # Orquestador: --stage [download|preprocess|shoreline|changes|validate|all]
  download/          # Wrapper sobre CoastSat / GEE
  preprocess/        # cloud_mask · coregister · harmonize · prepare_scene()
  indices/           # NDWI, MNDWI, AWEInsh
  shoreline/         # threshold · subpixel · smoothing · extract_shoreline()
  changes/           # transects · metrics · aggregate · calculate_changes()
  validation/        # reference · compare · report · validate()

config/
  pipeline_piloto.yaml   # piloto: S2 · 2022-2024 · 234 escenas válidas
  pipeline.yaml          # producción: L5/7/8/9 + S2 · 1984-2026

scripts/
  audit_clouds.py        # QA del filtro de nubes
  plot_results.py        # Genera las 4 figuras de §8 de la tesis
  visualize_scenes.py

tests/                   # 64 tests unitarios e integración

data/
  aoi/                   # necochea_coast.geojson
  raw/                   # output de CoastSat (no modificar)
  processed/
    preprocessed/        # {date}_ms.tif · _cloud.tif · _meta.json
    shorelines/          # {date}_{index}.geojson
  results/
    changes.csv          # NSM, EPR por transecta
    transects.geojson    # geometrías + métricas
  qa/
    valid_scenes.csv
    validation.md        # comparación EPR vs. bibliografía
    figuras/             # fig_8_*.png
```

---

## Pipeline de artefactos

```
data/raw/          →[preprocess]→  data/processed/preprocessed/
                   →[shoreline] →  data/processed/shorelines/
                   →[changes]   →  data/results/changes.csv
                                   data/results/transects.geojson
                   →[validate]  →  data/qa/validation.md
                   →[plot]      →  data/qa/figuras/fig_8_*.png
```

Cada etapa lee del output anterior en disco — pueden correrse de forma independiente.

---

## Configuración

Los parámetros principales en `config/pipeline_piloto.yaml`:

| Sección | Parámetros clave |
|---|---|
| `aoi` | `geojson`, `working_crs`, `output_crs` |
| `period` | `start`, `end` |
| `sensors` | `resolution_m`, `max_cloud_pct` |
| `preprocess` | `coregistration`, `inter_sensor_harmonization` |
| `indices` | `calcular: [ndwi, mndwi, aweinsh]`, `principal` |
| `extraction` | `smoothing_m`, `min_length_m` |
| `transects` | `spacing_m`, `length_m`, `groups: [{name, range_km}]` |
| `changes` | `metrics: [NSM, EPR, LRR, SCE]` |
| `validation` | `bibliographic_references` |

---

## Estado actual (piloto)

- [x] Descarga S2 2022-2024 vía CoastSat/GEE — 338 escenas descargadas
- [x] Filtro de nubes — 234 válidas (69 %), umbral 15 %
- [x] Coregistración sub-píxel sobre NIR
- [x] Extracción de línea de costa MNDWI + Otsu + marching squares
- [x] 234 líneas de costa GeoJSON en `data/processed/shorelines/`
- [x] NSM / EPR por transecta en `data/results/changes.csv`
- [x] Validación vs. Merlotto et al. 2014 en `data/qa/validation.md`
- [x] Figuras §8 en `data/qa/figuras/`
- [ ] Corrida masiva pipeline.yaml (L5/7/8/9 + S2 · 1984-2026)
- [ ] Comparación multi-índice (NDWI vs MNDWI vs AWEInsh)
- [ ] Super-resolución S2 (DSen2)
- [ ] Análisis efecto muelle con serie completa

---

## Tests

```bash
pytest                  # 64 tests
pytest tests/test_preprocess.py
pytest tests/test_shoreline.py
pytest tests/test_changes.py
pytest tests/test_validation.py
```

## Referencias

- Vos et al. 2019 — CoastSat: A Google Earth Engine-enabled Python toolkit. *Environmental Modelling & Software*, 122.
- Roy et al. 2016 — Characterization of Landsat-7 to Landsat-8 reflective wavelength. *Remote Sensing of Environment*, 185.
- Merlotto et al. 2014 — Erosion and accretion on the beaches of Necochea and Quequén. *J. Coastal Research*, 30(2).
- Isla et al. 2009 — Variabilidad de playas de la provincia de Buenos Aires. *LAJSBA*, 16(1).
- Pardo-Pascual et al. 2012 — Automatic extraction of shorelines from Landsat TM. *Remote Sensing of Environment*, 123.
