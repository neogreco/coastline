# Plan operativo — adaptador multi-sensor Landsat (Camino B)

**Audiencia:** otro agente de IA o desarrollador que retoma este trabajo post-defensa de la tesis.
**Tiempo estimado:** 1–2 días de trabajo focalizado.
**Pre-requisito de contexto:** leer primero la sección "Adaptador multi-sensor para escalado a la serie completa Landsat 1984–2026" en el §9.3 de `/mnt/Documents--Tesis/tesis.md`.

---

## 1. Contexto en una página

El proyecto es la tesis de Emiliano Greco (UNICEN, 2026) sobre análisis espacio-temporal de la línea de costa en Necochea–Quequén usando teledetección. El pipeline actual está en `/mnt/Projects--Tesis` y procesa exclusivamente Sentinel-2 (2015–2026, 11 años) con resultados validados (RMSE 2,51 m/año vs Merlotto et al. 2014).

El siguiente paso natural es escalar a la serie multi-decadal Landsat-5/7/8/9 (1984–2026, 40 años) para confirmar el hallazgo de aceleración de acreción aguas arriba del muelle (+4,88 m/año en 2015–2026 vs +0,65 m/año reportado por Merlotto para 1967–2004) y darle a la tesis un alcance temporal mayor.

**Las 524 escenas Landsat ya están descargadas** en `data/full/raw/necochea/{L5,L7,L8,L9}/`. El módulo de descarga vía CoastSat funciona correctamente para Landsat. El problema es que los stages downstream (preprocess → shoreline → changes) fueron escritos asumiendo el formato Sentinel-2 y no operan correctamente sobre Landsat sin un adaptador.

---

## 2. Las tres incompatibilidades a resolver

Diagnosticadas empíricamente comparando archivos `ms.tif` reales de cada sensor (ver script de diagnóstico al final).

### Incompatibilidad A — Escala radiométrica

| Sensor | Tipo  | Rango típico       | Significado               |
|--------|-------|--------------------|---------------------------|
| S2     | uint16| 332–4676           | reflectancia × 10 000     |
| L5     | float32 con −inf | 0.0–0.91 | reflectancia 0–1 directa, con valores no-data como −inf |
| L8/L9  | float32 limpio   | 0.002–0.34 | reflectancia 0–1 directa |

El módulo `src/preprocess/cloud_mask.py` define umbrales espectrales hard-coded para Sentinel-2:

```python
_RED_MIN: int = 1800
_NIR_MIN: int = 1200
```

Sobre Landsat estos umbrales en valores 0–1 son absurdamente altos (1800 vs 0.34) y marcan el 100 % de los píxeles como nubes, dejando 0 píxeles para Otsu.

### Incompatibilidad B — Layout de bandas

CoastSat escribe `ms.tif` con 5 bandas para todos los sensores, pero la banda 4 (índice 0-based) significa cosas distintas:

| Sensor | Banda 0 | Banda 1 | Banda 2 | Banda 3 | **Banda 4** |
|--------|---------|---------|---------|---------|-------------|
| S2     | Blue    | Green   | Red     | NIR     | **s2cloudless probability** |
| L5     | Blue    | Green   | Red     | NIR     | **SWIR1** |
| L7     | Blue    | Green   | Red     | NIR     | **SWIR1** |
| L8     | Blue    | Green   | Red     | NIR     | **SWIR1** |
| L9     | Blue    | Green   | Red     | NIR     | **SWIR1** |

El pipeline actual asume layout S2 y carga SWIR1+SWIR2 desde un archivo `swir.tif` companion (que solo existe para S2). Para Landsat:
- MNDWI necesita SWIR1: está en banda 4 del `ms.tif`, pero el pipeline busca un companion `swir.tif` que no existe → cae en NIR como fallback (resultado incorrecto).
- AWEInsh necesita SWIR1+SWIR2: SWIR2 no está disponible para Landsat sin re-download explícito (CoastSat no lo trae por default).

### Incompatibilidad C — Coeficientes de armonización

El módulo `src/preprocess/harmonize.py` solo soporta los pares `(L8, S2)`, `(L9, S2)`, `(S2, L8)`, `(S2, L9)` con coeficientes Roy et al. 2016. Para `(L5, S2)` y `(L7, S2)` no hay coeficientes universales validados sobre superficies costeras. Hoy esto se maneja con `try/except` (skip con warning) — no abortar es suficiente, pero queda la pregunta científica de cómo armonizar L5/L7 si se quiere comparar magnitudes absolutas con S2.

---

## 3. Arquitectura propuesta de la solución

Crear un módulo nuevo `src/preprocess/sensor_adapter.py` con una API unificada que abstrae las diferencias por sensor.

