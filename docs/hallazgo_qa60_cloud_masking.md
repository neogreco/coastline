# Hallazgo: falla sistemática de QA60 en imágenes costeras S2

**Fecha de descubrimiento:** 2026-04-19
**Etapa del pipeline:** Paso 0 — Verificación del filtro de nubes
**Impacto:** 60 de 224 escenas (27%) descartadas retroactivamente

---

## Descripción del problema

CoastSat filtra escenas Sentinel-2 durante la descarga usando `max_cloud_cover` sobre la banda **QA60**
(bit de nubes opacas + cirrus del producto `S2_SR_HARMONIZED`).
El filtro GEE descartó escenas con cobertura QA60 > 15% antes de guardarlas en disco.

Sin embargo, al auditar las 224 escenas descargadas verificamos visualmente que **un subconjunto
significativo presentaba cobertura nubosa real alta (≥ 20–100%) a pesar de que QA60 reportaba 0%**.
Ejemplo confirmado visualmente: `2022-03-19` con `cc_mask = 0.0%` pero nubes claramente visibles
en la composición RGB.

---

## Por qué falla QA60 — respaldo bibliográfico

QA60 es una máscara binaria generada por el procesador Sen2Cor (Louis et al., 2016).
Sus limitaciones han sido documentadas en literatura peer-reviewed:

