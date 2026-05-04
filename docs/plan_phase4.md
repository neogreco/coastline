# Phase 4 — Generalización: otras costas, otros sensores — **CERRADA** ✓

> **Estado final** (cierre de Phase 4): items 0, 1 y 3 completados con resultados integrados en la tesis. Item 2 (SPOT-5) diferido a §9.3 trabajo futuro. Adicionalmente, se intentó escalar a serie multi-sensor 1984-2026 con Landsat 5/7/8/9: la descarga funcionó (524 escenas) pero el procesamiento downstream reveló limitaciones estructurales del pipeline (asume layout/escala Sentinel-2). Decisión: scope a Sentinel-2 only para la tesis, adaptador Landsat documentado como Camino B en §9.3 de la tesis y como PR upstream candidato en `OPEN_SOURCE_PLAN.md`.

**Resultados consolidados de Phase 4 + corrida full S2 1984-2026:**
- Validación final: RMSE 2,51 m/año vs Merlotto et al. 2014; 1,79 m/año mean distance.
- Hallazgo nuevo: aceleración upstream +4,88 vs +0,65 m/año (1967-2004) → posible aceleración de acreción W del muelle, hipótesis publicable que requiere extender la serie a Landsat para confirmarse.
- 210 escenas S2 preprocesadas, 54-60 shorelines/índice extraídas.

---

**Decisión arquitectónica vigente:** se mantiene la arquitectura actual (CoastSat solo para download, resto de módulos custom). La migración completa a CoastSat (Phase 3 v2) queda diferida a post-defensa. Phase 4 opera sobre el pipeline custom existente.

**Pre-requisitos obligatorios (de Phase 3 v1, sin migración):**
- EPR con signo correcto vs Merlotto en las 3 zonas (hoy todos positivos — pendiente confirmar convención).
- AWEInsh con paridad ≥95% de escenas (hoy 48/234 = 20%, falta completar re-download con B12).
- Análisis de sesgo AWEInsh sistemático vs zonal corrido (item 5 Phase 3 v2 reubicado en Phase 3 v1 vigente).
- Super-resolución ablada (item 3 acá lo cierra).
- Mareas corregidas con SHN CSV.

**Objetivo de fase:** mover el aporte de la tesis de "funcionó en Necochea" a "funciona en condiciones diferentes" — costa distinta (acantilados) y sensor distinto (Geodes con NIR sintético). Esto es lo que convierte la tesis en un trabajo defendible más allá del caso de estudio.

Orden de ejecución: **1 → 3 (en paralelo) → 2**. Item 3 es el más barato y libera la ablación de super-res; item 1 valida generalización geográfica; item 2 es el más ambicioso (sintetizar NIR es donde más cosas pueden salir mal).

---

## 1. Validación en costa de acantilados (3–4 días)

**Objetivo:** comparar el comportamiento de NDWI, MNDWI y AWEInsh en una costa morfológicamente distinta a Necochea (sedimentaria, baja, con duna). Hipótesis: AWEInsh, diseñado para suprimir sombras, debería superar a NDWI/MNDWI en acantilados donde la sombra topográfica es persistente.

### 1.1 Selección del sitio — confirmado por la directora (0.25 día)

**Sitio:** zona de acantilados de loess pampeano dentro del propio AOI Necochea-Quequén — probablemente al **este de Puerto Quequén** (Bahía de los Vientos / Punta Carballido), donde la costa cambia de playa arenosa a acantilados activos de 5–15 m. Bibliografía: Isla et al. 2018 sobre acantilados de la pampeana costera.

**Ventaja operativa enorme:** mismas escenas S2 ya descargadas, mismo régimen oceanográfico/mareal, misma calibración, misma serie temporal. Solo cambia:
- AOI nuevo (`data/aoi/necochea_cliffs.geojson`).
- Baseline manual nueva trazada sobre la zona de acantilados.
- Config alternativa (`config/pipeline_piloto_cliffs.yaml`) que reusa todo el preprocess y solo cambia AOI/baseline.

