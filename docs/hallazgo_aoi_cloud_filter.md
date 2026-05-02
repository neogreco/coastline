# Hallazgo: sesgo del filtro de nubes por escena completa en AOIs pequeños

**Fecha de descubrimiento:** 2026-05-01
**Etapa del pipeline:** Descarga — integración CoastSat/GEE
**Contexto:** detectado al ampliar el estudio a Barranca de los Lobos (AOI ~7 km de costa)

---

## Descripción del problema

CoastSat filtra escenas Sentinel-2 durante la descarga usando la propiedad de metadatos
`CLOUDY_PIXEL_PERCENTAGE` del producto `S2_SR_HARMONIZED`. Este valor es calculado por ESA
sobre el **tile S2 completo (100×100 km)**.

Para un AOI pequeño (7 km de línea de costa), ese porcentaje no es representativo de la
cobertura nubosa sobre la zona de estudio. Escenario observado en la primera descarga sobre
Barranca de los Lobos (agosto–diciembre 2024):

| Escena | `CLOUDY_PIXEL_PERCENTAGE` (tile 100×100 km) | Cobertura real sobre AOI |
|---|---|---|
| 2024-08-XX | ~3% | 100% nublado |
| 2024-09-XX | ~1% | 100% nublado |

Ambas escenas pasaron el filtro `max_cloud_pct: 5` en GEE y se descargaron completas.
Habrían sido rechazadas correctamente por `filter_scenes()` en el stage de preprocess,
pero el costo de descarga ya estaba pagado.

### Por qué los AOIs pequeños son más vulnerables

Un tile S2 tiene 100 km de lado → área ≈ 10.000 km². El AOI de Barranca de los Lobos
es una franja costera de ~7 km × ~1 km ≈ 7 km². Incluso el 0.07% de cobertura nubosa
del tile puede cubrir el AOI completo si las nubes están posicionadas sobre la costa.

En Necochea el problema es menos visible porque:
- Serie temporal más larga (2015–2026, ~200 escenas) amortigua los falsos positivos
- Los rechazos de `filter_scenes()` en preprocess ya los eliminan silenciosamente
- La descarga se hizo una sola vez y no se notó el desperdicio

---

## Relación con el hallazgo previo QA60

Este problema es **distinto pero complementario** al documentado en
[hallazgo_qa60_cloud_masking.md](hallazgo_qa60_cloud_masking.md):

| | Hallazgo QA60 (2026-04-19) | Este hallazgo (2026-05-01) |
|---|---|---|
| **Capa afectada** | Stage preprocess | Stage download |
| **Causa raíz** | QA60 no detecta nubes sobre agua costera | `CLOUDY_PIXEL_PERCENTAGE` no es AOI-específico |
| **Consecuencia** | Escenas nubladas llegan al pipeline | Escenas nubladas se descargan en vano |
| **Solución** | Heurístico espectral post-descarga | Query GEE sobre el AOI + limpieza post-descarga |

El filtro spectral de preprocess actuaba como red de seguridad para ambos problemas.
La mejora en download reduce el desperdicio de transferencia sin alterar esa red.

---

## Solución implementada

### Mecanismo en `src/download/gee.py`

Se agrega un paso opcional controlado por `download.aoi_cloud_filter: true` en el YAML.

**Fase 1 — Pre-identificación (antes de la descarga):**
```python
# Query GEE ligera sin transferencia de datos de imagen
col = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
       .filterDate(start, end).filterBounds(aoi))

def aoi_cloud_frac(img):
    qa60 = img.select("QA60")
    cloud = (qa60.bitwiseAnd(1 << 10)
               .Or(qa60.bitwiseAnd(1 << 11))
               .unmask(0).rename("cloud"))
    stats = cloud.reduceRegion(
        reducer=ee.Reducer.mean(), geometry=aoi, scale=60,
        maxPixels=1e7, bestEffort=True
    )
    return img.set("aoi_cloud_pct", ee.Number(stats.get("cloud")).multiply(100))

bad_dates = (col.map(aoi_cloud_frac)
               .filter(ee.Filter.gt("aoi_cloud_pct", max_cloud_pct))
               .aggregate_array("date_str").getInfo())
```

La fase 1 no descarga imágenes: `reduceRegion` sobre QA60 (60m resolución) es una
operación de metadatos que GEE resuelve del lado del servidor.

**Fase 2 — Limpieza post-descarga:**

