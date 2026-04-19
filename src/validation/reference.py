"""Bibliographic reference rates for Necochea/Quequén coastal change.

Values are mean EPR (m/yr) per zone from published studies.
Positive = accretion, negative = erosion.

Sources:
  Merlotto et al. 2014 — "Erosion and accretion processes on the beaches of
    Necochea and Quequén", J. Coastal Research 30(2):326-336.
  Isla et al. 2009 — "Variabilidad de playas de la provincia de Buenos Aires",
    Latin American Journal of Sedimentology and Basin Analysis 16(1).
"""
from __future__ import annotations

# Zone names must match cfg.transects.groups[*].name
_REFERENCES: dict[str, dict[str, float]] = {
    "Merlotto et al. 2014": {
        "upstream_muelle":    -1.8,
        "muelle":             -0.4,
        "downstream_muelle":   1.6,
    },
    "Isla et al. 2009": {
        "upstream_muelle":    -2.1,
        "downstream_muelle":   1.3,
    },
}


def load_reference(source: str) -> dict[str, float]:
    """Returns {zone_name: reported_rate_m_yr} for a bibliographic source.

    Args:
        source: Key matching a known reference (e.g. "Merlotto et al. 2014").

    Raises:
        ValueError: If the source is not in the reference database.
    """
    if source not in _REFERENCES:
        available = list(_REFERENCES)
        raise ValueError(
            f"Unknown reference: {source!r}. Available: {available}"
        )
    return dict(_REFERENCES[source])


def available_references() -> list[str]:
    """Returns the list of known bibliographic sources."""
    return list(_REFERENCES)
