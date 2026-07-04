"""Tide height lookup models.

Two backends:
  - SHNCsvModel  : reads a static CSV (datetime, height_m) — always available.
  - FES2014Model : queries pyfes (optional; raises ImportError if not installed).

Usage::

    model = load_tide_model("shn_csv", csv_path="data/external/tides_quequen.csv")
    z = model.get_height(datetime(2022, 6, 15, 12, 0), lat=-38.5, lon=-58.7)
"""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)


class TideModel:
    def get_height(self, timestamp: datetime, lat: float, lon: float) -> float:
        raise NotImplementedError


class SHNCsvModel(TideModel):
    """Tide heights interpolated from a static CSV produced by SHN Argentina.

    Expected columns: ``datetime`` (ISO-8601 string), ``height_m`` (float).
    """

    def __init__(self, csv_path: Path) -> None:
        df = pd.read_csv(csv_path, parse_dates=["datetime"])
        df = df.sort_values("datetime").reset_index(drop=True)
        self._times = df["datetime"].values.astype("datetime64[ns]").astype(np.int64)
        self._heights = df["height_m"].to_numpy(dtype=float)
        self._min_time = df["datetime"].iloc[0]
        self._max_time = df["datetime"].iloc[-1]
        log.info(
            "SHNCsvModel: loaded %d tide records from %s (coverage %s → %s)",
            len(df), csv_path, self._min_time, self._max_time,
        )

    def get_height(self, timestamp: datetime, lat: float = 0.0, lon: float = 0.0) -> float:
        ts = pd.Timestamp(timestamp)
        if ts < self._min_time or ts > self._max_time:
            # np.interp clamps out-of-range queries to the nearest edge value
            # instead of extrapolating. That silently produces a constant,
            # degenerate tide correction for any scene outside CSV coverage
            # (see docs/plan_code_review_fixes.md P0-1) — warn loudly so it's
            # visible per-scene rather than discovered later in aggregate stats.
            log.warning(
                "SHNCsvModel: timestamp %s is outside tide CSV coverage "
                "[%s, %s] — height will be CLAMPED to the nearest edge value, "
                "not interpolated. Extend the CSV to cover this date.",
                ts, self._min_time, self._max_time,
            )
        t_ns = np.datetime64(timestamp, "ns").astype(np.int64)
        return float(np.interp(t_ns, self._times, self._heights))


class FES2014Model(TideModel):
    """Tide heights from FES2014 global model via the ``pyfes`` library.

    Requires ``pyfes`` (not on PyPI — install from CoastSat fork or Aviso+).
    ``fes_config_path`` must point to the ocean.ini distributed with the FES2014 data.
    """

    def __init__(self, fes_config_path: Path) -> None:
        try:
            import pyfes  # type: ignore[import]
        except ImportError as exc:
            raise ImportError(
                "pyfes is required for source='fes2014'. "
                "Install it from the CoastSat fork or use source='shn_csv' instead."
            ) from exc
        self._handler = pyfes.Handler("ocean", "io", str(fes_config_path))
        log.info("FES2014Model: loaded handler from %s", fes_config_path)

    def get_height(self, timestamp: datetime, lat: float, lon: float) -> float:
        import pyfes  # type: ignore[import]

        date_np = np.datetime64(timestamp)
        tide, lp, _ = self._handler.calculate(
            np.array([lon], dtype=float),
            np.array([lat], dtype=float),
            np.array([date_np]),
        )
        return float((tide[0] + lp[0]) / 100.0)  # cm → m


def load_tide_model(source: str, **kwargs: object) -> TideModel:
    """Instantiate a tide model by source name.

    Parameters
    ----------
    source:
        ``"shn_csv"`` or ``"fes2014"``.
    **kwargs:
        ``csv_path`` for ``"shn_csv"``; ``fes_config_path`` for ``"fes2014"``.
    """
    if source == "shn_csv":
        csv_path = kwargs.get("csv_path")
        if csv_path is None:
            raise ValueError("csv_path is required for source='shn_csv'")
        return SHNCsvModel(Path(csv_path))

    if source == "fes2014":
        fes_config = kwargs.get("fes_config_path")
        if fes_config is None:
            raise ValueError("fes_config_path is required for source='fes2014'")
        return FES2014Model(Path(fes_config))

    raise ValueError(f"Unknown tide source: '{source}'. Use 'shn_csv' or 'fes2014'.")
