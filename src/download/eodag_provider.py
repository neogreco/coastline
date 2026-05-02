"""EODAG-based satellite image download.

Alternative to `src.download.gee` (which uses CoastSat → Google Earth Engine).
EODAG (https://eodag.readthedocs.io) unifies access to ~30 EO providers under
a single Python API: Copernicus Data Space, Theia, Geodes, USGS, NASA, Planet,
etc.

Usage from YAML:
    download:
      provider: eodag           # default is "gee"
      eodag_provider: cop_dataspace   # "cop_dataspace" | "theia" | "geodes" | "planet"

Required environment variables (depending on provider):
    EODAG_COP_DATASPACE_USERNAME / EODAG_COP_DATASPACE_PASSWORD
    EODAG_PLANET_API_KEY
    EODAG_THEIA_USERNAME / EODAG_THEIA_PASSWORD
    EODAG_GEODES_API_KEY

Provider-product mapping (subset relevant to this thesis):
    cop_dataspace → S2_MSI_L1C, S2_MSI_L2A, LANDSAT_C2L1, LANDSAT_C2L2
    theia         → S2_MSI_L2A_MAJA
    geodes        → SPOT5_HRG_RAW, PLEIADES_PRIMARY
    planet        → PSScene (PlanetScope)
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import PipelineConfig, load_aoi_polygon

log = logging.getLogger(__name__)


# Map our internal sensor names → EODAG productType per provider.
# Add entries here as new sensors come online.
_PRODUCT_TYPE: dict[tuple[str, str], str] = {
    ("cop_dataspace", "sentinel2"): "S2_MSI_L1C",
    ("cop_dataspace", "landsat"):   "LANDSAT_C2L1",
    ("theia",         "sentinel2"): "S2_MSI_L2A_MAJA",
    ("geodes",        "spot5"):     "SPOT5_HRG_RAW",
    ("geodes",        "pleiades"):  "PLEIADES_PRIMARY",
    ("planet",        "planetscope"): "PSScene",
}


def _polygon_to_bbox(polygon: list[tuple[float, float]]) -> dict[str, float]:
    """EODAG accepts geom as a bbox dict {lonmin, latmin, lonmax, latmax}."""
    lons = [p[0] for p in polygon]
    lats = [p[1] for p in polygon]
    return {
        "lonmin": min(lons), "latmin": min(lats),
        "lonmax": max(lons), "latmax": max(lats),
    }


def _ensure_credentials(provider: str) -> None:
    """Fail fast with a clear error if env vars are missing."""
    needed = {
        "cop_dataspace": ["EODAG_COP_DATASPACE_USERNAME", "EODAG_COP_DATASPACE_PASSWORD"],
        "theia":         ["EODAG_THEIA_USERNAME", "EODAG_THEIA_PASSWORD"],
        "geodes":        ["EODAG_GEODES_API_KEY"],
        "planet":        ["EODAG_PLANET_API_KEY"],
    }.get(provider, [])
    missing = [k for k in needed if not os.environ.get(k)]
    if missing:
        raise RuntimeError(
            f"EODAG provider '{provider}' requires env vars: {', '.join(missing)}. "
            f"See docs/install.md."
        )


def search(
    cfg: PipelineConfig,
    base_dir: Path,
    provider: str | None = None,
    sensor: str | None = None,
) -> list[Any]:
    """Search the configured EODAG provider for products matching the AOI/period.

    Returns a list of EODAG SearchResult products (not yet downloaded).
    """
    from eodag import EODataAccessGateway  # type: ignore

    eodag_cfg = cfg.raw.get("download", {})
    provider = provider or eodag_cfg.get("eodag_provider", "cop_dataspace")
    _ensure_credentials(provider)

    sensor_names = list(cfg.sensors.keys())
    if sensor:
        sensor_names = [sensor]

    polygon = load_aoi_polygon(cfg, base_dir)
    bbox = _polygon_to_bbox(polygon)
    start = cfg.period.start
    end   = cfg.period.end

    dag = EODataAccessGateway()
    dag.set_preferred_provider(provider)

    all_products: list[Any] = []
    for name in sensor_names:
        product_type = _PRODUCT_TYPE.get((provider, name))
        if product_type is None:
            log.warning("No EODAG product mapping for provider=%s sensor=%s", provider, name)
            continue
        log.info("Searching %s on %s for %s..%s", product_type, provider, start, end)
        results = dag.search_all(
            productType=product_type,
            start=start,
            end=end,
            geom=bbox,
        )
        log.info("Found %d products for %s", len(results), product_type)
        all_products.extend(results)
    return all_products


def download(cfg: PipelineConfig, base_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    """EODAG-based download — drop-in alternative to `gee.download`.

    With `dry_run=True` only performs the search and returns the candidate count.
    """
    products = search(cfg, base_dir)

    out_dir = base_dir / cfg.output_dir / "raw" / "eodag"
    out_dir.mkdir(parents=True, exist_ok=True)

    if dry_run:
        return {
            "provider": cfg.raw.get("download", {}).get("eodag_provider", "cop_dataspace"),
            "candidates": len(products),
            "downloaded": 0,
        }

    from eodag import EODataAccessGateway  # type: ignore
    dag = EODataAccessGateway()
    paths = dag.download_all(products, outputs_prefix=str(out_dir))
    log.info("Downloaded %d products to %s", len(paths), out_dir)

    return {
        "provider": cfg.raw.get("download", {}).get("eodag_provider", "cop_dataspace"),
        "candidates": len(products),
        "downloaded": len(paths),
        "output_dir": str(out_dir),
        "paths": [str(p) for p in paths],
    }


# ── Dispatcher ──────────────────────────────────────────────────────────────────

def is_enabled(cfg: PipelineConfig) -> bool:
    """True if the YAML selects EODAG as the download provider."""
    return cfg.raw.get("download", {}).get("provider", "gee").lower() == "eodag"
