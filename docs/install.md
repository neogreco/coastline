# Instalación

## 1. Entorno Python

```bash
cd /ruta/al/proyecto
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Verificar:
```bash
python -c "import geopandas, shapely, rasterio, torch, cv2; print('dependencias OK')"
```

## 2. CoastSat

CoastSat no es un paquete pip estándar. Hay que clonarlo y registrarlo en el path del venv:

```bash
git clone https://github.com/kvos/CoastSat.git external/CoastSat

# Registrar en el venv (con el venv activo)
SITE=$(python -c "import site; print(site.getsitepackages()[0])")
echo "$(pwd)/external/CoastSat" > "$SITE/coastsat.pth"
```

Verificar:
```bash
python -c "import coastsat; print('CoastSat OK')"
```

## 3. Google Earth Engine

1. Crear cuenta en https://earthengine.google.com/
2. Crear proyecto en Google Cloud Console y habilitar la Earth Engine API.
3. Autenticarse:
   ```bash
   earthengine authenticate --auth_mode=gcloud
   ```
4. Verificar:
   ```bash
   python -c "import ee; ee.Initialize(project='tu-proyecto-gcp'); print('GEE OK')"
   ```

## 4. Corrección mareal — tabla SHN (recomendado para el piloto)

El módulo `src/tides/` acepta una tabla de predicciones de marea en formato CSV.
La fuente oficial para Quequén es el **SHN (Servicio de Hidrografía Naval, AR)**.

### 4a. Descargar predicciones del SHN

1. Ingresar a https://www.hidro.gov.ar/ → Tablas de Marea → Puerto Quequén.
2. Seleccionar el período 2022-01-01 / 2024-12-31, formato horario.
3. Exportar o copiar los datos y guardar en `data/external/tides_quequen.csv`.

El archivo debe tener exactamente estas columnas (sin espacios extra):

```
datetime,height_m
2022-01-01T00:00:00,0.42
2022-01-01T01:00:00,0.61
2022-01-01T02:00:00,0.78
...
```

- `datetime`: ISO-8601 (YYYY-MM-DDTHH:MM:SS), zona horaria local AR (UTC-3).
- `height_m`: altura en metros sobre el cero hidrográfico local.

> **Nota sobre el cero de referencia**: el SHN usa cero hidrográfico (aprox. LMSL − 0.5 m
> para Quequén). Si `reference_level_m: 0.0` en el YAML corresponde al NMM, ajustar el
> CSV restando el offset, o cambiar `reference_level_m` al valor correspondiente.

### 4b. Alternativa: FES2014 (modelo global)

Requiere `pyfes` (no está en PyPI) y los datos FES2014 de Aviso+.

```bash
# Instalar pyfes (desde el fork de CoastSat o compilar desde fuentes)
pip install git+https://github.com/kvos/pyfes.git

# Descargar los datos FES2014 de https://www.aviso.altimetry.fr/
# y configurar en el YAML:
```

```yaml
tide:
  enable: true
  source: fes2014
  fes_config_path: data/external/fes2014/ocean.ini
  beach_slope: 0.025
  reference_level_m: 0.0
```

### 4c. Verificar la corrección mareal

```bash
source .venv/bin/activate
pytest tests/test_tides.py -v   # debe pasar 16 tests
```

Ejecutar stage de corrección:
```bash
# Activar tide.enable: true en config/pipeline_piloto.yaml
python -m src.run --config config/pipeline_piloto.yaml --stage tide --dry-run
# Si el dry-run no reporta errores:
python -m src.run --config config/pipeline_piloto.yaml --stage tide
```

Los archivos corregidos se escriben en `data/processed/shorelines_corrected/`.
Luego correr `--stage changes` para que use las líneas corregidas.

## 5. Super-resolución DSen2 (opcional)

El módulo `src/superres/` funciona sin pesos entrenados usando upsampling bicúbico
como fallback. Para usar el modelo DSen2 real:

### 5a. Descargar pesos preentrenados

```bash
# Crear directorio para modelos (ignorado por .gitignore)
mkdir -p models

# Descargar desde el repositorio oficial de Lanaras et al. 2018
# URL: https://github.com/lanha/DSen2 → sección "Pretrained models"
# Guardar el archivo .pth como:
# models/dsen2_s2_weights.pth
```

### 5b. Activar en el YAML

```yaml
superresolution:
  enabled: true
  model: dsen2
  factor: 4
  weights_path: models/dsen2_s2_weights.pth
```

Si los pesos no están disponibles, el pipeline cae automáticamente a bicúbico con un
aviso en el log — no interrumpe la ejecución.

### 5c. Verificar

```bash
pytest tests/test_superres.py -v   # debe pasar 8 tests

# Corrida de prueba (bicúbica, sin pesos requeridos)
# superresolution.enabled: true, model: bicubic
python -m src.run --config config/pipeline_piloto.yaml --stage superres --dry-run
```

## 6. Verificación completa del entorno

```bash
source .venv/bin/activate

# Tests unitarios e integración (no requieren GEE ni datos reales)
pytest                             # 97 tests — debe pasar todo

# Dry-run de la pipeline completa
python -m src.run --config config/pipeline_piloto.yaml --dry-run
```

Output esperado del dry-run (sin errores):
```
HH:MM:SS  INFO  src.run — config:  config/pipeline_piloto.yaml
HH:MM:SS  INFO  src.run — stage: all | dry_run: True
HH:MM:SS  INFO  src.run — ── stage: download ──
HH:MM:SS  INFO  src.run — ── stage: preprocess ──
HH:MM:SS  INFO  src.run — ── stage: superres ──
HH:MM:SS  INFO  src.run — superresolution disabled in config — nothing to do.
HH:MM:SS  INFO  src.run — ── stage: shoreline ──
HH:MM:SS  INFO  src.run — ── stage: tide ──
HH:MM:SS  INFO  src.run — tide correction disabled in config — nothing to do.
HH:MM:SS  INFO  src.run — ── stage: changes ──
...
```
