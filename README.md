# coastline — Multi-sensor shoreline extraction and change analysis

[![Tests](https://github.com/neogreco/coastline/actions/workflows/tests.yml/badge.svg)](https://github.com/neogreco/coastline/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](.python-version)

*[Leer en español](README.es.md)*

Semi-automatic pipeline that extracts shorelines from multispectral satellite imagery (Landsat 5/7/8/9 + Sentinel-2) and measures how they change over time. It extends [CoastSat](https://github.com/kvos/CoastSat) (Vos et al. 2019) with cloud-mask refinements, multi-index comparison, tidal correction, optional super-resolution, DSAS-like change metrics and a linear-trend forecast.

It was developed for a Systems Engineering thesis at UNICEN (Tandil, Argentina) on the Necochea–Quequén coast (Buenos Aires province). The study area is configurable, so it can be reused on other coasts.

## Features

- **Download** via Google Earth Engine (through CoastSat), Landsat Collection 2 + Sentinel-2 SR Harmonized.
- **Cloud masking**: QA bands combined with a spectral heuristic; auto-detection of the Landsat C2 bitmask format.
- **Sensor adapter**: per-sensor radiometric scale and band layout, so thresholds work across Landsat and Sentinel-2.
- **Sub-pixel co-registration** (phase cross-correlation) and L8/L9 ↔ S2 harmonization.
- **Water indices**: NDWI, MNDWI and AWEInsh computed on the same series for comparison.
- **Optional super-resolution**: bicubic, DSen2 or CARN (10 m → 2.5 m).
- **Tidal correction** from a tide-table CSV or the FES2014 model.
- **Change metrics** per transect and zone: NSM, EPR, LRR, SCE.
- **Validation** against published rates and an **OLS forecast** with 95 % prediction intervals.

## Quick start

Requirements: Python 3.12, GDAL, a Google Earth Engine account. Full instructions in [docs/install.md](docs/install.md) (Spanish).

```bash
git clone --recurse-submodules https://github.com/neogreco/coastline.git
cd coastline
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Earth Engine
earthengine authenticate
export GEE_PROJECT=your-gcp-project-id

# Check the plan without running anything
python -m src.run --config config/pipeline_piloto.yaml --dry-run

# Run every stage, or one at a time
python -m src.run --config config/pipeline_piloto.yaml
python -m src.run --config config/pipeline_piloto.yaml --stage shoreline
```

Stages, in order: `download → preprocess → superres (optional) → shoreline → tide (optional) → changes → compare → validate → forecast`. Each stage reads the previous stage's output from disk, so they can be re-run independently.

## Configuration

Each run is driven by one YAML file in `config/`:

| File | Purpose |
|---|---|
| `pipeline.yaml` | Full run: Landsat 5/7/8/9 + Sentinel-2, 1984–2026 |
| `pipeline_piloto.yaml` | Pilot: Sentinel-2 only, monthly sampling |
| `pipeline_piloto_sr_*.yaml` | Super-resolution ablations |
| `pipeline_piloto_cliffs.yaml` | Cliff-coast variant |

To use your own coast, copy `pipeline_piloto.yaml`, point `aoi.geojson` to your area of interest and adjust `period`, `transects` and `tide`. The key sections are `aoi`, `period`, `sensors`, `preprocess`, `superresolution`, `indices`, `extraction`, `transects`, `tide`, `changes` and `validation`.

> The code uses the key `pier` for the Quequén port structure, which is actually a pair of **jetties** (*escolleras*). The keys are kept for backward compatibility.

## Repository layout

```
src/          pipeline modules (download, preprocess, indices, shoreline,
              superres, tides, changes, comparison, validation, forecast) + run.py
config/       YAML run configurations
scripts/      analysis and figure scripts used in the thesis
tests/        pytest suite
data/         AOIs, tide table and the published results of the full run (see data/README.md)
models/       trained super-resolution weights (DSen2, CARN)
docs/         installation guide and development notes (Spanish)
external/     CoastSat as a git submodule
```

## Results of the thesis run

The full run evaluated 512 scenes and kept 312 valid ones between 1986-01-13 and 2026-03-24 (S2 103, L5 81, L7 77, L8 38, L9 13). Its outputs are in `data/full/qa/`. Raw imagery is not versioned; it can be downloaded again with the `download` stage.

## Tests

```bash
pytest
```

## Contributing

Contributions are welcome: bug reports, new study areas, sensors, indices or documentation. Read [CONTRIBUTING.md](CONTRIBUTING.md) to get started. Regular contributors are invited to join as collaborators.

## How to cite

If you use this software, please cite it using [CITATION.cff](CITATION.cff) (GitHub shows a *Cite this repository* button), and cite CoastSat:

> Vos K., Splinter K.D., Harley M.D., Simmons J.A., Turner I.L. (2019). CoastSat: A Google Earth Engine-enabled Python toolkit to extract shorelines from publicly available satellite imagery. *Environmental Modelling & Software*, 122, 104528. https://doi.org/10.1016/j.envsoft.2019.104528

## Authors

Emiliano Matías Greco ([@neogreco](https://github.com/neogreco)), advised by Paula Tristán (UNICEN). See [CONTRIBUTORS.md](CONTRIBUTORS.md).

## License

[MIT](LICENSE). CoastSat, included as a submodule, is distributed under its own license (GPL-3.0). The tide table in `data/external/` comes from the Argentine Naval Hydrographic Service (SHN); see [data/README.md](data/README.md).
