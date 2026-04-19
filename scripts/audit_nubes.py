"""Auditoría de cobertura de nubes sobre las escenas Sentinel-2 descargadas.

Usa dos métricas complementarias:
  - cc_mask:      fracción de píxeles marcados por QA60 (CoastSat)
  - cc_spectral:  estimación propia por umbral espectral (detecta lo que QA60 falla)

Uso:
    python scripts/audit_nubes.py [--sitio necochea] [--sensor S2]

Salida:
    - Reporte en consola (total, stats, gaps, discrepancias QA60)
    - data/qa/cloud_cover.png
    - data/qa/cloud_cover_report.csv
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import rasterio

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
DATA_RAW = ROOT / "data" / "raw"
QA_DIR = ROOT / "data" / "qa"

# CoastSat S2 ms bands: 0=Blue, 1=Green, 2=Red, 3=NIR, 4=SWIR1
# Umbrales heurísticos para S2 reflectancia TOA (uint16, escala ~10000)
# Nubes: alta reflectancia en visible + NIR; agua: NIR bajo
_CC_BRIGHT_MIN = 1800   # reflectancia mínima en rojo para considerarlo "brillante"
_CC_NIR_MIN = 1200      # NIR mínimo para excluir agua (agua absorbe NIR)
_CC_BLUE_OVER_GREEN = 0.85  # Blue/Green ≥ ratio para cloud (no solo bruma o espuma)


def _parse_date(filename: str) -> pd.Timestamp:
    date_str = Path(filename).stem.split("_")[0]
    date_only = "-".join(date_str.split("-")[:3])
    return pd.Timestamp(date_only)


def _cloud_cover_mask(mask_path: Path) -> float:
    """CC según máscara QA60 de CoastSat [0–100]."""
    with rasterio.open(mask_path) as src:
        mask = src.read(1)
    return float((mask > 0).sum() / mask.size * 100) if mask.size else np.nan


def _cloud_cover_spectral(ms_path: Path) -> float:
    """CC estimado espectralmente: píxeles brillantes en visible+NIR (no agua) [0–100].

    Distingue nubes de agua costera usando que agua tiene NIR muy bajo.
    """
    with rasterio.open(ms_path) as src:
        data = src.read()  # (5, H, W) uint16: B, G, R, NIR, SWIR1

    blue, green, red, nir = data[0], data[1], data[2], data[3]

    valid = (red > 0) & (nir > 0)
    if valid.sum() == 0:
        return np.nan

    cloud = (
        valid
        & (red > _CC_BRIGHT_MIN)
        & (nir > _CC_NIR_MIN)
        & (blue.astype(float) >= green.astype(float) * _CC_BLUE_OVER_GREEN)
    )
    return float(cloud.sum() / valid.sum() * 100)


def cargar_escenas(sitio: str, sensor: str) -> pd.DataFrame:
    meta_dir = DATA_RAW / sitio / sensor / "meta"
    mask_dir = DATA_RAW / sitio / sensor / "mask"
    ms_dir   = DATA_RAW / sitio / sensor / "ms"

    if not meta_dir.exists():
        log.error("No existe directorio de metadata: %s", meta_dir)
        sys.exit(1)

    registros = []
    for txt in sorted(meta_dir.glob("*.txt")):
        fecha = _parse_date(txt.name)
        stem = txt.stem
        mask_path = mask_dir / f"{stem}_mask.tif"
        ms_path   = ms_dir   / f"{stem}_ms.tif"

        if not mask_path.exists() or not ms_path.exists():
            log.warning("Faltan archivos para %s — se omite", txt.name)
            continue

        cc_mask = _cloud_cover_mask(mask_path)
        cc_spec = _cloud_cover_spectral(ms_path)
        registros.append({
            "fecha": fecha,
            "archivo": txt.name,
            "cc_mask": cc_mask,
            "cc_spectral": cc_spec,
            "cc_max": max(cc_mask, cc_spec),
            "qa60_miss": max(0.0, cc_spec - cc_mask),  # cuánto subestima QA60
        })

    if not registros:
        log.error("No se encontraron escenas.")
        sys.exit(1)

    df = pd.DataFrame(registros).sort_values("fecha").reset_index(drop=True)
    df["mes"] = df["fecha"].dt.to_period("M")
    return df


def reportar(df: pd.DataFrame, max_cc: float = 15.0) -> bool:
    log.info("=" * 65)
    log.info("AUDITORÍA DE NUBES — Sentinel-2")
    log.info("=" * 65)
    log.info("Total de escenas : %d", len(df))
    log.info("Período          : %s → %s", df["fecha"].min().date(), df["fecha"].max().date())
    log.info("")
    log.info("              media    máx    mín")
    log.info("  cc_mask  :  %5.1f%%  %5.1f%%  %5.1f%%  (QA60)",
             df["cc_mask"].mean(), df["cc_mask"].max(), df["cc_mask"].min())
    log.info("  cc_spec  :  %5.1f%%  %5.1f%%  %5.1f%%  (espectral)",
             df["cc_spectral"].mean(), df["cc_spectral"].max(), df["cc_spectral"].min())

    # Escenas problemáticas según cc_max
    problemas = df[df["cc_max"] > max_cc].sort_values("cc_max", ascending=False)
    log.info("")
    log.info("Escenas con cc_max > %.0f%%: %d", max_cc, len(problemas))
    for _, row in problemas.iterrows():
        flag = "⚠ QA60 miss" if row["qa60_miss"] > 10 else ""
        log.warning("  %s  mask=%4.1f%%  spec=%4.1f%%  %s",
                    row["archivo"], row["cc_mask"], row["cc_spectral"], flag)

    # Discrepancias QA60 significativas (spec >> mask)
    miss = df[df["qa60_miss"] > 10].sort_values("qa60_miss", ascending=False)
    if not miss.empty:
        log.warning("")
        log.warning("Escenas donde QA60 subestima >10pp (nubes no detectadas): %d", len(miss))
        for _, row in miss.iterrows():
            log.warning("  %s  mask=%.1f%%  spec=%.1f%%  (Δ=%.1f%%)",
                        row["archivo"], row["cc_mask"], row["cc_spectral"], row["qa60_miss"])

    # Escenas por mes y gaps
    por_mes = df.groupby("mes").size()
    log.info("")
    log.info("Escenas por mes:")
    for mes, n in por_mes.items():
        log.info("  %s: %d", mes, n)

    rango = pd.period_range(df["mes"].min(), df["mes"].max(), freq="M")
    meses_sin = [str(m) for m in rango if m not in por_mes.index]
    if meses_sin:
        log.warning("Meses sin escenas (%d): %s", len(meses_sin), ", ".join(meses_sin))
    else:
        log.info("Sin gaps temporales.")

    cobertura_meses = len(por_mes) / len(rango) * 100
    sin_exceso = (df["cc_max"] <= max_cc).all()
    cobertura_ok = cobertura_meses >= 80.0

    log.info("")
    log.info("Criterio de aceptación:")
    log.info("  ≥1 escena en ≥80%% de los meses : %.1f%% → %s",
             cobertura_meses, "OK" if cobertura_ok else "FALLA")
    log.info("  Ninguna con cc_max > %.0f%%       : %s",
             max_cc, "OK" if sin_exceso else "FALLA — ver lista arriba")

    return cobertura_ok and sin_exceso


def graficar(df: pd.DataFrame, max_cc: float, output_path: Path) -> None:
    fig, axes = plt.subplots(3, 1, figsize=(13, 10),
                             gridspec_kw={"height_ratios": [3, 2, 1]})

    # Panel 1: cc_mask vs cc_spectral
    ax = axes[0]
    ax.scatter(df["fecha"], df["cc_mask"],     s=14, alpha=0.6, color="steelblue",  label="cc_mask (QA60)")
    ax.scatter(df["fecha"], df["cc_spectral"], s=14, alpha=0.6, color="darkorange", label="cc_spectral")
    ax.axhline(max_cc, color="red", linestyle="--", linewidth=1, label=f"Umbral {max_cc}%")
    ax.set_ylabel("Cloud cover (%)")
    ax.set_title("Cobertura de nubes — Sentinel-2 Necochea (2022–2024)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha="right")
    ax.legend(fontsize=9)
    ax.set_ylim(-1, max(df[["cc_mask","cc_spectral"]].max().max() + 5, max_cc + 5))
    ax.grid(True, alpha=0.3)

    # Panel 2: discrepancia QA60 (qa60_miss)
    ax2 = axes[1]
    colors = ["crimson" if v > 10 else "gray" for v in df["qa60_miss"]]
    ax2.bar(df["fecha"], df["qa60_miss"], width=1.5, color=colors, alpha=0.8)
    ax2.axhline(10, color="crimson", linestyle=":", linewidth=1, label="Umbral discrepancia 10pp")
    ax2.set_ylabel("QA60 miss (pp)")
    ax2.set_title("Subestimación de QA60 (cc_spectral − cc_mask)", fontsize=10)
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax2.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    plt.setp(ax2.xaxis.get_majorticklabels(), rotation=45, ha="right")
    ax2.legend(fontsize=8)
    ax2.grid(True, alpha=0.3)

    # Panel 3: escenas por mes
    ax3 = axes[2]
    por_mes = df.groupby("mes").size()
    ax3.bar([m.to_timestamp() for m in por_mes.index], por_mes.values, width=20,
            color="teal", alpha=0.7)
    ax3.axhline(1, color="orange", linestyle=":", linewidth=1)
    ax3.set_ylabel("Escenas/mes")
    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax3.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    plt.setp(ax3.xaxis.get_majorticklabels(), rotation=45, ha="right")
    ax3.grid(True, alpha=0.3)

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    log.info("Plot guardado en: %s", output_path)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Auditoría de cobertura de nubes")
    parser.add_argument("--sitio", default="necochea")
    parser.add_argument("--sensor", default="S2")
    parser.add_argument("--max-cc", type=float, default=15.0)
    parser.add_argument("--output", type=Path, default=QA_DIR / "cloud_cover.png")
    args = parser.parse_args()

    df = cargar_escenas(args.sitio, args.sensor)
    ok = reportar(df, max_cc=args.max_cc)

    csv_path = args.output.with_suffix(".csv").with_stem("cloud_cover_report")
    df.to_csv(QA_DIR / "cloud_cover_report.csv", index=False)
    log.info("CSV guardado en: %s", QA_DIR / "cloud_cover_report.csv")

    graficar(df, max_cc=args.max_cc, output_path=args.output)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
