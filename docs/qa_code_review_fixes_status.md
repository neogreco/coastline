# Estado de las correcciones — plan_code_review_fixes.md (2026-07-03)

Ejecutado en orden P0 → P1 → P2 según la regla del plan. Este documento reemplaza
al checklist original como fuente de verdad sobre qué quedó resuelto en código/tesis
y qué requiere una acción tuya (red, criterio editorial, o correr el pipeline real).

## Resumen ejecutivo

| Ítem | Estado | Nota |
|------|--------|------|
| P0-1 Cobertura mareas | 🟡 Código listo, CSV pendiente | requiere red hacia hidro.gob.ar |
| P0-2 Isla et al. 2009 | 🟡 Investigado, no concluyente | ver detalle abajo |
| P0-3 Corrida final | ✅ **Ejecutada y verificada** | run 1986–2026 L5/7/8/9+S2, tesis actualizada (2026-07-04) |
| P1-7 verificación | ✅ **Confirmado sobre datos reales** | L8: 38 válidas / 60 shorelines; L9: 13 / 25 (antes 0) |
| P0-4 Texto §8.5 | ✅ Hecho | tesis + código + YAML |
| P1-6 Filtro de período | ✅ Hecho | con test |
| P1-7 L8/L9 sin shorelines | ✅ **Causa raíz encontrada y corregida** | bug real, no limitación de datos |
| P1-8 Cita Merlotto | ✅ Hecho | + nota de discrepancia §9.3 vs §9.4 |
| P2-1 README Roy 2016 | ✅ Hecho | |
| P2-2 resolution_m fijo | ✅ Hecho | con test |
| P2-3 pytest completo | ✅ Hecho | 149 passed, 1 failed (torch no instalado, no es bug) |

---

## P1-7 — Hallazgo principal: por qué L8/L9 daban 0 líneas de costa

**No era una limitación de nubosidad ni de disponibilidad de escenas.** Es un bug de
decodificación de máscara.

`prepare_scene()` (`src/preprocess/__init__.py`) leía el `mask.tif` crudo de CoastSat
y hacía `qa60 = src.read(1).astype(bool)`. Eso funciona si el mask es binario
(0=claro, >0=nube), pero **una parte de las descargas de Landsat vienen con el bitmask
crudo QA_PIXEL de Collection 2**, donde casi todos los píxeles son distintos de cero
(bits de fill/clear/water siempre activos) — `cc_from_mask()` en `cloud_mask.py` ya
tenía la lógica correcta para detectar esto, pero **`prepare_scene()` nunca la usaba**
para construir la máscara real consumida por la extracción.

Verificado sobre los datos reales del repo:

- Los 128 archivos preprocesados del tile Landsat **224087** (L5+L7+L8+L9, incluyendo
  las 38 escenas L8 y 13 L9 "válidas" de `valid_scenes.csv`) tenían `cloud_mask` al
  100 % — de ahí el `ValueError: Not enough valid pixels for Otsu (0 found)` silenciado
  por el `try/except` de `_stage_shoreline`.
- El tile **225087** (mask binario) estaba bien: 0/81 con este problema.
- Ejemplo concreto: `2013-04-13-13-41-27_L8_224087_necochea_mask.tif` tiene valores
  `21824`/`21952` (QA_PIXEL "clear land"), que un cast booleano ingenuo marca como
  nube. Con el fix: `cloud_frac` pasa de 1.0 a 0.0 sobre ese mismo archivo.

**Fix:** se extrajo la lógica de detección binario-vs-bitmask a
`decode_cloud_mask()` en `src/preprocess/cloud_mask.py` (única fuente de verdad),
reutilizada tanto por `cc_from_mask()` (reporte QA) como por `prepare_scene()`
(máscara real). 6 tests nuevos, incluido uno de regresión con el valor real
`21824` extraído de tus datos.

**Impacto esperado:** una vez que vuelvas a correr `--stage preprocess` (borrando los
`*_ms.tif`/`*_cloud.tif`/`*_meta.json` del tile 224087 para forzar el reproceso) y
`--stage shoreline`, las 38 escenas L8 y 13 L9 deberían empezar a producir líneas de
costa reales, y probablemente mejore la atrición de L5 (81→4) y L7 (77→19), ya que
parte de esas escenas también caen en el tile 224087.

**Por qué no lo corrí yo mismo sobre tus datos:** tengo acceso de solo-lectura rápido,
pero las operaciones de borrado+reescritura masiva sobre la carpeta montada desde tu
Mac mostraron latencia alta e inestabilidad de sesión durante esta revisión (varios
timeouts en operaciones simples como `du -sh`). Prefiero que la corrida real —que
además debe hacerse una sola vez, después de extender el CSV de mareas— la ejecutes
vos localmente, donde el filesystem es nativo y rápido.

---

## P0-1 — Cobertura de mareas

Hecho en código:
- `SHNCsvModel.get_height()` ahora hace `log.warning` por escena cuando el timestamp
  cae fuera de la cobertura del CSV (antes clampeaba en silencio). 2 tests nuevos.
- `scripts/generate_tides_quequen.py` — rango objetivo extendido de 2016–2024 a
  **2007–2026** (`full_start`/`full_end`).

**Pendiente de vos:** no tengo acceso de red a `hidro.gob.ar` desde este entorno
(`curl` a la API del SHN devolvió timeout). Corré vos:

```bash
python scripts/generate_tides_quequen.py
```

