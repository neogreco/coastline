"""Detección y filtrado de cobertura nubosa en imágenes Sentinel-2.

QA60 (máscara de CoastSat) subestima sistemáticamente las nubes sobre agua costera.
Este módulo añade una estimación espectral propia y genera la lista de escenas válidas
que usan las etapas posteriores del pipeline.

Ver: docs/hallazgo_qa60_cloud_masking.md
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

log = logging.getLogger(__name__)

# Umbrales heurísticos para S2_SR_HARMONIZED (uint16, TOA ×10000)
# Ver docs/hallazgo_qa60_cloud_masking.md para justificación física
_RED_MIN: int = 1800
_NIR_MIN: int = 1200
_BLUE_GREEN_RATIO: float = 0.85

# Bandas en el ms.tif de CoastSat: 0=Blue, 1=Green, 2=Red, 3=NIR, 4=SWIR1
_BAND_BLUE = 0
_BAND_GREEN = 1
_BAND_RED = 2
_BAND_NIR = 3


def cc_mascara(mask_path: Path) -> float:
    """Fracción de píxeles marcados por QA60 [0–100]."""
    with rasterio.open(mask_path) as src:
        mask = src.read(1)
    return float((mask > 0).sum() / mask.size * 100) if mask.size else float("nan")


def cc_espectral(ms_path: Path) -> float:
    """Fracción de píxeles clasificados como nube por heurístico espectral [0–100].

    Distingue nubes de agua costera usando que el NIR es muy bajo sobre agua
    incluso cuando es turbia, mientras que las nubes tienen NIR alto.
    """
    with rasterio.open(ms_path) as src:
        data = src.read()

    blue  = data[_BAND_BLUE].astype(np.float32)
    green = data[_BAND_GREEN].astype(np.float32)
    red   = data[_BAND_RED].astype(np.float32)
    nir   = data[_BAND_NIR].astype(np.float32)

    valid = (red > 0) & (nir > 0)
    n_valid = valid.sum()
    if n_valid == 0:
        return float("nan")

    cloud = (
        valid
        & (red   > _RED_MIN)
        & (nir   > _NIR_MIN)
        & (blue  >= green * _BLUE_GREEN_RATIO)
    )
    return float(cloud.sum() / n_valid * 100)


def filtrar_escenas(
    raw_dir: Path,
    sitio: str,
    sensor: str,
    max_cc: float,
    qa_dir: Path | None = None,
) -> tuple[list[Path], list[Path]]:
    """Evalúa todas las escenas descargadas y separa válidas de rechazadas.

    Para cada escena calcula cc_mask (QA60) y cc_spectral (heurístico propio).
    Una escena se rechaza si max(cc_mask, cc_spectral) > max_cc.

    Persiste el reporte completo en qa_dir/escenas_validas.csv.

    Returns:
        validas:    lista de ms_paths aceptadas
        rechazadas: lista de ms_paths descartadas
    """
    ms_dir   = raw_dir / sitio / sensor / "ms"
    mask_dir = raw_dir / sitio / sensor / "mask"

    ms_paths = sorted(ms_dir.glob("*_ms.tif"))
    if not ms_paths:
        log.warning("No se encontraron imágenes en %s", ms_dir)
        return [], []

    registros: list[dict] = []
    for ms_path in ms_paths:
        stem = ms_path.stem.replace("_ms", "")
        mask_path = mask_dir / f"{stem}_mask.tif"
        fecha = "-".join(stem.split("-")[:3])

        if not mask_path.exists():
            log.warning("Sin máscara para %s — se omite", ms_path.name)
            continue

        cc_m = cc_mascara(mask_path)
        cc_s = cc_espectral(ms_path)
        cc_max = max(cc_m, cc_s)
        status = "valida" if cc_max <= max_cc else "rechazada"

        if status == "rechazada":
            log.info("Rechazada %s  (cc_mask=%.1f%%  cc_spec=%.1f%%)", fecha, cc_m, cc_s)

        registros.append({
            "fecha": fecha,
            "ms_path": str(ms_path),
            "cc_mask": round(cc_m, 2),
            "cc_spectral": round(cc_s, 2),
            "cc_max": round(cc_max, 2),
            "qa60_miss": round(max(0.0, cc_s - cc_m), 2),
            "status": status,
        })

    df = pd.DataFrame(registros).sort_values("fecha").reset_index(drop=True)

    if qa_dir is not None:
        qa_dir.mkdir(parents=True, exist_ok=True)
        out_csv = qa_dir / "escenas_validas.csv"
        df.to_csv(out_csv, index=False)
        log.info("Reporte guardado en %s", out_csv)

    validas    = [Path(r["ms_path"]) for r in registros if r["status"] == "valida"]
    rechazadas = [Path(r["ms_path"]) for r in registros if r["status"] == "rechazada"]

    log.info(
        "Filtrado de nubes (%s/%s): %d válidas, %d rechazadas (umbral=%.0f%%)",
        sitio, sensor, len(validas), len(rechazadas), max_cc,
    )
    return validas, rechazadas