```python
# src/preprocess/sensor_adapter.py
"""Per-sensor band layout and radiometric scale adapter."""

from dataclasses import dataclass
from pathlib import Path
import numpy as np
import rasterio


@dataclass(frozen=True)
class SensorSpec:
    """Spec for a CoastSat-downloaded sensor."""
    code: str                        # "S2" | "L5" | "L7" | "L8" | "L9"
    band_index: dict[str, int]       # semantic name → band index in ms.tif
    has_swir2: bool                  # whether SWIR2 is available
    swir_in_companion: bool          # True for S2 (swir.tif), False for Landsat
    reflectance_scale: float         # divide DN by this to get [0, 1]


_SPECS: dict[str, SensorSpec] = {
    "S2": SensorSpec(
        code="S2",
        band_index={"blue": 0, "green": 1, "red": 2, "nir": 3,
                    "s2cloudless": 4},        # SWIR1/SWIR2 from companion swir.tif
        has_swir2=True,
        swir_in_companion=True,
        reflectance_scale=10000.0,            # uint16 ×10000
    ),
    "L5": SensorSpec(
        code="L5",
        band_index={"blue": 0, "green": 1, "red": 2, "nir": 3, "swir1": 4},
        has_swir2=False,                       # L5 has SWIR2 (TM band 7) but
                                               # CoastSat does NOT download it
        swir_in_companion=False,
        reflectance_scale=1.0,                 # float32 already in [0, 1]
    ),
    # L7, L8, L9 have analogous specs — copy and adjust
}


def get_spec(sensor_code: str) -> SensorSpec:
    if sensor_code not in _SPECS:
        raise KeyError(
            f"No SensorSpec for {sensor_code!r}. "
            f"Known: {list(_SPECS)}"
        )
    return _SPECS[sensor_code]


def detect_sensor(path: Path) -> str:
    """Extract sensor code from CoastSat filename."""
    # Filename pattern: <date>-<time>_<sensor>_<tile>_<site>_<kind>.tif
    parts = path.stem.split("_")
    if len(parts) < 2:
        raise ValueError(f"Cannot detect sensor from {path.name!r}")
    return parts[1]                            # 'S2', 'L5', etc.


def load_normalized(ms_path: Path) -> tuple[np.ndarray, SensorSpec]:
    """Load an ms.tif and normalize to a common reflectance scale [0, 1] float32.

    Returns (data, spec) where:
      - data shape: (n_bands, H, W) float32 in [0, 1], NaN where no-data
      - spec: SensorSpec with band_index map for semantic access
    """
    sensor = detect_sensor(ms_path)
    spec = get_spec(sensor)
    with rasterio.open(ms_path) as src:
        raw = src.read().astype(np.float32)
    # Replace -inf / +inf with NaN
    raw = np.where(np.isfinite(raw), raw, np.nan)
    # Normalize to [0, 1]
    normalized = raw / spec.reflectance_scale
    return normalized, spec


def get_band(data: np.ndarray, spec: SensorSpec, name: str) -> np.ndarray:
    """Return the named band; raise KeyError if not available for this sensor."""
    if name not in spec.band_index:
        raise KeyError(f"Band {name!r} not available for sensor {spec.code}")
    return data[spec.band_index[name]]
```

Una vez existe `sensor_adapter`, los tres puntos de ruptura del pipeline se refactoran para usarlo:

1. **`src/preprocess/cloud_mask.py::cc_spectral`** — antes de aplicar umbrales, reescribir para usar reflectancia 0–1 (no DN ×10000) y umbrales acordes:
   ```python
   _RED_REFL_MIN  = 0.18      # 1800 / 10000 in S2 scale → reflectance 0.18
   _NIR_REFL_MIN  = 0.12
   ```
   Cargar la escena via `load_normalized` y aplicar el mismo umbral en escala común.

2. **`src/preprocess/__init__.py::prepare_scene`** — sección 3 (stack SWIR):
   ```python
   if spec.swir_in_companion:
       # current S2 path: load swir.tif companion
       swir_data = load_swir_companion(ms_path)
       data = np.concatenate([data[:4], swir_data], axis=0)
       # data layout becomes [B, G, R, NIR, SWIR1, SWIR2]
   else:
       # Landsat: SWIR1 already in band 4; no SWIR2 available
       # Reorder so semantic indices match across sensors
       data = data    # bands [B, G, R, NIR, SWIR1] — no change
       # Downstream code must check spec.has_swir2 before computing AWEInsh
   ```

