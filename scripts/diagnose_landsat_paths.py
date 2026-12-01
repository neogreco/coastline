"""Diagnose which Landsat WRS-2 path/row tiles cover the Necochea AOI.

Answers: why did CoastSat download L8/L9 only from path 224087 and never 225087?
The hypothesis is that CoastSat applies its cloud filter at the WHOLE-TILE level
(180 km × 180 km), and path 225087 tiles often exceed the 15 % threshold even
when the small AOI is clean.

Run from the project root with GEE credentials configured:
    python scripts/diagnose_landsat_paths.py
"""
from __future__ import annotations
import json
import os
from pathlib import Path

import ee

ROOT = Path(__file__).resolve().parent.parent
AOI_PATH = ROOT / "data" / "aoi" / "necochea_coast.geojson"


def main() -> None:
    ee.Initialize(project=os.environ["GEE_PROJECT"])

    aoi_geojson = json.loads(AOI_PATH.read_text())
    coords = aoi_geojson["features"][0]["geometry"]["coordinates"]
    aoi = ee.Geometry.Polygon(coords)

    collections = {
        "L5": "LANDSAT/LT05/C02/T1_L2",
        "L7": "LANDSAT/LE07/C02/T1_L2",
        "L8": "LANDSAT/LC08/C02/T1_L2",
        "L9": "LANDSAT/LC09/C02/T1_L2",
    }

    for sensor, coll_id in collections.items():
        print(f"\n=== {sensor}  ({coll_id}) ===")
        col = (
            ee.ImageCollection(coll_id)
            .filterDate("1984-01-01", "2026-12-31")
            .filterBounds(aoi)
        )
        total = col.size().getInfo()
        print(f"  Total scenes intersecting AOI: {total}")

        # Group by path/row
        paths = col.aggregate_array("WRS_PATH").getInfo()
        rows = col.aggregate_array("WRS_ROW").getInfo()
        clouds = col.aggregate_array("CLOUD_COVER").getInfo()
        from collections import Counter
        path_row_counts = Counter(zip(paths, rows))
        print(f"  Path/row distribution:")
        for (p, r), n in sorted(path_row_counts.items()):
            tile_label = f"{p:03d}{r:03d}"
            scenes_in_tile = [
                (pi, ci) for pi, ri, ci in zip(paths, rows, clouds)
                if pi == p and ri == r
            ]
            cc_values = [ci for _, ci in scenes_in_tile if ci is not None]
            if cc_values:
                med = sorted(cc_values)[len(cc_values) // 2]
                lt15 = sum(1 for c in cc_values if c <= 15)
                lt30 = sum(1 for c in cc_values if c <= 30)
                lt50 = sum(1 for c in cc_values if c <= 50)
                print(f"    {tile_label}: n={n:3d}  median_cc={med:5.1f}%  "
                      f"≤15%: {lt15:3d}  ≤30%: {lt30:3d}  ≤50%: {lt50:3d}")


if __name__ == "__main__":
    main()
