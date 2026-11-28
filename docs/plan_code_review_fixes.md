# Plan de correcciones post code-review (2026-07-02)

**Contexto:** revisión de consistencia entre el código fuente del pipeline y el documento
`~/Documents/Tesis/tesis_corregida.md` (ya corregido en su pasada bibliográfica el 2026-07-02).
**Regla para el agente ejecutor:** ejecutar en el orden P0 → P1 → P2. Cada ítem indica evidencia,
acción concreta y criterio de aceptación. No introducir cambios metodológicos nuevos; solo
consistencia, corrección y reproducibilidad. Código, commits y claves YAML en inglés; texto de
tesis en español (AR).

---

## P0 — Bloqueantes (afectan la validez de los resultados reportados)

### P0-1. Cobertura del CSV de mareas no cubre la serie multi-sensor
- **Evidencia:** `data/external/tides_quequen.csv` cubre 2016-01-01 → 2024-12-31.
  La serie consolidada (§9.4 de la tesis) es 2007–2025 e incluye una escena L5 de 1989.
  `SHNCsvModel.get_height()` (`src/tides/model.py`) usa `np.interp`, que **clampea** fuera de
  rango: toda escena anterior a 2016 recibe altura constante −0,157 m y toda escena de 2025
  recibe +0,258 m. La "corrección de marea SHN" de la corrida final es degenerada para
  ~todas las escenas Landsat 2007–2015 y las S2 de 2025.
- **Acción:**
  1. Extender la serie armónica con `scripts/generate_tides_quequen.py` (los constituyentes
     uptide ya están ajustados) al rango 2007-01-01 → 2026-12-31.
  2. En `SHNCsvModel.get_height()`: lanzar `ValueError` (o al menos `log.warning` por escena)
     cuando el timestamp cae fuera de la cobertura del CSV. Agregar test en `tests/test_tides.py`.
  3. Re-ejecutar `--stage tide`, `--stage changes`, `--stage validate` con `config/pipeline.yaml`.
  4. Si el RMSE vs Merlotto/Isla cambia, actualizar las tablas de §9.3/§9.4 de la tesis.
- **Aceptación:** ninguna escena procesada fuera de cobertura mareal; test nuevo en verde;
  tablas de tesis = salida de `data/full/qa/validation.md` regenerada.

### P0-2. Valores de referencia "Isla et al. 2009" son estimaciones, no valores publicados
- **Evidencia:** `src/validation/reference.py` declara para Isla 2009: *"no per-zone EPR values
  are explicitly tabulated. Estimates kept here are the author's best-guess interpretation"*
  (+0,50 / −0,50 m/año). La tesis (§9.4, Resumen, §10) presenta "RMSE 0,44 m/año respecto de
  Isla et al. (2009)" como validación cuantitativa contra bibliografía.
  Además el docstring cita "Isla et al. 2009 — Variabilidad de playas… LAJSBA 16(1)", mientras
  la bibliografía de la tesis usa "Requerimientos y disponibilidad de arenas… RAGA 65(3)".
- **Acción:**
  1. Emi debe verificar en el paper original qué tasas por zona reporta (o si no reporta ninguna).
  2. Si hay valores reales: cargarlos en `_REFERENCES` con cita de tabla/página y re-validar.
  3. Si no los hay: eliminar "Isla et al. 2009" como referencia de validación cuantitativa;
     en la tesis, reescribir Resumen/§9.4/§10.1 dejando solo el RMSE vs Merlotto 2014 y
     mencionando a Isla 2009 como consistencia cualitativa de signo.
  4. Unificar en `reference.py` la cita exacta del paper elegido (la misma que la bibliografía).
- **Aceptación:** ningún número de validación en la tesis proviene de valores no publicados
  sin declararlo explícitamente.

### P0-3. Los resultados actuales del repo ya no coinciden con las tablas de la tesis
- **Evidencia:** `data/full/results/changes.csv` (hoy): 94 transectos válidos, n_obs 13–60
  (media 37,2), medianas EPR: upstream −0,79 / pier −2,08 / downstream −0,62.
  Tesis §9.4: upstream −0,05 / pier −2,11 / downstream −0,80, n_obs 13–49 (media 30).
  El repo siguió corriendo (escenas hasta 2025-12) después de escribir la tesis.
