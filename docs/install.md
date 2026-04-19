# Instalación

## 1. Entorno Python

```bash
cd /ruta/al/proyecto
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

## 2. CoastSat

CoastSat no es un paquete pip estándar (no tiene `setup.py` ni `pyproject.toml`).
Hay que clonarlo y registrarlo en el path del venv con un archivo `.pth`:

```bash
git clone https://github.com/kvos/CoastSat.git external/CoastSat

# Registrar en el venv (ejecutar con el venv activo)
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
3. Autenticarse (el modo por defecto está bloqueado por Google; usar `gcloud`):
   ```bash
   earthengine authenticate --auth_mode=gcloud
   ```
4. Inicializar con el proyecto GCP:
   ```python
   import ee
   ee.Initialize(project='tu-proyecto-gcp')
   ```

## 4. Verificación

```bash
python -c "import ee; ee.Initialize(); print('GEE OK')"
python -c "import coastsat; print('CoastSat OK')"
```

## 5. Super-resolución (opcional)

Para DSen2:
```bash
git clone https://github.com/lanha/DSen2.git external/DSen2
```

Para SR4RS:
```bash
pip install sr4rs
```
