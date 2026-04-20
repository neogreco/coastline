"""Markdown validation report generator."""
from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger(__name__)


def _fmt(value: float | None, decimals: int = 2) -> str:
    if value is None or value != value:   # NaN check
        return "—"
    return f"{value:.{decimals}f}"


def generate_report(
    results: list[dict],
    output_path: Path,
) -> None:
    """Writes a Markdown validation report comparing our EPR to references.

    Args:
        results:     List of dicts, each the output of compare_to_reference(),
                     plus a 'source' key with the reference name.
        output_path: Destination .md file (parent dirs are created if needed).
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# Validation — Coastal Change Rates",
        "",
        "Comparison of computed EPR rates against bibliographic references.",
        "Sign convention: positive = accretion, negative = erosion (m/yr).",
        "",
    ]

    for r in results:
        source = r.get("source", "Unknown source")
        lines += [
            f"## {source}",
            "",
            f"- **RMSE**: {_fmt(r['RMSE'])} m/yr",
            f"- **Mean distance**: {_fmt(r['mean_distance'])} m/yr",
            "",
            "| Zone | Our EPR | Reference | Difference |",
            "|------|---------|-----------|------------|",
        ]
        for zone in r["zones"]:
            our = r["our_rates"][zone]
            ref = r["ref_rates"][zone]
            diff = r["zone_diffs"][zone]
            diff_str = f"{diff:+.2f}" if diff == diff else "—"
            lines.append(
                f"| {zone} | {_fmt(our)} | {_fmt(ref)} | {diff_str} |"
            )
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    log.info("Validation report saved to %s", output_path)