Esto reduce el costo del item 1 de 3.5 a **~1.5 días** y elimina toda la incertidumbre de calibración inter-sensor.

### 1.2 Particularidades técnicas de costa de acantilados

Lo que cambia respecto a Necochea y hay que prever:

- **¿Qué es "línea de costa" en un acantilado?** Hay dos: el *cliff top* (borde superior, retroceso lento) y el *cliff toe* (base, donde rompen las olas). Los índices espectrales detectan agua, así que detectan el toe. Documentar esto explícitamente — es una decisión metodológica, no un defecto.
- **Sombra topográfica persistente.** El acantilado proyecta sombra hacia el sur en hemisferio sur durante todo el año. Esto es lo que motiva usar AWEInsh (diseñado contra sombras) — y es exactamente la condición que valida la hipótesis.
- **Validación bibliográfica diferente.** En acantilados se reportan tasas de retroceso vertical (m/año de cliff top) y horizontal (m/año de toe). Hay que mapear nuestra métrica EPR al toe.
- **Marea menos relevante.** En acantilados sin playa (cliff coast pura) la corrección por mareas casi no afecta el toe. Documentar.

### 1.3 Tareas concretas

1. AOI nuevo: `data/aoi/mardel_norte.geojson` (4–5 km de costa).
2. Baseline manual W→E digitalizada en QGIS.
3. Nueva config: `config/pipeline_mardel.yaml` (mismo schema que Necochea).
4. Correr piloto S2 2022–2024 con los 3 índices.
5. Validar contra Isla et al. 2018 / Schnack et al. 2010.
6. Análisis comparativo Necochea vs Mar del Plata por índice → tabla cruzada en `data/qa/cliff_vs_sand_comparison.md`.

**Test:** `tests/test_geomorph_classifier.py` — cargar AOI → función auxiliar que clasifica cada transecta como `sand` / `cliff` según pendiente local del DEM. Permite reportar por tipo.

**Acceptance:** tabla 2×3 (Necochea/MardelN × NDWI/MNDWI/AWEInsh) con RMSE y EPR por sitio. Statement claro en `cliff_vs_sand_comparison.md`: "AWEInsh supera a NDWI/MNDWI en acantilados con un Δ-RMSE de X m/año, atribuible a la supresión de sombra topográfica" (o resultado contrario, igualmente publicable).

**Aporte para la tesis:** nueva sección **§8.6 — Comparación inter-sitio: costa sedimentaria vs acantilados**. Convierte un resultado puntual en una recomendación metodológica condicionada al tipo de costa.

---

## 2. Sensor cruzado: SPOT-5 HRG desde Geodes (4–5 días)

**Producto identificado** (de METADATA.DIM cargado): SPOT-5 HRG, escena 2010-12-04, 6000×6000 px, cubre Necochea-Quequén completo. Bandas: XS1 (Verde), XS2 (Rojo), XS3 (NIR), SWIR. Resolución XS = 10 m, SWIR = 20 m. Nivel **1A** (raw, sin georef precisa).

### 2.1 Implicancias del producto SPOT-5 sobre el plan original

**Buena noticia:** SPOT-5 trae **NIR real** — se elimina toda la rama de NIR-GAN. El aporte académico cambia pero queda igual de fuerte: pasa de "síntesis de banda faltante" a "extensión de serie histórica + validación inter-sensor con bandas parcialmente compatibles".

**El problema real de bandas faltantes existe igual, pero es otro:** SPOT-5 **no tiene ni Banda Azul ni SWIR2**. Eso significa:

| Índice | Bandas requeridas | Calculable sobre SPOT-5 |
|---|---|---|
| NDWI | Verde + NIR | ✅ Sí (XS1 + XS3) |
| MNDWI | Verde + SWIR1 | ✅ Sí (XS1 + SWIR) |
| AWEInsh | Verde + NIR + SWIR1 + **SWIR2** | ❌ No (falta SWIR2) |