- **Acción:**
  1. Decidir el snapshot definitivo (recomendado: la corrida completa post-P0-1, que además
     corrige mareas).
  2. Re-ejecutar el pipeline completo end-to-end una única vez; regenerar
     `data/full/qa/validation.md` y las figuras.
  3. Actualizar TODAS las cifras de la tesis desde esa corrida (Resumen, §9.3, §9.4, §10):
     RMSE, tabla por zona, n_obs, rango de fechas.
  4. Congelar: `git tag thesis-final-run` + registrar hash de config y fecha en Anexo A.
- **Aceptación:** cada número de §9 es reproducible con `python -m src.run --config
  config/pipeline.yaml` sobre el snapshot taggeado.

### P0-4. §8.5 de la tesis describe una extracción que el código no hace
- **Evidencia:** `src/shoreline/{extract,subpixel,threshold}.py`: el método real es
  Otsu (`skimage.filters.threshold_otsu`) + contornos sub-píxel por *marching squares*
  (`skimage.measure.find_contours`, interpolación lineal por celda) + suavizado + filtro por
  longitud + filtro por distancia a shoreline de referencia. **No** hay *marker-controlled
  watershed*, **no** hay MDF de Pardo-Pascual, **no** se usa la extracción de CoastSat
  (CoastSat solo aporta la descarga).
- **Acción:**
  1. Reescribir el párrafo de §8.5 de la tesis: "umbralización de Otsu sobre el índice,
     seguida de extracción sub-píxel de la isolínea mediante marching squares con
     interpolación lineal (skimage), suavizado geométrico y filtrado por longitud mínima y
     por distancia a una línea de referencia". Citar a Pardo-Pascual solo como antecedente
     conceptual de sub-píxel, no como método implementado.
  2. Corregir el docstring de `src/shoreline/subpixel.py` que dice "(Pardo-Pascual et al.
     style MDF approach)" — sobreclama; dejar "sub-pixel linear interpolation (marching squares)".
  3. Revisar que §7.2 y el Resumen no hereden la misma sobreclama.
- **Aceptación:** descripción metodológica de la tesis == comportamiento del código, línea por línea.

---

## P1 — Importantes (consistencia y cobertura)

### P1-5. El valor "Merlotto +0,13" para la zona pier es un punto medio inventado
- **Evidencia:** `reference.py`: *"pier: midpoint between adjacent zones (no direct value)"*.
  La tabla de §9.4 lo presenta como valor de Merlotto sin aclaración.
- **Acción:** nota al pie en la tabla de §9.4: "Merlotto et al. (2014) no reporta valor para el
  sector del muelle; se usa el punto medio de las zonas adyacentes". Mantener el código igual.

### P1-6. Escena L5 de 1989 dentro de la serie declarada 2007–2025
- **Evidencia:** `data/full/processed/shorelines{,_corrected}/1989-03-17-*_L5_*.geojson`.
  `compute_transect_metrics` no filtra por fecha: los transectos que interseca esa línea
  tienen ventana EPR desde 1989, contradiciendo la ventana declarada.
- **Acción:** agregar filtro `period_start`/`period_end` opcional en el stage `changes`
  (leyendo `cfg.period`), con test. Alternativa mínima: mover el geojson de 1989 fuera del
  directorio antes de la corrida final. Preferir el filtro (reproducible).
- **Aceptación:** min(date) de las posiciones usadas en changes == inicio declarado en la tesis.

### P1-7. L8/L9 válidas sin líneas de costa producidas; atrición L5/L7 sin explicar
- **Evidencia:** `data/full/qa/valid_scenes.csv`: L8 38 válidas, L9 13 válidas → 0 shorelines.
  L5 81 válidas → 4 shorelines; L7 77 válidas → 19 shorelines. S2 103 → 171 archivos (multi-índice).
