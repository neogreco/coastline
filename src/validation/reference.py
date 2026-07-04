"""Bibliographic reference rates for Necochea/Quequén coastal change.

Values are mean EPR (m/yr) per zone from published studies.
Positive = accretion, negative = erosion.

Sources (citations kept identical to the thesis bibliography — see
docs/plan_code_review_fixes.md P1-8):
  Merlotto, A., Bértola, G. R., Isla, F. I., Cortizo, L. C., & Piccolo, M. C.
    (2014). "Short and medium-term coastal evolution of Necochea Municipality,
    Buenos Aires province, Argentina." Environmental Earth Sciences,
    71(3), 1213-1225. https://doi.org/10.1007/s12665-013-2525-6
  Isla, F. I., Bértola, G. R., Merlotto, A., Ferrante, A., & Cortizo, L. C.
    (2009). "Requerimientos y disponibilidad de arenas para la defensa de
    las playas de Necochea y Lobería." Revista de la Asociación Geológica
    Argentina, 65(3), 446-456.
    NOTE (P0-2, pending Emi): this paper does not appear to tabulate EPR
    rates per zone — the values below are a placeholder best-guess, not a
    published number. Do not cite them as quantitative validation until
    verified against the original paper (see _REFERENCES comment below).
  Isla et al. 2018 — "Erosional landforms of the cliffs of the southern Buenos
    Aires province", applies to cliff_section AOIs only (Barranca de los Lobos).
"""
from __future__ import annotations

# Zone names must match cfg.transects.groups[*].name
#
# Merlotto et al. 2014 (Environ Earth Sci 71:1213-1225) — Table 1, period 1967-2004:
#   "West of the port" (Necochea, up-drift):   +0.65 m/yr  → upstream_pier
#   "East of the port" (Quequén,  down-drift): -0.40 m/yr  → downstream_pier
#   Prevailing littoral drift: SW-NE (≈ W→E along the local coast).
#   Pier zone itself not separately reported; we use the mean of adjacent values.
_REFERENCES: dict[str, dict[str, float]] = {
    "Merlotto et al. 2014": {
        "upstream_pier":    +0.65,   # Table 1, "West of the port" 1967-2004
        "pier":             +0.13,   # midpoint between adjacent zones (no direct value)
        "downstream_pier":  -0.40,   # Table 1, "East of the port" 1967-2004
    },
    # Isla et al. 2009 — qualitative regional study, no per-zone EPR values are
    # explicitly tabulated. Estimates kept here are the author's best-guess
    # interpretation pending direct verification against the original paper.
    "Isla et al. 2009": {
        "upstream_pier":    +0.50,
        "downstream_pier":  -0.50,
    },
    # Cliff toe retreat for loess cliffs (Barranca de los Lobos, Mar del Plata
    # norte). Applies only to AOIs that include a cliff_section group; emits
    # no warning for sand-only AOIs (Necochea piloto), where it is silently skipped.
    "Isla et al. 2018": {
        "cliff_section":    -0.45,   # mid-range of -0.3 to -0.6 m/yr reported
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