3. **`src/shoreline/extract.py` — cálculo de índices** — antes de cada índice, verificar disponibilidad:
   ```python
   if index == "aweinsh" and not spec.has_swir2:
       raise ValueError(
           f"AWEInsh requires SWIR2 (not available on {spec.code})"
       )
   ```
   El pipeline ya tiene `try/except` por índice (gracias al fix de Phase 3); el cambio aquí es solo dar un error más descriptivo.

---

## 4. Plan de tareas, en orden

### T1 — Diagnóstico inicial (30 min)

Ejecutar el script de diagnóstico al final de este documento. Confirmar visualmente que las escenas Landsat tienen las características descritas en §2 sobre el dataset actualmente en `data/full/raw/`. Si el formato cambió (CoastSat actualizado), revisar y ajustar los `SensorSpec`.

### T2 — Crear `src/preprocess/sensor_adapter.py` (2 horas)

Implementar el módulo descrito en §3. Crear `tests/test_sensor_adapter.py` con:
- Test que verifica la detección de sensor desde nombres CoastSat reales (un nombre por sensor).
- Test que verifica `load_normalized` sobre un mock array (no requiere ms.tif real).
- Test que verifica `get_band` retorna la banda correcta y lanza KeyError adecuado.

### T3 — Refactor de `cc_spectral` para escala común (1 hora)

Modificar `src/preprocess/cloud_mask.py::cc_spectral` y `spectral_mask_array` para:
- Cargar via `load_normalized` (datos en [0, 1]).
- Aplicar umbrales en escala 0–1.
- Documentar los nuevos thresholds y por qué son equivalentes a los antiguos.

Test: `tests/test_cloud_mask.py` debe seguir pasando para S2 (los resultados numéricos pueden cambiar ligeramente porque el cálculo cambia de uint16 a float32, pero el orden de magnitud debe ser similar).

### T4 — Refactor del stack SWIR en `prepare_scene` (2 horas)

En `src/preprocess/__init__.py`:
- Reemplazar la lectura directa del `ms.tif` con `load_normalized(ms_path)`.
- Bifurcar la lógica de SWIR según `spec.swir_in_companion`:
  - Si True (S2): leer `swir.tif` companion como antes.
  - Si False (Landsat): la banda 4 ya es SWIR1; mantenerla.
- Almacenar el `spec` en el dict de retorno para que stages downstream puedan consultarlo.

### T5 — Refactor de `extract_shoreline` para usar nombres semánticos (2 horas)

En `src/shoreline/extract.py`, reemplazar accesos por índice numérico (`data[3]` para NIR) por accesos semánticos (`get_band(data, spec, "nir")`). Esto:
- Hace el código sensor-agnóstico.
- Lanza errores claros (`KeyError: Band 'swir2' not available for sensor L5`) cuando un índice no es calculable.

### T6 — Habilitar Landsat en `pipeline.yaml` (5 min)

Descomentar el bloque `landsat:` en `config/pipeline.yaml`. Verificar que `sampling: seasonal` esté.

### T7 — Re-ejecutar el pipeline completo y comparar (medio día)

```bash
rm -rf data/full/processed/preprocessed/L*_*       # solo borrar Landsat preprocessed
rm -rf data/full/processed/shorelines/L*_*
rm data/full/qa/valid_scenes.csv
python -m src.run --config config/pipeline.yaml --stage preprocess
python -m src.run --config config/pipeline.yaml --stage shoreline
python -m src.run --config config/pipeline.yaml --stage tide
python -m src.run --config config/pipeline.yaml --stage changes
python -m src.run --config config/pipeline.yaml --stage validate
```

Verificar:
- Conteo de preprocessed por sensor (esperado: ~70 L5, ~120 L7, ~30 L8, ~12 L9, ~200 S2).
- `valid_scenes.csv` con columna `sensor` poblada para los 5 sensores.
- `shorelines/` tiene archivos `*_L5_*_ndwi.geojson`, `*_L7_*_ndwi.geojson`, etc.
- AWEInsh sobre Landsat falla *gracefully* con error claro (no calculable, error log).
- MNDWI sobre Landsat **sí** se calcula y produce líneas.
- `validation.md` final reporta RMSE comparable o mejor al actual 2,51 m/año.

### T8 — Actualizar la tesis con la serie completa (medio día)

Reemplazar las secciones afectadas:
- §8.4 Validación bibliográfica consolidada → agregar fila por sensor + fila combinada 1986–2026.
- §9.1 Síntesis de aportes → si la aceleración upstream se confirma con punto de inflexión visible en Landsat, mencionarlo como aporte (vi).
- §9.3 Trabajo futuro → mover el adaptador desde "trabajo futuro" a "implementado en versión 2.0 de la tesis".
- Actualizar `scripts/erosion_timeseries.py` resultado: serie de 40 años en lugar de 11.

### T9 (opcional) — Coeficientes L5/L7 → S2 (1 día extra)