- **Acción (investigación, 2-4 h):**
  1. Correr `--stage shoreline` con logging DEBUG sobre un subset L8/L9 y documentar la causa
     (¿pansharpening 15 m rompe el layout?, ¿`select_best_per_month` los descarta?, ¿falla silenciosa
     del try/except por escena?).
  2. Documentar la atrición L5/L7 (nubes AOI vs Otsu fuera de rango vs filtro de referencia).
  3. Decisión: si habilitar L8/9 es barato, incluirlos (refuerza 2013–2025) y actualizar tesis;
     si no, documentar la exclusión explícitamente en §8.2 (hoy la tesis dice que usa L8/9 y
     el resultado final no los contiene).
- **Aceptación:** la lista de sensores de §8.2 == sensores presentes en la corrida final,
  con la atrición por etapa documentada en un QA md.

### P1-8. Citas internas inconsistentes de Merlotto y tablas §9.3 vs §9.4
- **Evidencia:** docstring de `reference.py` cita a Merlotto 2014 primero como
  "J. Coastal Research 30(2):326-336" y luego como "(Environ Earth Sci 71:1213-1225)" (la
  correcta, ya verificada). Además la tabla de §9.3 usa valores de referencia por zona
  (−1,8 / −0,4 / +1,6) distintos de los de `reference.py` (+0,65 / +0,13 / −0,40) sin explicación.
- **Acción:** corregir docstring; identificar de qué corrida/valores salió la tabla §9.3
  (QA `data/qa/tide_correction_effect.md`) y anotar en la tesis qué conjunto de referencia
  usa cada tabla, o regenerar §9.3 con el conjunto actual tras P0-1.
- **Aceptación:** un único conjunto de valores de referencia por fuente, citado igual en
  código, QA y tesis.

---

## P2 — Menores (calidad, sin impacto en resultados)

1. **README.md:** dice "Armonización radiométrica: coeficientes Roy et al. 2016 para
   L8/L9 ↔ S2" — Roy 2016 es L7↔L8 (mismo error ya corregido en la tesis). Corregir y
   revisar qué hace realmente `src/preprocess/harmonize.py` para describirlo bien.
2. **`src/shoreline/extract.py`:** `resolution_m = next(iter(cfg.sensors.values())).resolution_m`
   toma la resolución del primer sensor del config para dimensionar el suavizado, aunque la
   escena sea de otro sensor (S2 10 m vs Landsat 30 m). Pasar la resolución real de la escena.
3. **Tests:** correr `pytest` completo en el entorno del proyecto y dejar constancia del
   resultado en el QA final (no se pudo ejecutar en esta revisión).
4. **Bibliografía pendiente de Emi:** completar Tristán et al. 2022 (pedir a la directora),
   confirmar existencia de Billet et al. 2023, completar Bértola et al. 2007; decidir
   micromareal vs mesomareal (rango Quequén ~1 m → micromareal) y unificar; verificar la
   cifra "4.989 km" de costa argentina.
5. **Figuras de la tesis:** generar con `scripts/plot_thesis_figures.py` y reemplazar los
   placeholders FIGURA 1/2; agregar boxplots de `data/qa/figuras/aweinsh_bias_*.png`.

---

## Lo que está bien (no tocar)

- `src/preprocess/sensor_adapter.py`: diseño correcto y testeado; resuelve escala radiométrica
  y layout de bandas por sensor. Es la "normalización parcial" que la tesis ahora referencia.
- Convención DSAS en `src/changes/transects.py` (start=landward, signo EPR correcto para
  costa sur-hemisferio W→E) — verificada.
- Filtro de nubes sobre AOI (`src/download/gee.py`, `reduceRegion` sobre QA60/QA_PIXEL) —
  coincide con lo descrito en §9.1.
- Métricas NSM/EPR/LRR/SCE (`src/changes/metrics.py`) — implementación estándar correcta.
- Análisis AWEInsh (`scripts/aweinsh_bias_analysis.py` + QA) — números de la tesis verificados.

## Orden de ejecución sugerido

P0-1 → P1-6 → P1-7 (decisión de sensores) → P0-3 (corrida final única) → P0-2 y P1-5/P1-8
(referencias) → P0-4 (texto §8.5) → P2. La corrida final (P0-3) debe hacerse una sola vez,
después de tener mareas extendidas, filtro de período y decisión sobre L8/9.