Es decir: **el problema de banda faltante es SWIR2, no NIR**. Esto cambia la justificación del item 2 — la pregunta de tesis pasa a ser: *"¿es viable validar el pipeline multi-índice sobre un sensor que solo soporta 2 de los 3 índices?"* — sí, comparando NDWI y MNDWI entre S2 y SPOT-5, y reportando AWEInsh como exclusivo de S2/L8.

**Implicación de fecha (2010):** S2 arranca 2015, no hay overlap temporal directo. Tres opciones:
- **(a)** Descargar más escenas SPOT-5 desde Geodes para 2015-2024 si están disponibles → comparación temporal directa con S2.
- **(b)** Usar Landsat-5 / Landsat-7 contemporáneos a la escena SPOT-5 (2010) como puente — Landsat-5 sí tiene paridad de bandas con S2 (incluyendo SWIR2).
- **(c)** Tratar SPOT-5 como **extensión de serie histórica** hacia atrás (SPOT-5 cubre 2002-2015) y reportar tendencias multi-decadales sin requerir overlap con S2.

**Recomendación:** combinar (a) y (c). Empezar con la escena que ya tenés para validar el pipeline; si se valida, descargar más SPOT-5 históricas para construir serie 2002-2015 que complementa la S2 2015-2024.

### 2.2 Pre-procesamiento específico para SPOT-5 nivel 1A (1.5 días)

Nivel 1A significa que la imagen no está ortorectificada — viene con un modelo geométrico simplificado (RPCs / direct location model en el XML que vimos: `lc_List`). Pasos obligatorios:

1. **Ortorectificación con DEM.** Usar GDAL (`gdalwarp` con `-rpc` y un DEM SRTM o ALOS PALSAR de la zona). Sin esto los píxeles caen 30-50 m fuera de su posición real → cualquier comparación con S2 es ruido.
2. **Reproyección** EPSG:4326 → EPSG:32721 (UTM 21S, mismo CRS de trabajo de Necochea).
3. **Calibración radiométrica DN → reflectancia TOA.** Coeficientes están en el XML (`PHYSICAL_GAIN`, `PHYSICAL_BIAS`, irradiancia solar exoatmosférica, ángulo solar). Implementar en `src/sensors/spot5_loader.py`.
4. **(Opcional) Corrección atmosférica TOA → BOA** vía 6S o coeficientes empíricos contra una escena S2 cercana en fecha. Si no se hace, comparar siempre TOA vs TOA (S2 también en TOA, no L2A SR).
5. **Resampling SWIR 20 m → 10 m** para tener todas las bandas en grid común. Bilineal está bien.

`src/sensors/spot5_loader.py` con función pública `load_spot5_scene(dim_path) -> dict` análoga a la que ya existe para S2.

### 2.3 Armonización inter-sensor SPOT-5 ↔ S2 (1 día)

Las dos series no son directamente comparables aunque ambas estén en TOA, porque:

- SPOT-5 XS1 (Verde 500-590 nm) ≠ S2 B3 (Verde 543-578 nm) — bandas con ancho y centro distintos.
- SPOT-5 SWIR (1580-1750 nm) ≠ S2 B11 (1565-1655 nm) — overlap parcial.
- Diferentes ángulos de visión, fechas, condiciones atmosféricas.

**Procedimiento:**
1. Identificar 5–10 escenas SPOT-5 y S2 con fechas cercanas (±7 días) si las hay; si no, validar la transformación con la escena 2010 contra Landsat-5 contemporáneo.
2. Sobre regiones invariantes (pseudo-invariant features: arena seca, agua profunda, asfalto urbano), regresión lineal SPOT-5 → S2 banda por banda.
3. Persistir coeficientes en `config/sensor_harmonization.yaml`.
4. Bibliografía de soporte: Padró et al. 2017 (S2 ↔ SPOT armonización); Roy et al. 2016 metodología.

### 2.4 Comparación de líneas de costa S2 vs SPOT-5 (1 día)

