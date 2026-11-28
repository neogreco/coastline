"""Pipeline configuration loader and validator."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class AOI:
    geojson: Path
    working_crs: str = "EPSG:32721"
    output_crs: str = "EPSG:32721"


@dataclass
class Period:
    start: str
    end: str


@dataclass
class SensorConfig:
    collections: list[str] = field(default_factory=list)
    collection: str | None = None
    resolution_m: int = 10
    sampling: str = "monthly"
    max_cloud_pct: int = 20


@dataclass
class PipelineConfig:
    aoi: AOI
    period: Period
    sensors: dict[str, SensorConfig]
    preprocess: dict[str, Any]
    superresolution: dict[str, Any]
    indices: dict[str, Any]
    extraction: dict[str, Any]
    transects: dict[str, Any]
    changes: dict[str, Any]
    validation: dict[str, Any]
    tide: dict[str, Any] = field(default_factory=dict)
    forecast: dict[str, Any] = field(default_factory=dict)
    gee_project: str = ""
    output_dir: str = "data"
    raw: dict[str, Any] = field(default_factory=dict)


def load_config(path: str | Path) -> PipelineConfig:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    sensors = {}
    for name, cfg in data.get("sensors", {}).items():
        sensors[name] = SensorConfig(**cfg)

    gee_project = (
        os.environ.get("GEE_PROJECT")
        or data.get("gee_project", "")
    )

    cfg = PipelineConfig(
        aoi=AOI(**data["aoi"]),
        period=Period(**data["period"]),
        sensors=sensors,
        preprocess=data.get("preprocess", {}),
        superresolution=data.get("superresolution", {}),
        indices=data.get("indices", {}),
        extraction=data.get("extraction", {}),
        transects=data.get("transects", {}),
        changes=data.get("changes", {}),
        validation=data.get("validation", {}),
        tide=data.get("tide", {}),
        forecast=data.get("forecast", {}),
        gee_project=gee_project,
        output_dir=data.get("output_dir", "data"),
        raw=data,
    )
    _validate(cfg)
    return cfg


def _validate(cfg: PipelineConfig) -> None:
    if not cfg.aoi.geojson:
        raise ValueError("aoi.geojson not defined")
    if cfg.period.start >= cfg.period.end:
        raise ValueError("period.start must be before period.end")
    if not cfg.sensors:
        raise ValueError("At least one sensor must be enabled")
    principal = cfg.indices.get("primary")
    calc = cfg.indices.get("compute", [])
    if principal and principal not in calc:
        raise ValueError(
            f"indices.primary='{principal}' not in indices.compute={calc}"
        )


def load_aoi_polygon(cfg: PipelineConfig, base_dir: Path) -> list[list[float]]:
    """Returns the AOI polygon in the format expected by CoastSat: list of [lon, lat]."""
    geo_path = base_dir / cfg.aoi.geojson
    with geo_path.open("r", encoding="utf-8") as f:
        gj = json.load(f)
    feat = gj["features"][0] if gj.get("type") == "FeatureCollection" else gj
    coords = feat["geometry"]["coordinates"][0]
    return [[float(lon), float(lat)] for lon, lat in coords]