Si se quiere armonización completa: investigar literatura reciente (Claverie et al. 2018 HLS, Vermote et al. 2016) que reporta coeficientes empíricos L5/L7 → S2 sobre superficies específicas. Si se encuentra una fuente apropiada, agregar al diccionario `_SUPPORTED` en `src/preprocess/harmonize.py`. Si no, dejar el skip-with-warning actual y reportar como limitación honesta en el paper.

---

## 5. Criterios de aceptación

El refactor está completo cuando:

1. `pytest -q tests/` pasa al 100 %.
2. `python -m src.run --config config/pipeline.yaml --stage preprocess` con bloque `landsat:` activo produce ≥ 200 escenas preprocesadas combinadas (S2 + Landsat).
3. `data/full/qa/valid_scenes.csv` contiene filas con `sensor` ∈ {L5, L7, L8, L9, S2}.
4. `data/full/results/changes.csv` tiene transectos con `n_obs ≥ 5` cuando se cuenta sobre la serie completa.
5. `data/full/qa/validation.md` reporta RMSE final ≤ 5 m/año vs Merlotto y vs Isla.
6. Errores AWEInsh sobre Landsat aparecen como `WARNING` claro tipo *"AWEInsh requires SWIR2 (not available on L5)"* — no como tracebacks.

---

## 6. Riesgos conocidos

| Riesgo | Mitigación |
|---|---|
| El refactor rompe los resultados S2 actuales | Antes de T6, correr la suite de tests y comparar `data/full/qa/validation.md` antes/después; los números S2 deben ser idénticos. |
| Coregistración entre Landsat (30 m) y S2 (10 m) introduce ruido | El pipeline ya tiene fix defensivo en `estimate_shift` que cropea al área común; los warnings esperados son benignos. |
| Aceleración upstream no se confirma con Landsat | Resultado igualmente publicable (refuta la hipótesis). Reportar honestamente. |
| Productos Landsat C2 cambian su scaling en futuras versiones de CoastSat | El `SensorSpec` queda como punto único de ajuste. |
| Demasiadas escenas Landsat son rechazadas por nubes | Considerar relajar `max_cloud_pct` específicamente para Landsat (15 % → 25 %); el patio temporal compensa la mayor permisividad. |

---

## 7. Script de diagnóstico

Pegar y ejecutar **antes** de T2 para verificar que el dataset actual sigue cumpliendo los supuestos:

```python
# scripts/diagnose_sensors.py
import rasterio, numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
samples = {}
for sensor in ["L5", "L7", "L8", "L9", "S2"]:
    files = sorted((ROOT / f"data/full/raw/necochea/{sensor}/ms").glob("*.tif"))
    if files:
        samples[sensor] = files[0]

for label, p in samples.items():
    with rasterio.open(p) as src:
        d = src.read()
    print(f"\n=== {label}  shape={d.shape}  dtype={d.dtype} ===")
    for b in range(d.shape[0]):
        band = d[b]
        finite = band[np.isfinite(band) & (band > 0)]
        if finite.size:
            print(f"  band {b}: min={float(finite.min()):.4f}  "
                  f"max={float(finite.max()):.4f}  "
                  f"median={float(np.median(finite)):.4f}")
```

Salida esperada (con el dataset actual):
- L5: dtype `float32`, valores en [0, 1], banda 4 con valores espectrales (no probabilidades).
- L8/L9: idem L5, sin valores no-data −inf.
- S2: dtype `uint16`, valores en [332, 4676] aprox, banda 4 con valores 0-100 (s2cloudless).

Si los valores observados no coinciden con esto, **detener el refactor** y revisar la versión de CoastSat instalada — el formato puede haber cambiado.

---

## 8. Referencias y enlaces internos

- Tesis: `/mnt/Documents--Tesis/tesis.md` §9.3 (descripción narrativa del problema).
- OPEN_SOURCE_PLAN: `/mnt/Projects--Tesis/docs/OPEN_SOURCE_PLAN.md` PR 5/6/7 (los fixes ya aplicados que deberían contribuirse upstream).
- Memoria del proyecto: `/mnt/.auto-memory/project_pipeline_landsat_scoping.md` (decisión de scope con razones).
- Hallazgos detallados en `/mnt/Projects--Tesis/data/full/qa/validation.md` (números actuales S2 only).

**Pregunta a Emi antes de arrancar (si está disponible):** ¿el adaptador es para una v2 del paper / publicación post-defensa, o para un PR upstream a CoastSat directamente? La estructura del refactor cambia ligeramente según la respuesta — para PR upstream conviene aislar más en un módulo separado; para v2 propio se puede mezclar más con el código del proyecto.
