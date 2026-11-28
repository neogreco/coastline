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
#
# GEOGRAPHY (corrected 2026-08: see thesis section 6.5). The AOI lies ENTIRELY
# east of the port, between ~1.7 and ~7.7 km from the breakwaters, i.e. wholly
# DOWNDRIFT of the structure (prevailing littoral drift SW-NE). The zone keys
# below are historical and do NOT mean up-/down-drift; they encode order of
# proximity to the breakwaters and map to the thesis zones as:
#     upstream_pier   -> "proximal"   ~1.7-2.5 km from the breakwaters
#     pier            -> "intermedia" ~2.5-3.0 km
#     downstream_pier -> "distal"     ~3.0-5.1 km
#
# Every zone must therefore be matched against a Quequen (east) sector. The
# "West of the port" value (+0.65 m/yr, Necochea, updrift accretion) is NOT
# comparable to any zone in this AOI and must not be used here.
#
# Merlotto et al. 2014, Table 1, period 1967-2004, east-of-port sectors:
#   "East of the port"      -0.40 m/yr   (adjacent to the breakwaters)
#   "Bahia de los Vientos"  -0.46 m/yr
#   "Costa Bonita"          -0.50 m/yr   (~7.4 km — beyond the grouped zones)
#   Quequen sector mean     -0.46 m/yr
_REFERENCES: dict[str, dict[str, float]] = {
    "Merlotto et al. 2014": {
        "upstream_pier":    -0.40,   # proximal   <- Table 1, "East of the port"
        "pier":             -0.43,   # intermedia <- midpoint, East-of-port / Bahia de los Vientos
        "downstream_pier":  -0.46,   # distal     <- Table 1, "Bahia de los Vientos"
    },
    # Isla et al. 2009 - REMOVED as a quantitative reference (2026-08).
    # Verification against the original paper confirmed it does NOT tabulate
    # per-sector shoreline change rates: it is a study of sand requirements and
    # availability for beach defence. The values previously kept here (+0.50 /
    # -0.50 m/yr) were an author's best guess, never a published number, and
    # were additionally mis-assigned geographically. The paper is now cited in
    # the thesis only as qualitative support for the littoral-transport
    # interruption mechanism. Do not reinstate without a tabulated source.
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
