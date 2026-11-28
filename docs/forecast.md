# Stage `forecast` — pronóstico lineal de la línea de costa (§6.10 / §9.7)

## Qué hace

Ajusta una regresión OLS del cambio acumulado de la posición media de la línea
de costa (m) contra el año decimal, **por zona** (upstream_pier / pier /
downstream_pier), sobre la serie completa observada, y extrapola a un año
objetivo con **intervalo de predicción del 95 %** (incluye la dispersión
residual, no solo el error del ajuste). Como control de sensibilidad repite el
ajuste sobre una ventana reciente.

Es deliberadamente el modelo más simple defendible (cf. Fenster et al. 1993;
Genz et al. 2007): la serie multi-sensor, corta e irregular, no soporta modelos
de series temporales o ML sin sobreajuste. Las limitaciones (estacionariedad,
IP amplio, sin forzantes físicos) se discuten en §9.7 de la tesis.

## Entradas y salidas

| | Path (relativo a `output_dir`) |
|---|---|
| Entrada | `qa/erosion_timeseries.csv` — generado por `scripts/erosion_timeseries.py` (correr después del stage `changes`; usa `THESIS_DATA_ROOT` para apuntar al árbol correcto) |
| Salida | `qa/forecast_shoreline.csv` — resumen por zona (pendiente, IC 95 %, R², p, proyección, IP 95 %, refit reciente) |
| Salida | `qa/figuras/fig9_7_forecast.png` — Figura 10 de la tesis |

## Configuración (`config/pipeline.yaml`)

```yaml
forecast:
  enable: true
  target_year: 2050           # horizonte de proyección
  recent_window_start: 2011   # inicio de la ventana del refit de sensibilidad
```

## Ejecución

```bash
# Como stage de la pipeline (recomendado)
python -m src.run --config config/pipeline.yaml --stage forecast

# Standalone contra cualquier árbol de resultados
python scripts/forecast_shoreline.py --data-root data/full --target-year 2050
```

## Código y tests

- `src/forecast/model.py` — `fit_linear_trend()` (OLS + IP 95 %), `forecast_zones()`
- `src/forecast/plot.py` — figura con banda de predicción y proyección al año objetivo
- `src/forecast/__init__.py` — `run_forecast()`, orquestación del stage
- `tests/test_forecast.py` — 14 tests (pendiente conocida, crecimiento del IP con el horizonte, significancia, ventana reciente)

## Resultados de la corrida 1986–2026 (referencia)

| Zona | Pendiente (m/año) | R² | p | Proyección 2050 (m) | IP 95 % |
|---|---:|---:|---:|---:|---:|
| upstream_pier | −0,93 | 0,11 | <0,001 | −69 | ±62 |
| pier | −0,60 | 0,05 | 0,013 | −47 | ±61 |
| downstream_pier | −0,90 | 0,11 | <0,001 | −62 | ±58 |

Ventana reciente 2011–2026: ninguna pendiente significativa (p 0,36–0,89) —
la tendencia decadal solo es detectable sobre la serie larga (ver §9.7).