1. Procesar la escena SPOT-5 con el pipeline existente (con el loader nuevo + harmonization aplicada).
2. Calcular NDWI y MNDWI sobre SPOT-5 (AWEInsh no aplica).
3. Comparar contra:
   - Si hay S2 en fecha cercana → directa.
   - Si no → contra Landsat-5 contemporáneo + extender comparación con tendencia interpolada de Merlotto.
4. Reportar en `data/qa/cross_sensor_spot5.md`: posición de línea de costa por transecta SPOT-5 vs referencia, diferencia media, RMSE, distribución espacial del error.

**Aporte para la tesis:** nueva sección **§8.7 — Validación inter-sensor: aplicabilidad a serie histórica SPOT-5**. Convierte el pipeline de "S2-only" a "multi-sensor con bandas parcialmente compatibles", abriendo la puerta al análisis multi-decadal.

### 2.5 Riesgos específicos

| Riesgo | Mitigación |
|---|---|
| Ortorectificación 1A imprecisa sin GCPs locales | Co-registrar contra una escena S2 vía `arosics`; validar contra puntos GPS conocidos (faro de Quequén) |
| Sin overlap temporal S2-SPOT5 | Plan B con Landsat-5 como puente bibliográfico ya cubierto en 2.1 |
| AWEInsh no calculable → análisis multi-índice cojo en SPOT-5 | Reportar explícitamente como limitación del sensor; oportunidad de discusión metodológica en §8 (la elección del sensor restringe la elección de índices) |
| Datos SPOT-5 con licencia restrictiva CNES | Excluir `data/raw/geodes/` del repo público; documentar pasos de descarga manual desde Geodes en README |
| SPOT-5 archivado solo hasta ~2015 (la misión terminó 2015) | Usarlo como serie histórica complementaria, no para extensión hacia 2024 |

---

## 2. SPOT-5 cross-sensor — **DIFERIDO A TRABAJO FUTURO** (§9.3)

**Decisión:** movido a `§9.3` como línea de continuidad post-defensa. Razones:

- Phase 4 ya tiene 3/4 items cerrados con resultados defendibles (AWEInsh, super-res, cliff).
- SPOT-5 1A requiere ortorectificación con DEM + harmonization SPOT↔S2 (4.5 días, alto riesgo).
- La armonización inter-sensor para series multi-decadales con sensores comerciales es el tipo de problema cuyo estudio robusto excede una tesis de maestría.
- La aplicación a ESA TPM Pléiades sigue válida en Phase 5 como vía paralela.

La escena SPOT-5 manualmente descargada queda preservada en `data/external/spot5/` para futura ejecución del análisis post-defensa.

---

## 1. Cliff validation — Barranca de los Lobos — **CERRADO** ✓

**Estado:** completado. Resultados en `data/cliffs/qa/cliff_analysis.md`, integrados en tesis §8.6.

**Hallazgos:**
- 160 transectos sobre la barranca, 89 robustos (n_obs ≥ 5).
- Mediana EPR = **−1.52 m/año** (signo correcto, erosivo).
- RMSE vs Isla 2018 (−0.45 m/año) = 7.97 m/año — magnitud 3-4× superior por ventana corta + eventos episódicos.
- AWEInsh dominante (37 líneas vs MNDWI 31 vs NDWI 28) → **hipótesis de Feyisa 2014 validada empíricamente** sobre cliff coast.
- Pipeline transferible entre tipos morfológicos sin modificación.

**Script reproducible:** `scripts/cliff_analysis.py` (carga changes.csv del cliff + sand, filtro robustez n_obs ≥ 5, validación contra Isla 2018, boxplot comparativo, scatter EPR a lo largo de la baseline).

---

## 0. AWEInsh — paridad y análisis de sesgo — **CERRADO** ✓

**Estado:** completado. Resultados en `data/qa/aweinsh_bias.md`, integrados en tesis §8.2.

**Hallazgos:**
- Paridad operativa AWEInsh: 79/95 vs NDWI = **83 %** (suficiente para análisis estadístico).
- Sesgo medio AWEInsh − NDWI ≈ **−10 m** (línea desplazada hacia el mar).
- **Sistemático**, no zona-dependiente: Kruskal-Wallis H=1.657 p=0.437; correlación con distancia r=−0.015 p=0.902.
- AWEInsh es corregible con offset fijo; **no** funciona como proxy de pluma turbia diferencial.
- Aporte empírico al *shoreline indicator problem* (vacío 1 §3.5).

