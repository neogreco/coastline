"""Descarga de imágenes satelitales vía Google Earth Engine, usando CoastSat.

Traduce la configuración declarativa (`pipeline.yaml`) al formato de
`inputs`/`settings` que espera `coastsat.SDS_download`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from src.config import PipelineConfig, load_aoi_polygon


# Mapeo nombres cortos → códigos CoastSat
_SAT_MAP = {
    "landsat": ["L5", "L7", "L8", "L9"],
    "sentinel2": ["S2"],
}


def build_coastsat_inputs(
    cfg: PipelineConfig,
    base_dir: Path,
    sitename: str = "necochea",
) -> dict[str, Any]:
    """Construye el diccionario `inputs` que consume `coastsat.SDS_download.retrieve_images`."""
    polygon = load_aoi_polygon(cfg, base_dir)

    sat_list: list[str] = []
    for nombre in cfg.sensores:
        sat_list.extend(_SAT_MAP.get(nombre, []))

    return {
        "polygon": [polygon],
        "dates": [cfg.periodo.inicio, cfg.periodo.fin],
        "sat_list": sat_list,
        "sitename": sitename,
        "filepath": str(base_dir / "data" / "raw"),
        "landsat_collection": "C02",
    }


def build_coastsat_settings(cfg: PipelineConfig) -> dict[str, Any]:
    """Settings del pipeline de CoastSat (umbral de nubes, EPSG, etc.)."""
    max_nubes = max(
        (s.max_nubes_pct for s in cfg.sensores.values()), default=20
    ) / 100.0
    epsg_out = int(cfg.aoi.crs_salida.replace("EPSG:", ""))
    return {
        "cloud_thresh": max_nubes,
        "dist_clouds": 300,
        "output_epsg": epsg_out,
        "check_detection": False,
        "adjust_detection": False,
        "save_figure": True,
        "min_beach_area": 4500,
        "min_length_sl": cfg.extraccion.get("min_longitud_m", 200),
        "cloud_mask_issue": False,
        "sand_color": "default",
        "pan_off": not cfg.preproceso.get("pansharpening_L8_L9", True),
    }


def descargar(cfg: PipelineConfig, base_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    """Ejecuta la descarga. Con `dry_run=True` solo muestra qué se pediría a GEE."""
    inputs = build_coastsat_inputs(cfg, base_dir)
    settings = build_coastsat_settings(cfg)

    if dry_run:
        return {"inputs": inputs, "settings": settings, "descargadas": 0}

    # Importación perezosa: CoastSat requiere GEE autenticado
    try:
        from coastsat import SDS_download  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "CoastSat no está instalado. Ver docs/install.md"
        ) from e

    import ee
    if not cfg.gee_project:
        raise ValueError(
            "gee_project no configurado. "
            "Definirlo en el YAML (gee_project: 'mi-proyecto') "
            "o con la variable de entorno GEE_PROJECT."
        )
    ee.Initialize(project=cfg.gee_project)

    metadata = SDS_download.retrieve_images(inputs)
    return {"inputs": inputs, "settings": settings, "metadata": metadata}
