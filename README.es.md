# coastline — Extracción multisensor y análisis de cambios de la línea de costa

[![Tests](https://github.com/neogreco/coastline/actions/workflows/tests.yml/badge.svg)](https://github.com/neogreco/coastline/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](.python-version)

*[Read in English](README.md)*

Pipeline semiautomático que extrae la línea de costa a partir de imágenes satelitales multiespectrales (Landsat 5/7/8/9 + Sentinel-2) y mide cómo cambia en el tiempo. Extiende [CoastSat](https://github.com/kvos/CoastSat) (Vos et al. 2019) con mejoras en la máscara de nubes, comparación de índices, corrección mareal, super-resolución opcional, métricas de cambio tipo DSAS y un pronóstico por tendencia lineal.

Se desarrolló para una tesis de Ingeniería de Sistemas en la UNICEN (Tandil, Argentina) sobre la costa de Necochea–Quequén (provincia de Buenos Aires). El área de estudio es configurable, así que puede reutilizarse en otras costas.

## Funcionalidades

- **Descarga** vía Google Earth Engine (a través de CoastSat): Landsat Collection 2 + Sentinel-2 SR Harmonized.
- **Máscara de nubes**: bandas QA combinadas con una heurística espectral; detección automática del formato bitmask de Landsat C2.
- **Adaptador por sensor**: escala radiométrica y orden de bandas por sensor, para que los umbrales funcionen igual en Landsat y Sentinel-2.
- **Corregistración subpíxel** (correlación de fase) y armonización L8/L9 ↔ S2.
- **Índices de agua**: NDWI, MNDWI y AWEInsh sobre la misma serie, para compararlos.
- **Super-resolución opcional**: bicúbica, DSen2 o CARN (10 m → 2,5 m).
- **Corrección mareal** con una tabla de mareas en CSV o el modelo FES2014.
- **Métricas de cambio** por transecta y zona: NSM, EPR, LRR, SCE.
- **Validación** contra tasas publicadas y **pronóstico OLS** con intervalos de predicción del 95 %.

## Inicio rápido

Requisitos: Python 3.12, GDAL y una cuenta de Google Earth Engine. Instrucciones completas en [docs/install.md](docs/install.md).

```bash
git clone --recurse-submodules https://github.com/neogreco/coastline.git
cd coastline
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Earth Engine
earthengine authenticate
export GEE_PROJECT=tu-proyecto-gcp

# Ver el plan sin ejecutar nada
python -m src.run --config config/pipeline_piloto.yaml --dry-run

# Correr todas las etapas, o una por vez
python -m src.run --config config/pipeline_piloto.yaml
python -m src.run --config config/pipeline_piloto.yaml --stage shoreline
```

Etapas, en orden: `download → preprocess → superres (opcional) → shoreline → tide (opcional) → changes → compare → validate → forecast`. Cada etapa lee de disco la salida de la anterior, así que se pueden volver a correr por separado.

## Configuración

Cada corrida se define con un YAML en `config/`:

| Archivo | Uso |
|---|---|
| `pipeline.yaml` | Corrida completa: Landsat 5/7/8/9 + Sentinel-2, 1984–2026 |
| `pipeline_piloto.yaml` | Piloto: solo Sentinel-2, muestreo mensual |
| `pipeline_piloto_sr_*.yaml` | Ablaciones de super-resolución |
| `pipeline_piloto_cliffs.yaml` | Variante para costa de acantilados |

Para usar otra costa, copiá `pipeline_piloto.yaml`, apuntá `aoi.geojson` a tu área de interés y ajustá `period`, `transects` y `tide`. Las secciones principales son `aoi`, `period`, `sensors`, `preprocess`, `superresolution`, `indices`, `extraction`, `transects`, `tide`, `changes` y `validation`.

> El código usa la clave `pier` para la estructura portuaria de Quequén, que en realidad son **escolleras**. Se mantiene por compatibilidad.

## Estructura del repositorio

```
src/          módulos del pipeline (download, preprocess, indices, shoreline,
              superres, tides, changes, comparison, validation, forecast) + run.py
config/       configuraciones YAML
scripts/      scripts de análisis y figuras usados en la tesis
tests/        suite de pytest
data/         AOIs, tabla de mareas y resultados publicados de la corrida completa (ver data/README.md)
models/       pesos entrenados de super-resolución (DSen2, CARN)
docs/         guía de instalación y notas de desarrollo
external/     CoastSat como submódulo de git
```

## Resultados de la corrida de la tesis

La corrida completa evaluó 512 escenas y conservó 312 válidas entre el 13/01/1986 y el 24/03/2026 (S2 103, L5 81, L7 77, L8 38, L9 13). Las salidas están en `data/full/qa/`. Las imágenes crudas no se versionan; se vuelven a bajar con la etapa `download`.

## Tests

```bash
pytest
```

## Contribuir

Son bienvenidos reportes de errores, nuevas áreas de estudio, sensores, índices o documentación. Leé [CONTRIBUTING.es.md](CONTRIBUTING.es.md) para empezar. A quienes contribuyen de forma regular se los invita a sumarse como colaboradores.

## Cómo citar

Si usás este software, citalo con [CITATION.cff](CITATION.cff) (GitHub muestra el botón *Cite this repository*) y citá también CoastSat:

> Vos K., Splinter K.D., Harley M.D., Simmons J.A., Turner I.L. (2019). CoastSat: A Google Earth Engine-enabled Python toolkit to extract shorelines from publicly available satellite imagery. *Environmental Modelling & Software*, 122, 104528. https://doi.org/10.1016/j.envsoft.2019.104528

## Autores

Emiliano Matías Greco ([@neogreco](https://github.com/neogreco)), dirigido por Paula Tristán (UNICEN). Ver [CONTRIBUTORS.md](CONTRIBUTORS.md).

## Licencia

[MIT](LICENSE). CoastSat, incluido como submódulo, se distribuye bajo su propia licencia (GPL-3.0). La tabla de mareas de `data/external/` proviene del Servicio de Hidrografía Naval (SHN); ver [data/README.md](data/README.md).
