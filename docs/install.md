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

```bash
pip install git+https://github.com/kvos/CoastSat.git
```

O, para poder modificar:

```bash
git clone https://github.com/kvos/CoastSat.git external/CoastSat
pip install -e external/CoastSat
```

## 3. Google Earth Engine

1. Crear cuenta en https://earthengine.google.com/
2. Autenticarse:
   ```bash
   earthengine authenticate
   ```
3. Crear proyecto GCP y vincular a GEE (requerido desde 2024).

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
