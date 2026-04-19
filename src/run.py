"""Punto de entrada del pipeline.

Uso:
    python -m src.run --config config/pipeline.yaml
    python -m src.run --config config/pipeline.yaml --dry-run
    python -m src.run --config config/pipeline.yaml --etapa download
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.config import load_config
from src.download.gee import descargar
from src.preprocess import filtrar_escenas


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Pipeline de análisis de línea de costa")
    p.add_argument("--config", type=Path, default=Path("config/pipeline.yaml"))
    p.add_argument(
        "--etapa",
        choices=["download", "preprocess", "superres", "indices", "shoreline",
                 "changes", "validate", "all"],
        default="all",
    )
    p.add_argument("--dry-run", action="store_true",
                   help="Valida configuración y muestra plan, sin ejecutar GEE")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    base_dir = args.config.resolve().parent.parent  # raíz del proyecto

    print(f"[run] cargando configuración: {args.config}")
    cfg = load_config(args.config)
    print(f"[run] AOI: {cfg.aoi.geojson} | período: {cfg.periodo.inicio} → {cfg.periodo.fin}")
    print(f"[run] sensores: {list(cfg.sensores.keys())}")
    print(f"[run] índice principal: {cfg.indices.get('principal')}")
    print(f"[run] etapa: {args.etapa} | dry_run: {args.dry_run}")

    if args.etapa in ("download", "all"):
        print("[run] ── etapa: download ──")
        res = descargar(cfg, base_dir, dry_run=args.dry_run)
        if args.dry_run:
            print("[run] plan de descarga:")
            print(json.dumps(res, indent=2, default=str))
        else:
            n = len(res.get("metadata", {}))
            print(f"[run] descargadas {n} imágenes/carpetas")

    if args.etapa in ("preprocess", "all"):
        print("[run] ── etapa: preprocess ──")
        raw_dir = base_dir / "data" / "raw"
        qa_dir  = base_dir / "data" / "qa"

        total_validas = 0
        total_rechazadas = 0
        for sensor_name, sensor_cfg in cfg.sensores.items():
            codigo_sensor = "S2" if sensor_name == "sentinel2" else sensor_name.upper()
            sitio = cfg.aoi.geojson.split("/")[-1].replace("_coast.geojson", "").replace(".geojson", "")
            max_cc = sensor_cfg.max_nubes_pct

            print(f"[run]   filtrando nubes: {sitio}/{codigo_sensor}  umbral={max_cc}%")
            validas, rechazadas = filtrar_escenas(
                raw_dir=raw_dir,
                sitio=sitio,
                sensor=codigo_sensor,
                max_cc=float(max_cc),
                qa_dir=qa_dir,
            )
            total_validas    += len(validas)
            total_rechazadas += len(rechazadas)
            print(f"[run]   {len(validas)} válidas, {len(rechazadas)} rechazadas → {qa_dir}/escenas_validas.csv")

        print(f"[run] preprocess completo: {total_validas} escenas válidas, {total_rechazadas} descartadas")

    if args.etapa in ("superres", "indices", "shoreline", "changes", "validate"):
        print(f"[run] etapa '{args.etapa}' aún no implementada")
        return 1

    if args.etapa == "all" and not args.dry_run:
        print("[run] etapas siguientes (indices, shoreline, changes) aún no implementadas")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
