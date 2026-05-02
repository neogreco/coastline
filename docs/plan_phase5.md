# Phase 5 — Multi-sensor opcional: EODAG + sensores de mayor resolución

**Estado:** **objetivos opcionales** post-Phase 4. Nada de esto bloquea la defensa. Si el tiempo se ajusta, lo que no entre se mueve a §9.3 (trabajo futuro) sin afectar las conclusiones de la tesis.

**Encuadre académico crítico:** la ablación de SR (§8.5) demostró que mayor resolución espacial **no mejora** la detección de línea de costa a escala decadal. Por tanto Phase 5 **no se vende** como "mejor precisión". Se posiciona como:
1. Adquisición unificada y reproducible (EODAG → vacío 8 §3.5).
2. **Validación cruzada independiente** con sensor mejor (control ortogonal del pipeline).
3. **Densificación temporal** para atacar el vacío 7 (aliasing temporal).
4. Detección de microformas no visibles en S2 (uso secundario, opcional).

Orden sugerido: **1 → 2 → 3 → 4**, con criterios de salida claros para abandonar si algo se atasca.

---

## 1. Adaptador EODAG — base de adquisición unificada (0.5–1 día)

**Qué resuelve:** hoy la descarga es híbrida (CoastSat→GEE para S2; formulario web manual para SPOT-5 desde Geodes). EODAG (CNES, Apache 2.0) unifica ~30 proveedores bajo una API Python, encaja con la arquitectura sin tocar el resto del pipeline.

### Tareas

1. `pip install eodag` y configurar credenciales (Copernicus Data Space + Theia/Geodes inicialmente).
2. Crear `src/download/eodag_provider.py`:
   - Función `search(aoi, period, sensor) → list[product]`.
   - Función `download(product, out_dir) → Path`.
   - Mantener el contrato actual del módulo `download` (firmas estables).
3. Adaptador YAML: `download.provider: eodag` como alternativa a `download.provider: gee`.
4. Tests: `tests/test_eodag_provider.py` con stub de respuesta para no chocar contra rate-limits en CI.
5. Documentar en `docs/install.md` qué credenciales se necesitan y cómo registrarse (Copernicus Data Space es gratis sin propuesta).

### Acceptance

- `python -m src.run --config config/pipeline_piloto.yaml --stage download` funciona indistintamente con `provider: gee` o `provider: eodag` produciendo el mismo conjunto de escenas (verificación: diff de listas).
- README muestra ejemplo mínimo de descarga S2 vía EODAG en 5 líneas.

### Aporte para la tesis

§7.2 (Adquisición) menciona EODAG como capa de abstracción que permite intercambiar proveedores sin afectar el resto del pipeline. Suma al vacío 8 (benchmark abierto reproducible).

---

## 2. SPOT-5 vía EODAG — automatizar lo manual (0.5 día)

**Pre-requisito:** item 1 cerrado.

1. Configurar provider Geodes en EODAG.
2. Migrar el caso SPOT-5 (la escena 2010-12-04 que ya tenés) a una corrida automatizada vía EODAG.
3. Documentar en `docs/genera_spot5.md` el procedimiento reproducible (análogo al `genera_mareas_quequen.md`).

### Acceptance

Una sola línea de comando descarga la escena SPOT-5 desde Geodes sin intervención web. Procedimiento replicable para futuros usuarios del repo.

### Aporte para la tesis

Refuerza §8.7 (cross-sensor SPOT-5). Convierte un paso manual en parte del pipeline reproducible.

---

## 3. Planet PER — densificación temporal (1.5–2 días + tiempo de aprobación)

**Qué resuelve:** la revisita Sentinel-2 (5 días) sub-muestrea la variabilidad real de la línea de costa (vacío 7 §3.5). Planet PlanetScope tiene **revisita diaria**, 3 m MS (RGB+NIR+RedEdge). El programa Planet Education and Research Program (PER) provee acceso gratuito a investigadores con propuesta de investigación aprobada.

### Tareas

1. **Aplicación Planet PER (semana 1, ~30 min de trabajo):**
   - Sitio: https://www.planet.com/markets/education-and-research/
   - Documentación a presentar: resumen de tesis (1 página), institución (UNICEN), email académico, justificación del uso (densificación temporal de monitoreo costero).
   - Tiempo de review: 2–4 semanas. **Aplicar lo antes posible** para no bloquear.
2. **Adaptador EODAG-Planet** (0.5 día, cuando llegue la API key):
   - Configurar Planet provider en EODAG.
   - Test de descarga sobre 1 mes (~30 escenas Necochea).
3. **Análisis de aliasing temporal** (1 día):
   - Seleccionar 1 evento de tormenta documentado (verificar registro meteorológico SMN para Necochea-Quequén 2022–2024).
   - Procesar serie diaria Planet ±15 días alrededor del evento.
   - Comparar con la serie S2 en la misma ventana (revisita 5 días).
   - Reportar en `data/qa/temporal_aliasing.md`: amplitud de la variabilidad real (Planet) vs amplitud capturada por S2; cuantificación del sesgo de aliasing en m/año si se promedia.
