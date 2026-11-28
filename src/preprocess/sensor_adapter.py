"""Per-sensor band layout and radiometric scale adapter.

Handles the two key differences between CoastSat-downloaded sensors:

1. Radiometric scale
   S2      uint16 ×10000 (reflectance × 10000)
   Landsat float32 [0, 1]  (some batches have -inf for no-data pixels)

2. Band layout in ms.tif
   S2  band-4 = s2cloudless probability; SWIR1/SWIR2 live in a companion swir.tif
   L*  band-4 = SWIR1 already embedded; no SWIR2 downloaded by CoastSat

After normalize_to_uint16(), all sensors share a uniform uint16 ×10000 layout
that the rest of the pipeline (cloud_mask, coregister, harmonize) can consume
without modification.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class SensorSpec:
    code: str
    band_index: dict[str, int]   # semantic name → 0-based band index in ms.tif
    has_swir2: bool               # True if SWIR2 is available after preprocessing
    swir_in_companion: bool       # True = load swir.tif; False = SWIR1 at band 4
    reflectance_scale: float      # raw DN / this = reflectance [0, 1]
    nodata: float | None          # raw no-data value (-inf for L5/L7); None = none


_SPECS: dict[str, SensorSpec] = {
    "S2": SensorSpec(
        code="S2",
        band_index={"blue": 0, "green": 1, "red": 2, "nir": 3, "s2cloudless": 4},
        has_swir2=True,
        swir_in_companion=True,
        reflectance_scale=10_000.0,
        nodata=None,
    ),
    "L5": SensorSpec(
        code="L5",
        band_index={"blue": 0, "green": 1, "red": 2, "nir": 3, "swir1": 4},
        has_swir2=False,
        swir_in_companion=False,
        reflectance_scale=1.0,
        nodata=float("-inf"),
    ),
    "L7": SensorSpec(
        code="L7",
        band_index={"blue": 0, "green": 1, "red": 2, "nir": 3, "swir1": 4},
        has_swir2=False,
        swir_in_companion=False,
        reflectance_scale=1.0,
        nodata=float("-inf"),
    ),
    "L8": SensorSpec(
        code="L8",
        band_index={"blue": 0, "green": 1, "red": 2, "nir": 3, "swir1": 4},
        has_swir2=False,
        swir_in_companion=False,
        reflectance_scale=1.0,
        nodata=None,
    ),
    "L9": SensorSpec(
        code="L9",
        band_index={"blue": 0, "green": 1, "red": 2, "nir": 3, "swir1": 4},
        has_swir2=False,
        swir_in_companion=False,
        reflectance_scale=1.0,
        nodata=None,
    ),
}


def get_spec(sensor_code: str) -> SensorSpec:
    code = sensor_code.upper()
    if code not in _SPECS:
        raise KeyError(f"No SensorSpec for {code!r}. Known: {list(_SPECS)}")
    return _SPECS[code]


def detect_sensor(path: str | Path) -> str:
    """Extract sensor code from a CoastSat filename.

    CoastSat pattern: <date>-<time>_<SENSOR>_<tile>_<site>_<kind>.tif
    Example: 1986-01-13-13-07-03_L5_224087_necochea_ms.tif → 'L5'
    """
    parts = Path(path).stem.split("_")
    if len(parts) < 2:
        raise ValueError(f"Cannot detect sensor from {Path(path).name!r}")
    return parts[1].upper()


def normalize_to_uint16(data: np.ndarray, spec: SensorSpec) -> np.ndarray:
    """Convert raw sensor data to uint16 ×10000 (the pipeline's canonical format).

    S2 (already uint16 ×10000): returned unchanged.
    Landsat (float32 [0, 1]): no-data zeroed, scaled ×10000, clipped, cast to uint16.
    """
    if data.dtype == np.uint16 and spec.reflectance_scale == 10_000.0:
        return data

    arr = data.astype(np.float32)
    if spec.nodata is not None:
        arr = np.where(np.isfinite(arr), arr, 0.0)
    arr = np.clip(arr * 10_000.0, 0.0, 65535.0)
    return arr.astype(np.uint16)