CoastSat descarga todo normalmente. Después, se borran los `.tif` de las fechas nubladas
de los subdirectorios `ms/`, `swir/` y `mask/`.

**Clave: los archivos `.txt` en `meta/` se dejan intactos.**

CoastSat usa esos `.txt` para determinar qué ya está descargado. Al mantenerlos:
- Próximos runs con `force_redownload: false` detectan la fecha como "ya descargada"
- No se re-descarga la imagen nublada
- `filter_scenes()` en preprocess no ve el `_ms.tif` (no existe) y simplemente omite esa fecha

### Configuración

```yaml
# config/pipeline_piloto_cliffs.yaml
download:
  force_redownload: false
  aoi_cloud_filter: true   # habilitado para AOIs pequeños
```

No está habilitado en `pipeline_piloto.yaml` (Necochea) porque la descarga original ya está
completa y los rechazos son manejados por `filter_scenes()`. Activarlo en pipelines con
descarga ya finalizada no tendría efecto.

---

## Bug colateral corregido

Al implementar esta feature se identificó que `build_coastsat_inputs()` en `gee.py` tenía
`sitename: str = "necochea"` como parámetro con valor por defecto hardcodeado. Esto hacía
que todas las descargas (independientemente del AOI) se guardaran en `raw/necochea/`,
lo que hubiera causado que los datos de Barranca de los Lobos pisaran o se mezclaran con
los de Necochea.

**Corrección:** `sitename` ahora se deriva del nombre del geojson del AOI:
```python
sitename = Path(cfg.aoi.geojson).stem.replace("_coast", "")
# necochea_coast.geojson  → "necochea"
# barranca_los_lobos.geojson → "barranca_los_lobos"
```

Consistente con `_site_name(cfg)` que ya usaba `run.py` para el stage de preprocess.

---

## Limitaciones conocidas

1. **La fase 1 no evita la descarga:** CoastSat descarga primero, luego se limpian los
   archivos. El ancho de banda gastado en la descarga inicial de escenas malas no se recupera.
   En futuras mejoras, se podría filtrar antes usando una integración directa con la API de GEE
   sin pasar por CoastSat (requeriría reescribir el stage de descarga).

2. **Múltiples tiles por fecha:** si un AOI está en la intersección de dos tiles S2 y uno
   está nublado pero el otro está limpio, la fecha se marca como mala para ambos. Improbable
   para un AOI lineal de costa, pero posible en AOIs grandes o en bordes de tile.

3. **QA60 en fase 1 vs heurístico espectral en preprocess:** la fase 1 usa QA60 (con sus
   limitaciones conocidas, ver hallazgo previo). Podría subestimar nubes sobre agua costera.
   Resultado: algunas fechas nubladas "escapan" del pre-filtro pero son atrapadas por
   `filter_scenes()` en preprocess. La red de seguridad sigue activa.

4. **Solo Sentinel-2:** la lógica de `QA60` y la colección `S2_SR_HARMONIZED` son específicas
   de S2. Para Landsat habría que adaptar la query a las bandas QA correspondientes.

---

## Impacto esperado en Barranca de los Lobos

- Periodo: agosto–diciembre 2024 (5 meses)
- Escenas candidatas S2: ~10–15 (sampling mensual con `max_cloud_pct: 5`)
- Estimación de escenas descartadas sin esta mejora: 2–5 por mes de alta nubosidad
- Esperado útil después del filtro AOI: ≥ 1 escena/mes para los 5 meses

Los resultados reales se registrarán en `data/cliffs/qa/valid_scenes.csv` una vez que
se complete la descarga y el preprocess.

---

## Referencias

- Vos, K., Splinter, K. D., Harley, M. D., Simmons, J. A., & Turner, I. L. (2019).
  CoastSat: A Google Earth Engine-enabled Python toolkit to extract shorelines from
  publicly available satellite imagery. *Environmental Modelling & Software*, 122, 104528.
  DOI: [10.1016/j.envsoft.2019.104528](https://doi.org/10.1016/j.envsoft.2019.104528)

- Coluzzi et al. (2018). Ver [hallazgo_qa60_cloud_masking.md](hallazgo_qa60_cloud_masking.md).

- ESA (2021). *Sentinel-2 MSI Level-2A Algorithm Overview.*
  [sentinel.esa.int](https://sentinel.esa.int/web/sentinel/technical-guides/sentinel-2-msi/level-2a/algorithm)
  — Definición oficial de `CLOUDY_PIXEL_PERCENTAGE` (calculado sobre el tile completo).
