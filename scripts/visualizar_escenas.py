"""Visualización de escenas Sentinel-2 con máscara de nubes superpuesta.

Por defecto lee data/qa/cloud_cover_report.csv y muestra las N escenas
con mayor discrepancia QA60 (nubes que QA60 no detectó) junto a escenas
limpias como referencia.

Uso:
    # Auto: top-6 problemáticas del reporte + 4 limpias
    python scripts/visualizar_escenas.py

    # Fechas específicas
    python scripts/visualizar_escenas.py --escenas 2022-07-22 2022-03-19

    # Solo las especificadas
    python scripts/visualizar_escenas.py --escenas 2022-07-22 --solo-estas

    # Cuántas escenas mostrar por categoría
    python scripts/visualizar_escenas.py --top-problematicas 8 --n-limpias 4

Salida: data/qa/visual_check.png
"""

import argparse
import logging
import random
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import rasterio

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
MS_DIR = ROOT / "data/raw/necochea/S2/ms"
MASK_DIR = ROOT / "data/raw/necochea/S2/mask"
QA_DIR = ROOT / "data/qa"
REPORT_CSV = QA_DIR / "cloud_cover_report.csv"

RGB_BANDS = (2, 1, 0)  # R, G, B (CoastSat S2 ms: B=0, G=1, R=2, NIR=3, SWIR1=4)


def _stem_a_paths(date_prefix: str) -> tuple[Path, Path]:
    ms_matches = sorted(MS_DIR.glob(f"{date_prefix}*_ms.tif"))
    mask_matches = sorted(MASK_DIR.glob(f"{date_prefix}*_mask.tif"))
    if not ms_matches or not mask_matches:
        raise FileNotFoundError(f"No se encontró escena para: {date_prefix}")
    return ms_matches[0], mask_matches[0]


def _leer_rgb(ms_path: Path) -> np.ndarray:
    with rasterio.open(ms_path) as src:
        data = src.read([b + 1 for b in RGB_BANDS]).astype(np.float32)
    rgb = np.zeros((data.shape[1], data.shape[2], 3), dtype=np.float32)
    for i in range(3):
        band = data[i]
        vals = band[band > 0]
        p2, p98 = (np.percentile(vals, (2, 98)) if vals.size else (0, 1))
        rgb[:, :, i] = np.clip((band - p2) / max(p98 - p2, 1e-6), 0, 1)
    return rgb


def _leer_mask(mask_path: Path) -> np.ndarray:
    with rasterio.open(mask_path) as src:
        return src.read(1)


def _info_desde_csv(fecha_prefix: str) -> dict | None:
    if not REPORT_CSV.exists():
        return None
    df = pd.read_csv(REPORT_CSV)
    match = df[df["archivo"].str.startswith(fecha_prefix)]
    if match.empty:
        return None
    row = match.iloc[0]
    return {"cc_mask": row["cc_mask"], "cc_spectral": row["cc_spectral"]}


def _titulo(fecha: str, ms_path: Path) -> str:
    info = _info_desde_csv(fecha)
    if info:
        cc_m, cc_s = info["cc_mask"], info["cc_spectral"]
        return f"{fecha}\nmask={cc_m:.0f}%  spec={cc_s:.0f}%"
    return fecha


def _color_titulo(fecha: str, max_cc: float) -> str:
    info = _info_desde_csv(fecha)
    if not info:
        return "black"
    return "red" if max(info["cc_mask"], info["cc_spectral"]) > max_cc else "green"


def seleccionar_desde_reporte(top_problematicas: int, n_limpias: int, max_cc: float) -> list[str]:
    if not REPORT_CSV.exists():
        log.warning("No existe %s — ejecutar audit_nubes.py primero", REPORT_CSV)
        return []

    df = pd.read_csv(REPORT_CSV)
    df["fecha"] = df["archivo"].str[:10]

    problematicas = (
        df[df["qa60_miss"] > 10]
        .sort_values("qa60_miss", ascending=False)
        .head(top_problematicas)["fecha"]
        .tolist()
    )

    limpias_candidatas = df[df["cc_max"] <= max_cc]["fecha"].tolist()
    random.seed(42)
    limpias = random.sample(limpias_candidatas, min(n_limpias, len(limpias_candidatas)))

    return problematicas + sorted(limpias)


def graficar(fechas: list[str], output: Path, max_cc: float, cols: int = 4) -> None:
    n = len(fechas)
    rows = (n + cols - 1) // cols

    fig, axes = plt.subplots(rows, cols, figsize=(cols * 4.5, rows * 4.5))
    axes_flat = np.array(axes).reshape(-1) if n > 1 else [axes]

    for ax, fecha in zip(axes_flat, fechas):
        try:
            ms_path, mask_path = _stem_a_paths(fecha)
            rgb = _leer_rgb(ms_path)
            mask = _leer_mask(mask_path)

            ax.imshow(rgb)

            overlay = np.zeros((*mask.shape, 4), dtype=np.float32)
            overlay[mask > 0] = [1.0, 0.2, 0.2, 0.5]
            ax.imshow(overlay)

            color = _color_titulo(fecha, max_cc)
            ax.set_title(_titulo(fecha, ms_path), fontsize=8.5, color=color, fontweight="bold")
        except FileNotFoundError as e:
            log.warning(str(e))
            ax.set_title(f"{fecha}\nNo encontrada", fontsize=8.5, color="gray")
        ax.axis("off")

    for ax in axes_flat[n:]:
        ax.set_visible(False)

    patch_mask = mpatches.Patch(color="red", alpha=0.5, label="QA60 masked")
    patch_ok  = mpatches.Patch(color="green", label=f"cc_max ≤ {max_cc}%")
    patch_bad = mpatches.Patch(color="red",   label=f"cc_max > {max_cc}%")
    fig.legend(handles=[patch_mask, patch_ok, patch_bad],
               loc="lower center", ncol=3, fontsize=9, bbox_to_anchor=(0.5, 0.005))

    fig.suptitle(
        "Verificación visual — Sentinel-2 Necochea\n"
        "Título rojo = problemática  |  spec = estimación espectral propia",
        fontsize=11, y=1.01,
    )
    fig.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=150, bbox_inches="tight")
    log.info("Plot guardado en: %s", output)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--escenas", nargs="+", default=None,
                        help="Prefijos YYYY-MM-DD. Si se omite, usa el reporte CSV.")
    parser.add_argument("--top-problematicas", type=int, default=6,
                        help="Top-N escenas con mayor QA60-miss del reporte (default: 6)")
    parser.add_argument("--n-limpias", type=int, default=4,
                        help="Escenas limpias de referencia (default: 4)")
    parser.add_argument("--solo-estas", action="store_true")
    parser.add_argument("--max-cc", type=float, default=15.0)
    parser.add_argument("--output", type=Path, default=QA_DIR / "visual_check.png")
    args = parser.parse_args()

    if args.escenas and args.solo_estas:
        fechas = args.escenas
    elif args.escenas:
        clean_n = args.n_limpias
        reporte = seleccionar_desde_reporte(0, clean_n, args.max_cc)
        limpias = [f for f in reporte if f not in args.escenas][:clean_n]
        fechas = args.escenas + limpias
    else:
        fechas = seleccionar_desde_reporte(args.top_problematicas, args.n_limpias, args.max_cc)

    log.info("Visualizando %d escenas", len(fechas))
    graficar(fechas, args.output, max_cc=args.max_cc)


if __name__ == "__main__":
    main()