**Script reproducible:** `scripts/aweinsh_bias_analysis.py` (carga comparison_per_transect.csv + transects.geojson, calcula stats por zona + Kruskal-Wallis + correlación distancia, genera figuras boxplot y scatter).

---

## 3. Ablación de super-resolución — **CERRADA** ✓

**Estado:** completada. Resultados consolidados en `data/qa/sr_ablation_unified.md`, integrados en tesis §8.5.

**Hallazgos:** patrón monótono nativo (RMSE 1,78) → bicúbico ×2 (1,85) → CARN ×2 (1,89) → DSen2Net ×4 (1,90) → bicúbico ×4 (1,91). Resultado nulo sobre cinco condiciones; 10 m + sub-píxel satura precisión decadal. Hallazgo colateral: la "menor std intra-zona" del bicúbico ×4 es artefacto de suavizado, no precisión.

**Desviación documentada respecto al plan:** se entrenó CARN localmente desde cero (Wald protocol) en lugar de usar CARN-Evoland preentrenado. Justificación operacional + decisión de mantener metodología consistente con DSen2Net (que tampoco se pudo cargar preentrenado por incompatibilidad estructural). Mencionado en §7.4 y §8.5 como limitación reconocida.

**Línea de continuidad post-defensa:** verificación con CARN-Evoland preentrenado y/o LDSR-S2 (Donike 2025) para discriminar si el techo de precisión observado se debe al dataset de entrenamiento local o es intrínseco al problema. La consistencia entre dos arquitecturas locales sugiere lo segundo, pero queda formalmente abierto.

---

## 3.bis (legacy — texto original del plan, mantenido como histórico)

Item heredado de Phase 3 v2. Lo movemos acá porque desbloquea figuras de §8.5 que hoy están vacías.

