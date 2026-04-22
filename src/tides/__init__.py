"""Tidal correction module.

Public API::

    corrected = correct_shorelines(dated_shorelines, cfg)

Each shoreline is displaced in the cross-shore direction by

    dx = (z_scene - z_ref) / tan(beach_slope)

so that all observations are normalised to the configured reference tide level
(typically MSL = 0 m).
"""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import geopandas as gpd

from .correction import correct_shoreline, tide_to_horizontal_dx
from .model import TideModel, load_tide_model

log = logging.getLogger(__name__)

__all__ = [
    "correct_shorelines",
    "load_tide_model",
    "tide_to_horizontal_dx",
    "correct_shoreline",
]


def correct_shorelines(
    dated_shorelines: list[tuple[str, gpd.GeoDataFrame]],
    cfg,
    aoi_centroid: tuple[float, float] | None = None,
) -> list[tuple[str, gpd.GeoDataFrame]]:
    """Apply tidal correction to every (date, GeoDataFrame) pair.

    Parameters
    ----------
    dated_shorelines:
        List of ``(date_str, GeoDataFrame)`` sorted by acquisition date.
    cfg:
        ``PipelineConfig`` instance.  Must expose a ``tide`` dict with keys:

        * ``source``          — ``"shn_csv"`` or ``"fes2014"``
        * ``beach_slope``     — dimensionless slope of the beach face
        * ``reference_level_m`` — target tide level (default 0.0 = MSL)
        * ``seaward_side``    — ``"left"`` or ``"right"`` (default ``"left"``)
        * ``csv_path``        — path to SHN CSV (required when source=shn_csv)
        * ``fes_config_path`` — path to FES2014 ocean.ini (required for fes2014)
    aoi_centroid:
        ``(lat, lon)`` used for FES2014 tide queries.  Defaults to Necochea
        centroid ``(-38.5, -58.7)`` when not supplied.

    Returns
    -------
    list[tuple[str, gpd.GeoDataFrame]]
        Same structure as input but with corrected geometries.
    """
    tide_cfg: dict = getattr(cfg, "tide", None) or {}
    if not tide_cfg:
        log.warning("tide config missing — returning shorelines unchanged")
        return dated_shorelines

    source: str = tide_cfg.get("source", "shn_csv")
    beach_slope: float = float(tide_cfg.get("beach_slope", 0.025))
    z_ref: float = float(tide_cfg.get("reference_level_m", 0.0))
    seaward_side: str = tide_cfg.get("seaward_side", "left")

    # Instantiate the tide model
    if source == "shn_csv":
        csv_path = tide_cfg.get("csv_path", "data/external/tides_quequen.csv")
        model: TideModel = load_tide_model("shn_csv", csv_path=csv_path)
    elif source == "fes2014":
        fes_config = tide_cfg.get("fes_config_path")
        model = load_tide_model("fes2014", fes_config_path=fes_config)
    else:
        raise ValueError(f"Unknown tide source: '{source}'. Use 'shn_csv' or 'fes2014'.")

    lat, lon = aoi_centroid or (-38.5, -58.7)

    corrected: list[tuple[str, gpd.GeoDataFrame]] = []
    for date_str, gdf in dated_shorelines:
        ts = datetime.fromisoformat(date_str)
        z_scene = model.get_height(ts, lat=lat, lon=lon)
        dx = tide_to_horizontal_dx(z_scene, z_ref, beach_slope)
        direction = "seaward" if dx >= 0 else "landward"
        log.info(
            "%s  z_scene=%.3f m  dx=%.2f m (%s)",
            date_str, z_scene, abs(dx), direction,
        )
        corrected_gdf = correct_shoreline(gdf, dx, seaward_side=seaward_side)
        corrected.append((date_str, corrected_gdf))

    return corrected
