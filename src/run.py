"""Pipeline entry point.

Usage:
    python -m src.run --config config/pipeline.yaml
    python -m src.run --config config/pipeline.yaml --dry-run
    python -m src.run --config config/pipeline.yaml --stage download
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.config import load_config
from src.download.gee import download
from src.preprocess import filter_scenes


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Coastline analysis pipeline")
    p.add_argument("--config", type=Path, default=Path("config/pipeline.yaml"))
    p.add_argument(
        "--stage",
        choices=["download", "preprocess", "superres", "indices", "shoreline",
                 "changes", "validate", "all"],
        default="all",
    )
    p.add_argument("--dry-run", action="store_true",
                   help="Validate config and show plan without executing GEE")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    base_dir = args.config.resolve().parent.parent

    print(f"[run] loading config: {args.config}")
    cfg = load_config(args.config)
    print(f"[run] AOI: {cfg.aoi.geojson} | period: {cfg.period.start} → {cfg.period.end}")
    print(f"[run] sensors: {list(cfg.sensors.keys())}")
    print(f"[run] main index: {cfg.indices.get('principal')}")
    print(f"[run] stage: {args.stage} | dry_run: {args.dry_run}")

    if args.stage in ("download", "all"):
        print("[run] ── stage: download ──")
        res = download(cfg, base_dir, dry_run=args.dry_run)
        if args.dry_run:
            print("[run] download plan:")
            print(json.dumps(res, indent=2, default=str))
        else:
            n = len(res.get("metadata", {}))
            print(f"[run] downloaded {n} images/folders")

    if args.stage in ("preprocess", "all"):
        print("[run] ── stage: preprocess ──")
        raw_dir = base_dir / "data" / "raw"
        qa_dir  = base_dir / "data" / "qa"

        total_valid    = 0
        total_rejected = 0
        for sensor_name, sensor_cfg in cfg.sensors.items():
            sensor_code = "S2" if sensor_name == "sentinel2" else sensor_name.upper()
            site = cfg.aoi.geojson.split("/")[-1].replace("_coast.geojson", "").replace(".geojson", "")
            max_cc = sensor_cfg.max_cloud_pct

            print(f"[run]   cloud filter: {site}/{sensor_code}  threshold={max_cc}%")
            valid, rejected = filter_scenes(
                raw_dir=raw_dir,
                site=site,
                sensor=sensor_code,
                max_cc=float(max_cc),
                qa_dir=qa_dir,
            )
            total_valid    += len(valid)
            total_rejected += len(rejected)
            print(f"[run]   {len(valid)} valid, {len(rejected)} rejected → {qa_dir}/valid_scenes.csv")

        print(f"[run] preprocess done: {total_valid} valid scenes, {total_rejected} discarded")

    if args.stage in ("superres", "indices", "shoreline", "changes", "validate"):
        print(f"[run] stage '{args.stage}' not yet implemented")
        return 1

    if args.stage == "all" and not args.dry_run:
        print("[run] next stages (indices, shoreline, changes) not yet implemented")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