**Nota previa — descarte de DSen2:** las pesos pre-entrenadas de Lanaras 2018 (https://github.com/lanha/DSen2) corresponden a la tarea de fusión de bandas 20 m → 10 m, no a SISR 4× (10 m → 2,5 m). La arquitectura `DSen2Net` actual del repo (`src/superres/dsen2.py`) es una variante EDSR custom que no es load-compatible con esos pesos. Documentado en §7.4 y §8.5 como decisión metodológica.

**Modelo principal seleccionado:** **CARN sobre Sen2Venµs** vía Evoland sentinel2_superresolution (Apache-2.0, soporta las 10 bandas multiespectrales incluyendo SWIR1+SWIR2 — necesario para preservar AWEInsh post-SR — factor 2× a 5 m, ejecutable en CPU).

**Modelo secundario opcional:** **LDSR-S2** (OpenSR/ESA) para una mini-comparación cualitativa sobre 10–20 escenas, solo NDWI (no soporta SWIR). Usar solo si Evoland queda funcional y queda margen de tiempo.

### Pasos

1. Instalar Evoland en el venv del proyecto y descargar pesos pre-entrenados (incluidos en el repo, no requieren registro):
   ```bash
   pip install git+https://github.com/Evoland-Land-Monitoring-Evolution/sentinel2_superresolution.git
   ```
2. Crear adaptador `src/superres/carn_evoland.py` con función `apply_carn_evoland(scene_path, out_path)` que envuelva el CLI de Evoland sobre productos L1C/L2A.
3. Crear `config/pipeline_piloto_sr_carn.yaml` con `superresolution: { enabled: true, model: carn_evoland, scale: 2 }`.
4. Tres corridas sobre las mismas 200+ escenas del piloto:
   - A: `superresolution.enabled: false` (nativo 10 m, baseline).
   - B: `superresolution.enabled: true, model: bicubic, scale: 2` (control de upscaling sin información aprendida).
   - C: `superresolution.enabled: true, model: carn_evoland, scale: 2` (modelo principal).
5. Repetir extracción de los 3 índices (NDWI/MNDWI/AWEInsh), cálculo de cambios y validación contra Merlotto en cada una.
6. Reportar en `data/qa/superres_ablation.md`:
   - Tabla EPR por zona × índice × modelo SR.
   - Tabla RMSE vs Merlotto por modelo SR.
   - Tabla ΔEPR transecto-a-transecto entre cada SR y nativo.
7. Statement final: si CARN mejora vs bicúbico ≥0.5 m/año el aporte es real (red agrega información aprendida); si la diferencia es <0.5 m/año el aporte es nulo (sub-píxel sobre 10 m nativo satura la precisión alcanzable a escala decadal). Cualquiera de los dos resultados es publicable; el segundo refuerza el aporte (iv) de la tesis sobre validación bibliográfica.

**Opcional — discusión cualitativa LDSR-S2** (0.5 día extra si hay margen):
- Procesar 10 escenas con LDSR-S2 sobre RGB+NIR (4 bandas).
- Calcular solo NDWI (no soporta MNDWI/AWEInsh por falta de SWIR).
- Inspección visual de líneas + tabla RMSE NDWI-LDSR vs NDWI-CARN vs NDWI-nativo sobre esas 10 escenas.
- Discusión de hallucination en §8.5 con referencia a Donike et al. 2025.

---

## Aportes nuevos para la tesis tras Phase 4

| Sección nueva | Contenido | Origen |
|---|---|---|
| §8.5 | Ablación super-res nativo / bicúbico / CARN-Evoland (+ opcional LDSR-S2) con métrica downstream task-driven | Item 3 |
| §8.6 | Comparación sedimentaria vs acantilado por índice | Item 1 |
| §8.7 | Pipeline cross-sensor con NIR sintético validado | Item 2 |
| §6.4 (nuevo) | Estado del arte NIR-GAN en teledetección | Justificación de item 2 |
| §9 (Conclusión) | Recomendación condicionada al tipo de costa y disponibilidad de bandas | Síntesis 1+2+3 |

---

## Costo estimado

| Item | Días |
|---|---|
| 1. Cliff validation (zona acantilados Necochea) | 1.5 |
| 2. SPOT-5 cross-sensor | 4.5 |
| 3. Super-res ablation | 1 |
| **Total** | **7 días** |

Reducción importante respecto a la versión inicial del plan (era 9.5–11.5 días) por dos cambios: (a) cliff dentro de Necochea elimina nuevo AOI/calibración, (b) SPOT-5 trae NIR real → se elimina toda la rama NIR-GAN.

---

## Aporte para la tesis tras Phase 4 — actualizado

| Sección | Contenido | Origen |
|---|---|---|
| §8.5 | Ablación super-res nativo / bicúbico / CARN-Evoland (+ opcional LDSR-S2) con métrica downstream task-driven | Item 3 |
| §8.6 | Comparación intra-sitio: playa arenosa vs acantilados de loess en Necochea | Item 1 |
| §8.7 | Validación inter-sensor SPOT-5 ↔ S2 con bandas parcialmente compatibles + serie histórica 2002-2015 | Item 2 |
| §6.4 (nuevo) | Estado del arte en armonización inter-sensor (Padró 2017, Roy 2016) | Justificación item 2 |
| §9 | Recomendación condicionada: tipo de costa + sensor + índice | Síntesis 1+2+3 |

---

## Decisiones que quedan abiertas

1. **¿Hay más escenas SPOT-5 disponibles en Geodes para Necochea?** Si sí, descargar 5–10 más para construir serie histórica 2002-2015 (item 2 cambia a serie temporal completa, no solo una escena).
2. **¿La directora prefiere validar la armonización contra Landsat-5 (que sí cubre 2010 con paridad de bandas a S2) en lugar de extrapolar Merlotto?** Si sí, agregar 0.5 día al item 2.
3. **¿Cuenta institucional UNICEN en Geodes?** Para no chocar con cuotas de descarga.
