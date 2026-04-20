# Resultados del piloto — S2 · Necochea/Quequén · 2022-2024

## Configuración

- **Sensor**: Sentinel-2 SR Harmonized (EPSG:32721, 10 m/px)
- **Período**: 2022-01-01 → 2024-01-01 (extendido hasta 2024-12-20 en la descarga)
- **Índice principal**: MNDWI
- **Umbral de nubes**: 15 %
- **Config**: `config/pipeline_piloto.yaml`

---

## 1. Preprocesamiento

| Paso | Resultado |
|---|---|
| Escenas descargadas | 338 |
| Rechazadas por nubes | 104 (31 %) |
| Válidas | 234 (69 %) |
| Rango de fechas válidas | 2022-01-05 → 2024-12-20 |
| Coregistración | activa (phase cross-correlation NIR) |
| Armonización inter-sensor | desactivada (piloto solo S2) |

La máscara espectral es la principal fuente de rechazo: la heurística (Red > 1800, NIR > 1200, Blue ≥ Green × 0.85) rechaza escenas con brillo superficial alto (sedimentos en suspensión, espuma), que en Necochea son frecuentes en invierno.

---

## 2. Extracción de línea de costa

| Índice | Líneas extraídas | Notas |
|---|---|---|
| MNDWI | 234 | índice principal |
| NDWI | 227 | 7 fechas sin convergencia Otsu |
| AWEInsh | 0 | requiere SWIR2 — S2 no la provee |

- **Longitud media por escena**: ~24 km
- **Umbral Otsu**: varía por fecha (típicamente −0.05 a +0.15 para MNDWI)
- **Parámetros**: smoothing 20 m, min_length 200 m

---

## 3. Análisis de cambios

### Limitación de la baseline

La baseline para generar transectas se extrae automáticamente del primer GeoJSON como el segmento más largo del `unary_union`. En este piloto ese segmento tiene **750 m**, cubriendo solo la zona `upstream_muelle` (0–1500 m del plan). Las zonas `muelle` y `downstream_muelle` no tienen transectas.

**Causa**: las líneas de costa extraídas son MultiLineString (muchos segmentos discontinuos). El más largo (~750 m) representa la playa principal al norte del muelle, pero no incluye las zonas sur.

**Solución planificada**: usar una baseline manualmente digitalizada como línea de referencia continua para las 4.2 km del AOI.

### Métricas obtenidas (16 transectas · zona upstream_muelle)

| Métrica | Media | Std | Mín | Máx |
|---|---|---|---|---|
| n_obs (escenas por transecta) | 192 | — | 134 | 215 |
| NSM (m) | −49.0 | 19.0 | — | — |
| EPR (m/año) | −16.6 | 6.5 | −27.3 | −5.0 |

**Interpretación**: todas las transectas del upstream muestran erosión neta en el período 2022-2024. La señal es consistente (bajo coeficiente de variación), lo que sugiere que no es ruido aleatorio.

---

## 4. Comparación de índices

Solo MNDWI vs. NDWI (AWEInsh sin datos en S2).

| Par | RMSE (m) | Distancia media (m) | n observaciones |
|---|---|---|---|
| MNDWI vs NDWI | 159.5 | 134.1 | 2 569 |

Diferencia muy alta, consistente con la literatura:
- NDWI usa NIR: más sensible a material particulado en suspensión.
- MNDWI usa SWIR1: más robusto frente a sedimentos y turbidez costera.
- En zonas con influencia fluvial (desembocadura del Quequén), la diferencia entre índices es mayor.

**Implicación para la tesis**: MNDWI es el índice más adecuado para Necochea. La comparación tri-índice completa (incluyendo AWEInsh) requiere la corrida con Landsat.

---

## 5. Validación

Comparación EPR medio por zona vs. Merlotto et al. 2014:

| Zona | Nuestro EPR (m/año) | Referencia (m/año) | Diferencia |
|---|---|---|---|
| upstream_muelle | −16.6 | −1.8 | −14.8 |

- **RMSE**: 14.8 m/año
- **Distancia media**: 14.8 m/año

La discrepancia es alta. Posibles causas:
1. **Período corto**: 3 años vs. décadas en la referencia — la variabilidad interanual domina sobre la tendencia secular.
2. **Eventos extremos**: el período 2022-2024 puede incluir tormentas o El Niño con impacto excepcional.
3. **Baseline incompleta**: las zonas con comportamiento más estable (muelle, downstream) no están cubiertas, sesgando la media.

La validación será más robusta una vez que se cuente con la serie 1984-2026.

---

## 6. Próximos pasos

1. **Baseline manual**: digitalizar una línea de referencia continua de 4.2 km que incluya las tres zonas del muelle.
2. **Corrida masiva**: `pipeline.yaml` con L5/7/8/9 + S2 para el período completo 1984-2026.
3. **Comparación tri-índice**: con Landsat disponible, incluir AWEInsh.
4. **Super-resolución**: evaluar DSen2 sobre S2 y medir impacto en la posición de la línea.