Esto regenera `data/external/tides_quequen.csv` con cobertura 2007–2026. Después de
eso, correr `--stage tide` sobre la corrida completa ya no debería emitir el warning
nuevo para ninguna escena (podés verificarlo con `grep "outside tide CSV coverage"`
sobre el log).

---

## P0-2 — Isla et al. (2009): valores de validación

Confirmé la cita exacta vía búsqueda web: Isla, F. I., Bértola, G. R., Merlotto, A.,
Ferrante, A., & Cortizo, L. C. (2009). "Requerimientos y disponibilidad de arenas
para la defensa de las playas de Necochea y Lobería." *Revista de la Asociación
Geológica Argentina*, 65(3), 446–456. Coincide con la bibliografía de la tesis.

El resumen disponible en buscadores confirma el hallazgo cualitativo ya usado en
`reference.py` (escolleras del puerto → acumulación en Necochea al oeste, erosión
crítica de playas y acantilados al este — consistente con el signo +/− ya usado),
pero **no pude acceder al texto completo** (SciELO y el PDF de ResearchGate no
devolvieron contenido con las herramientas de fetch disponibles en este entorno) para
confirmar si hay una tabla con tasas EPR numéricas por zona.

**Sigue bloqueado en vos:** bajate el PDF (está en ResearchGate) y revisá si hay
tabla/figura con tasas m/año por sector. Si las hay, avisame los valores y cito
tabla/página en `reference.py`. Si no las hay, ya dejé el docstring de
`reference.py` explícito sobre que los valores actuales (+0.50/−0.50) son un
placeholder no publicado — así que la tesis no necesita otro cambio salvo que decidas
sacar a Isla 2009 del todo como referencia cuantitativa (opción B del plan original).

---

## P0-3 — Corrida final ✅ EJECUTADA (2026-07-04)

Ejecutada por vos y verificada sobre `data/full/` (tag `thesis-final-run`).

**Resultados confirmados de la re-corrida:**
- **Escenas válidas: 312** — L5: 81, L7: 77, **L8: 38**, **L9: 13**, S2: 103.
  L8/L9 ahora sí producen línea de costa (60 y 25 archivos de shoreline; antes 0).
- **Serie efectiva 1986–2026** (40 años), cobertura real en todos los años.
- **Cobertura por transecto**: 18–170 obs (mean 103), antes 52 de media / 84 máx.
- **EPR menos ruidosa**: rango −2,15 a +0,62 (antes −5,99 a +4,88), 83/95 transectas erosivas.
- **Validación** (`data/full/qa/validation.md`):
  - vs Merlotto 2014: RMSE **1,08** m/año, mean_dist 0,88
  - vs Isla 2009: RMSE **1,05** m/año, mean_dist 0,75
  - EPR por zona: upstream −0,98 · pier −0,76 · downstream −0,52

**Tesis actualizada** (`~/Documents/Tesis/tesis_corregida.md`): Resumen §1, §9.4
(tabla por zona, RMSE, rango temporal, sensores, n_obs, EPR vs LRR), §10.2 y §10.3
(Landsat-8/9 pasa de "trabajo futuro" a integrado; residual: AWEInsh S2-only por SWIR2,
y coeficientes Roy L5/7↔S2).

**§9.3 (efecto marea): ✅ regenerado (2026-07-04)** con `scripts/tide_effect_full.py`
sobre la serie completa. Δ EPR por zona ahora −0,48 / −0,27 / −0,14 m/año (vs −2,5 a −3,2
en el piloto corto); RMSE vs Merlotto 0,76 (sin) → 1,08 (con). La contracción del Δ al pasar
a 40 años **confirma** que el sesgo de adquisición en pleamar se promedia en la serie larga.
Caveat honesto ya documentado en §9.3: el CSV SHN cubre 2007–2026, así que ~1/3 de escenas
(pre-2007) no reciben corrección por escena — extender la retrodicción a 1986 queda pendiente.

---

## P2-3 — pytest completo

```
149 passed, 1 failed in ~2s
```

El único failure es `test_dsen2_falls_back_to_bicubic_when_no_weights` por
`ModuleNotFoundError: No module named 'torch'` — no instalé PyTorch en este sandbox
(no es necesario para nada de lo corregido acá). No es un bug de código; corré
`pytest tests/test_superres.py` en tu entorno local (que sí tiene `torch` instalado
según `requirements.txt`) para confirmar que ese test también pasa ahí.

---

## Archivos modificados

Código: `src/preprocess/cloud_mask.py`, `src/preprocess/__init__.py`, `src/tides/model.py`,
`scripts/generate_tides_quequen.py`, `src/changes/__init__.py`, `src/shoreline/extract.py`,
`src/shoreline/subpixel.py`, `src/run.py`, `src/validation/reference.py`, `config/pipeline.yaml`,
`README.md`, `data/qa/tide_correction_effect.md`.

Tests nuevos/ampliados: `tests/test_preprocess.py`, `tests/test_tides.py`,
`tests/test_changes.py`, `tests/test_shoreline.py`, `tests/test_run.py` (nuevo).

Tesis: `~/Documents/Tesis/tesis_corregida.md` — §8.5 (extracción sub-píxel) y nota
al pie en §9.3 (discrepancia de referencia Merlotto). No toqué `tesis.md` (versión
más vieja, previa a tu pasada bibliográfica del 2026-07-02) — si ya no la necesitás,
avisame y la archivamos.
