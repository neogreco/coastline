# Data / Datos

| Path | Content | Versioned |
|---|---|---|
| `aoi/` | Areas of interest and baselines (GeoJSON) for Necochea–Quequén | yes |
| `external/tides_quequen.csv` | Hourly tide series for Puerto Quequén (see below) | yes |
| `full/qa/`, `full/results/` | Published outputs of the full thesis run (1986–2026) | yes |
| `raw/`, `full/raw/`, `interim/`, `processed/` | Satellite imagery and intermediate products | no — regenerate with `--stage download` and the following stages |

## Tide table — attribution

`external/tides_quequen.csv` is derived from the official tide predictions for Puerto Quequén published by the **Servicio de Hidrografía Naval (SHN), Argentina** — https://www.hidro.gob.ar/oceanografia/Tmareas/Form_TMareas.asp

How it was built (`scripts/generate_tides_quequen.py`):

1. SHN high/low tide tables for 2022–2024 were collected.
2. They were interpolated to hourly values and fitted with eight harmonic constituents (M2, S2, N2, K1, O1, K2, P1, Q1).
3. The fitted constituents were used to predict hourly heights from 2007-01-01 to 2026-12-31 (UTC).
4. Heights were converted from SHN chart datum to mean sea level.

Columns: `datetime` (ISO-8601, UTC), `height_m` (metres relative to MSL). Values outside 2022–2024 are a harmonic extrapolation, not official SHN predictions. If you reuse this file, credit the SHN as the source of the original predictions.

---

### Tabla de mareas — atribución (ES)

`external/tides_quequen.csv` deriva de las predicciones oficiales de marea para Puerto Quequén publicadas por el **Servicio de Hidrografía Naval (SHN)**. Se ajustaron ocho constituyentes armónicas a las tablas 2022–2024 y se predijeron alturas horarias entre 2007-01-01 y 2026-12-31 (UTC), referidas al nivel medio del mar. Los valores fuera de 2022–2024 son una extrapolación armónica, no predicciones oficiales del SHN. Si reutilizás el archivo, citá al SHN como fuente de las predicciones originales.