4. **Plot final** (`data/qa/figuras/aliasing_storm_event.png`): serie temporal Planet daily vs S2 5-day sobre 1 transecto representativo, con el evento de tormenta marcado.

### Acceptance

- Tabla con desviación estándar diaria (Planet) vs muestreada cada 5 días (S2 simulada) sobre el mismo período.
- Statement explícito sobre la magnitud del aliasing: por ejemplo, *"S2 captura el 65 % de la variabilidad real medida por Planet daily; el error de aliasing por evento de tormenta promedia X m"*.

### Aporte para la tesis

**Sección nueva §8.8 — Caracterización del aliasing temporal mediante Planet daily.** Resuelve parcialmente el vacío 7 §3.5 con dato cuantitativo, no solo discusión teórica. Es publicable como nota técnica independiente.

### Riesgo

Planet PER puede demorar la aprobación o requerir aclaraciones. Mitigación: aplicar inmediatamente y mientras tanto avanzar con items 1 y 2.

---

## 4. Pléiades vía ESA Third Party Mission — control ortogonal único (opcional, 1.5 días + tiempo de aprobación)

**Qué resuelve:** validación independiente de las líneas Sentinel-2 con sensor de muy alta resolución (0.5 m PAN, 2 m MS) sobre fechas puntuales.

### Tareas

1. Aplicación ESA TPM (https://earth.esa.int/eogateway/missions/pleiades): propuesta breve de investigación, ~2-3 meses de aprobación.
2. Si se aprueba: bajar 2-3 escenas Pléiades sobre Necochea contemporáneas con S2 (±1 día).
3. Procesar con el pipeline (loader específico para Pléiades, ~0.5 día) — incluir ortorectificación con DEM si es nivel 1A.
4. Comparar línea Pléiades vs S2 sobre las fechas pareadas, reportar discrepancia transecto a transecto en `data/qa/cross_sensor_pleiades.md`.

### Acceptance

Tabla de validación con N transectas, mean diff y RMSE Pléiades-S2 por zona, confirmando o cuestionando la precisión sub-píxel de S2.

### Riesgo

Aprobación lenta; puede no llegar a tiempo de defensa. Si no llega, se documenta como aplicación enviada y queda en §9.3 trabajo futuro.

---

## Aporte conjunto a la tesis

| Sección | Contenido | Origen |
|---|---|---|
| §7.2 | EODAG como capa de adquisición unificada | Item 1 |
| §8.7 | SPOT-5 cross-sensor automatizado vía EODAG | Items 1 + 2 |
| §8.8 (nueva) | Caracterización del aliasing temporal con Planet daily | Item 3 |
| §8.9 (nueva, opcional) | Validación ortogonal Pléiades vs S2 | Item 4 |
| §9.3 | Cierre parcial vacíos 7 y 8 | Items 3 y 1 |

---

## Costo estimado y orden de prioridad

| Item | Días | Riesgo | Prioridad |
|---|---:|---|---|
| 1. EODAG core | 0.5–1.0 | Bajo | Alta |
| 2. SPOT-5 vía EODAG | 0.5 | Bajo | Alta |
| 3. Planet PER + aliasing | 1.5–2.0 + 2-4 sem aprobación | Medio (review) | **Alta** (game changer académico) |
| 4. Pléiades ESA TPM | 1.5 + 2-3 meses aprobación | Alto (timing) | Media |
| **Total ejecutable** | **3.5–5 días** | | |

**Recomendación:**
- **Aplicar Planet PER y ESA TPM ahora**, sin esperar a empezar Phase 5. La burocracia corre en paralelo.
- Mientras tanto, **ejecutar items 1 y 2** (EODAG core + SPOT-5 automatización) que son inmediatos y no dependen de aprobaciones externas.
- Item 3 arranca cuando llegue la API key Planet.
- Item 4 entra solo si ESA aprueba antes de la defensa; si no, queda como aplicación documentada en §9.3.

---

## Criterio de abandono

Cualquier item puede abandonarse sin afectar las conclusiones de Phase 4 si:
- Item 1: EODAG choca con problema de credenciales no resoluble en 1 día → mantener CoastSat→GEE para S2, dejar EODAG como trabajo futuro (§9.3).
- Item 3: Planet PER no aprobado a 3 semanas de la defensa → documentar la aplicación enviada en §9.3, sin §8.8.
- Item 4: ESA TPM no aprobado para la defensa → §9.3 con la aplicación enviada.

**No defender** ningún resultado parcial sin la corrida completa correspondiente. Mejor decir "trabajo en curso" que mostrar números a medio cocinar.

---

## Decisiones que necesitan input antes de arrancar

1. ¿Tenés cuenta institucional UNICEN para acceder a Geodes con cuota mayor que la pública? (afecta items 2 y 4).
2. ¿Email académico válido para aplicación Planet PER y ESA TPM? (institucional pesa más que personal en el review).
3. ¿La directora tiene contacto previo con CNES o ESA que pueda acelerar la aprobación de Pléiades?
