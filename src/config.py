"""Carga y validación del archivo de configuración del pipeline.

El archivo YAML (`config/pipeline.yaml`) describe un experimento completo.
Este módulo lo lee, lo valida y lo traduce a las estructuras que esperan
los distintos módulos del pipeline (CoastSat, índices, cambios, etc.).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


# ------------- Dataclasses tipadas ----------------------------------

@dataclass
class AOI:
    geojson: Path
    crs_trabajo: str = "EPSG:32721"
    crs_salida: str = "EPSG:32721"


@dataclass
class Periodo:
    inicio: str
    fin: str


@dataclass
class SensorConfig:
    colecciones: list[str] = field(default_factory=list)
    coleccion: str | None = None
    resolucion_m: int = 10
    muestreo: str = "mensual"
    max_nubes_pct: int = 20


@dataclass
class PipelineConfig:
    aoi: AOI
    periodo: Periodo
    sensores: dict[str, SensorConfig]
    preproceso: dict[str, Any]
    superresolucion: dict[str, Any]
    indices: dict[str, Any]
    extraccion: dict[str, Any]
    transectas: dict[str, Any]
    cambios: dict[str, Any]
    validacion: dict[str, Any]
    gee_project: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


# ------------- Carga --------------------------------------------------

def load_config(path: str | Path) -> PipelineConfig:
    """Lee y valida el YAML de configuración."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo de configuración: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    sensores = {}
    for nombre, cfg in data.get("sensores", {}).items():
        sensores[nombre] = SensorConfig(**cfg)

    gee_project = (
        os.environ.get("GEE_PROJECT")
        or data.get("gee_project", "")
    )

    cfg = PipelineConfig(
        aoi=AOI(**data["aoi"]),
        periodo=Periodo(**data["periodo"]),
        sensores=sensores,
        preproceso=data.get("preproceso", {}),
        superresolucion=data.get("superresolucion", {}),
        indices=data.get("indices", {}),
        extraccion=data.get("extraccion", {}),
        transectas=data.get("transectas", {}),
        cambios=data.get("cambios", {}),
        validacion=data.get("validacion", {}),
        gee_project=gee_project,
        raw=data,
    )
    _validar(cfg)
    return cfg


def _validar(cfg: PipelineConfig) -> None:
    if not cfg.aoi.geojson:
        raise ValueError("aoi.geojson no definido")
    if cfg.periodo.inicio >= cfg.periodo.fin:
        raise ValueError("periodo.inicio debe ser anterior a periodo.fin")
    if not cfg.sensores:
        raise ValueError("Debe habilitarse al menos un sensor")
    principal = cfg.indices.get("principal")
    calc = cfg.indices.get("calcular", [])
    if principal and principal not in calc:
        raise ValueError(
            f"indices.principal='{principal}' no está en indices.calcular={calc}"
        )


# ------------- Utilidad: polígono del AOI ---------------------------

def load_aoi_polygon(cfg: PipelineConfig, base_dir: Path) -> list[list[float]]:
    """Devuelve el polígono del AOI en el formato que espera CoastSat:
    lista de [lon, lat] como floats.
    """
    geo_path = base_dir / cfg.aoi.geojson
    with geo_path.open("r", encoding="utf-8") as f:
        gj = json.load(f)
    feat = gj["features"][0] if gj.get("type") == "FeatureCollection" else gj
    coords = feat["geometry"]["coordinates"][0]
    return [[float(lon), float(lat)] for lon, lat in coords]
