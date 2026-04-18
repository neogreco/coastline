# Análisis espacio-temporal de la línea de costa — Necochea/Quequén

Sistema semiautomático para extraer y comparar la línea de costa a partir de imágenes satelitales multiespectrales (Landsat 5/7/8/9 + Sentinel-2), con módulo opcional de super-resolución y comparación de índices espectrales (NDWI / MNDWI / AWEInsh).

**Tesis:** Ing. de Sistemas — UNICEN (Tandil).
**Alumno:** Emiliano Matías Greco · **Directora:** Paula Tristán.
**Área de estudio:** Necochea–Quequén (Buenos Aires, AR). AOI en `data/aoi/necochea_coast.geojson`.

## Base

Este proyecto **extiende** [CoastSat](https://github.com/kvos/CoastSat) (Vos et al. 2019, UNSW). CoastSat provee descarga vía GEE, preprocesamiento, extracción sub-píxel y análisis de transectas. Nuestras extensiones:

1. **Super-resolución** sobre Sentinel-2 (10 m → ~2,5 m perceptual) con validación cuantitativa del sesgo introducido en la línea de costa.
2. **Comparación sistemática** de NDWI vs MNDWI vs AWEInsh en la misma área, cuantificando RMSE entre líneas extraídas.
3. **Análisis específico del muelle:** transectas agrupadas *upstream* / *downstream* de la estructura para cuantificar acreción/erosión diferencial.
4. **Validación independiente** contra Merlotto et al. (2014) e Isla et al. (2009).

## Estructura

```
src/
  download/     # wrapper sobre coastsat.SDS_download (GEE)
  preprocess/   # cloud mask, coregistración, armonización L↔S2
  superres/     # modelos ML de super-resolución S2
  indices/      # NDWI, MNDWI, AWEInsh
  shoreline/    # extracción sub-píxel, vectorización
  changes/      # transectas, NSM, EPR, DSAS-like
  validation/   # métricas, comparación con bibliografía
data/{aoi,raw,interim,processed}
outputs/{shorelines,figures,reports}
config/pipeline.yaml
notebooks/
tests/
```

## Estado

- [ ] Fork/integración de CoastSat
- [ ] Descarga masiva L5/7/8/9 + S2 para el AOI (1984–2026)
- [ ] Pipeline MNDWI + Otsu + sub-píxel
- [ ] Módulo super-resolución
- [ ] Comparación NDWI/MNDWI/AWEInsh
- [ ] Transectas + NSM/EPR
- [ ] Análisis efecto muelle
- [ ] Validación cruzada