**Coluzzi, R., Imbrenda, V., Lanfredi, M., & Simoniello, T. (2018).**
"A first assessment of the Sentinel-2 level 1-C cloud mask product to support informed surface analyses."
*Remote Sensing of Environment*, 217, 426–443.
DOI: [10.1016/j.rse.2018.08.009](https://doi.org/10.1016/j.rse.2018.08.009)

> *Conclusión principal del paper:* "The ESA algorithm systematically underestimates clouds
> across various biogeographic scenarios." Los errores de omisión son especialmente altos en
> regiones de baja cobertura vegetal y en áreas costeras/acuáticas.

El mecanismo de la falla: QA60 usa umbrales radiométricos sobre las bandas 1 (aerosoles) y 12
(SWIR) para nubes opacas, y la banda 10 (cirrus) para cirrus. Sobre agua costera:
- El bajo contraste entre agua brillante (espuma, sedimento) y nubes delgadas hace que los
  umbrales de Sen2Cor fallen con frecuencia.
- Las nubes semi-transparentes y la bruma marina no activan los bits de QA60.

La comparación de múltiples algoritmos de detección de nubes para Sentinel-2 fue evaluada en:

**Skakun, S., Wevers, J., Brockmann, C., et al. (2022).**
"Cloud Mask Intercomparison eXercise (CMIX): An evaluation of cloud masking algorithms for
Landsat 8 and Sentinel-2."
*Remote Sensing of Environment*, 274, 112990.
DOI: [10.1016/j.rse.2022.112990](https://doi.org/10.1016/j.rse.2022.112990)

> Los algoritmos basados solo en QA60/QA band (incluyendo el de ESA) obtuvieron la peor performance
> entre los 10 algoritmos evaluados, con accuracy entre 80–89%. s2cloudless y Fmask están entre
> los mejores en el estudio comparativo.

---

## Solución implementada: detección espectral propia

Se implementó un estimador de cobertura nubosa basado en los valores de reflectancia de la imagen,
sin depender de QA60. La lógica se aloja en `src/preprocess/cloud_mask.py`.

### Principio físico (bien establecido en teledetección)

La distinción espectral nube/agua se basa en propiedades físicas conocidas:

| Feature | Agua clara | Agua turbia costera | Nube |
|---|---|---|---|
| Rojo (B4, ~665 nm) | bajo | bajo–medio | **alto** |
| NIR (B8, ~842 nm) | **muy bajo** | bajo | **alto** |
| Blue/Green ratio | alto | variable | ≥ 0.85 |

El criterio NIR es el más robusto: el agua absorbe fuertemente en NIR incluso cuando es turbia
(efecto bien documentado desde Kirchhof et al. 2010; usado en todos los índices NDWI/MNDWI).

### Algoritmos de referencia con base en la literatura

El principio de usar umbrales espectrales en visible + NIR para separar nubes de agua está
documentado en:

- **Fmask** (Zhu & Woodcock, 2012; Zhu et al., 2015): usa umbrales de reflectancia TOA en bandas
  visible e infrarrojo para clasificar nubes, sombras y agua. Adaptado para S2 en QA4EO.
- **s2cloudless** (Sentinel Hub): clasificador LightGBM entrenado con 10 bandas S2, validado
  internacionalmente en CMIX 2022. Disponible como librería Python: `pip install s2cloudless`.

### Umbrales implementados en este proyecto

> ⚠️ **Nota metodológica importante:** Los umbrales numéricos utilizados fueron **derivados
> empíricamente** sobre el dataset de Necochea 2022–2024, no extraídos directamente de un paper.
> Se calibraron inspeccionando los valores de reflectancia de escenas nubladas vs. escenas limpias
> del propio dataset (ver análisis en `scripts/audit_nubes.py`).

```python
# Valores uint16, S2_SR_HARMONIZED (reflectancia TOA × 10000)
# Calibrados sobre ~20 escenas de referencia del AOI Necochea
RED_MIN  = 1800   # empírico: separa agua costera de nubes cúmulus
NIR_MIN  = 1200   # empírico: excluye agua turbia (NIR agua < 1000 típicamente)
BLUE_OVER_GREEN = 0.85  # empírico: descarta bruma (alta en azul pero baja en rojo/NIR)
```

Un píxel se clasifica como nube si: `Red > 1800 AND NIR > 1200 AND Blue ≥ Green × 0.85`

**Limitación conocida:** estos umbrales están ajustados al AOI y sensor específicos.
Si se cambia el sitio, el sensor, o la escala de reflectancia, deben re-calibrarse o reemplazarse
por un método estándar como s2cloudless (recomendado para trabajo futuro).

---

## Resultados sobre el dataset piloto (224 escenas, 2022–2024)

| | cc_mask (QA60) | cc_spectral (este trabajo) |
|---|---|---|
| Media | 0.6% | 22.9% |
| Máximo | 97.5% | 100.0% |
| Escenas > 15% | 2 | 60 |
| Escenas con QA60-miss > 10pp | — | **58** |

**58 escenas adicionales** con nubes no detectadas por QA60, incluyendo 18 con cobertura espectral
al 100%.

### Escenas válidas retenidas

- Total: **164 de 224** (73%)
- Cobertura temporal: **100% de los meses** mantienen ≥ 1 escena válida
- Cobertura mensual media: **6.8 escenas/mes** (vs 9.3 antes del filtro)

---

## Integración en el pipeline

La etapa `preprocess` de `src/run.py` llama a `filtrar_escenas()` de `cloud_mask.py`:

```bash
python -m src.run --config config/pipeline_piloto.yaml --etapa preprocess
# → data/qa/escenas_validas.csv  (164 válidas, 60 rechazadas)
```

Las etapas posteriores (`indices`, `shoreline`, `changes`) deben leer `escenas_validas.csv`
y procesar solo las filas con `status == "valida"`.

---

## Trabajo futuro: mejorar CoastSat con s2cloudless

El filtro actual es un post-proceso sobre imágenes ya descargadas.
La mejora recomendada es incorporar detección de nubes upstream, reemplazando QA60 por
**s2cloudless** en la integración CoastSat-GEE.

```python
# Reemplazo sugerido en el script GEE de CoastSat:
# En lugar de: .filter(ee.Filter.lte('CLOUDY_PIXEL_PERCENTAGE', max_cloud_cover))
# Usar s2cloudless vía Sentinel Hub API o el producto cloud_probability disponible en GEE:
# COPERNICUS/S2_CLOUD_PROBABILITY
```

Opciones documentadas:
1. **s2cloudless** — mejor performance en CMIX 2022, disponible en GEE como colección separada.
2. **SCL (Scene Classification Layer)** — incluida en `S2_SR_HARMONIZED`, más detallada que QA60
   pero también con problemas sobre agua.
3. **Fmask** — robusto, disponible como librería Python.

---

## Referencias

### Literatura peer-reviewed citada

| Cita | DOI | Uso en este trabajo |
|---|---|---|
| Coluzzi et al. (2018). *Remote Sensing of Environment*, 217, 426–443. | [10.1016/j.rse.2018.08.009](https://doi.org/10.1016/j.rse.2018.08.009) | Evidencia de falla sistemática de QA60 |
| Skakun et al. (2022). *Remote Sensing of Environment*, 274, 112990. (CMIX) | [10.1016/j.rse.2022.112990](https://doi.org/10.1016/j.rse.2022.112990) | Comparativa de algoritmos; s2cloudless recomendado |
| Vos et al. (2019). *Environmental Modelling & Software*, 122, 104528. | [10.1016/j.envsoft.2019.104528](https://doi.org/10.1016/j.envsoft.2019.104528) | CoastSat: pipeline base de este proyecto |
| Zhu & Woodcock (2012). *Remote Sensing of Environment*, 118, 83–94. | [10.1016/j.rse.2011.10.028](https://doi.org/10.1016/j.rse.2011.10.028) | Fmask: fundamento de detección espectral nube/agua |
| Zhu et al. (2015). *Remote Sensing of Environment*, 159, 269–277. | [10.1016/j.rse.2014.12.014](https://doi.org/10.1016/j.rse.2014.12.014) | Fmask v3.0 para Landsat 8 y Sentinel-2 |

### Documentación técnica

- Louis, J. et al. (2016). *Sentinel-2 Sen2Cor: L2A Processor for Users.* Living Planet Symposium 2016, ESA SP-740. Bibcode: 2016ESASP.740E..91L. [DLR elib](https://elib.dlr.de/107381/) — Documentación del procesador que genera QA60.
- Sentinel Hub (2020). *s2cloudless cloud detector.* [github.com/sentinel-hub/sentinel2-cloud-detector](https://github.com/sentinel-hub/sentinel2-cloud-detector) — Algoritmo recomendado para reemplazar QA60 en trabajo futuro.
