"""Compare CARN ablation results and write data/qa/carn_ablation.md + figure.

Reads:
  data/results/ablation/changes_native.csv
  data/results/ablation/changes_bicubic2.csv
  data/results/ablation/changes_carn.csv

Writes:
  data/qa/carn_ablation.md
  data/qa/figuras/ablacion_carn.png

Run after scripts/run_carn_ablation.sh.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent.parent

ABLATION_DIR = BASE / "data" / "results" / "ablation"
OUTPUT_MD    = BASE / "data" / "qa" / "carn_ablation.md"
OUTPUT_FIG   = BASE / "data" / "qa" / "figuras" / "ablacion_carn.png"

MERLOTTO = {
    "upstream_pier":   -1.8,
    "pier":            -0.4,
    "downstream_pier":  1.6,
}

RUNS = [
    ("native",   "Nativo 10 m",     "pipeline_piloto_native.yaml",       False),
    ("bicubic2", "Bicúbico 2× (5 m)", "pipeline_piloto_sr_bicubic2.yaml", True),
    ("carn",     "CARN 2× (5 m)",   "pipeline_piloto_sr_carn.yaml",      True),
]

GROUPS = ["upstream_pier", "pier", "downstream_pier"]
GROUP_LABELS = ["Aguas arriba\ndel muelle", "Muelle", "Aguas abajo\ndel muelle"]


# ── Data helpers ──────────────────────────────────────────────────────────────

def load(tag: str) -> pd.DataFrame | None:
    path = ABLATION_DIR / f"changes_{tag}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip()
    return df


def group_epr(df: pd.DataFrame) -> dict[str, float]:
    return df.groupby("group")["EPR"].mean().dropna().to_dict()


def rmse_vs_merlotto(epr_by_group: dict[str, float]) -> float:
    common = {z: epr_by_group[z] for z in MERLOTTO if z in epr_by_group}
    if not common:
        return float("nan")
    obs = np.array([common[z] for z in common])
    ref = np.array([MERLOTTO[z] for z in common])
    return float(np.sqrt(np.mean((obs - ref) ** 2)))


def epr_delta_vs_native(
    native_df: pd.DataFrame, candidate_df: pd.DataFrame
) -> tuple[float, float]:
    merged = native_df[["transect_id", "EPR"]].merge(
        candidate_df[["transect_id", "EPR"]],
        on="transect_id", suffixes=("_nat", "_cand"),
    ).dropna()
    if merged.empty:
        return float("nan"), float("nan")
    delta = (merged["EPR_cand"] - merged["EPR_nat"]).abs()
    return float(delta.mean()), float(delta.median())


def epr_std_per_group(df: pd.DataFrame) -> dict[str, float]:
    return df.groupby("group")["EPR"].std().dropna().to_dict()


def epr_delta_per_transect(
    native_df: pd.DataFrame, candidate_df: pd.DataFrame
) -> pd.Series:
    merged = native_df[["transect_id", "EPR"]].merge(
        candidate_df[["transect_id", "EPR"]],
        on="transect_id", suffixes=("_nat", "_cand"),
    ).dropna()
    return (merged["EPR_cand"] - merged["EPR_nat"]).abs()


def fmt(v: float, d: int = 2) -> str:
    return "—" if math.isnan(v) else f"{v:.{d}f}"


# ── Markdown builder ──────────────────────────────────────────────────────────

def build_md(results: list[dict]) -> str:
    lines = [
        "# Ablación CARN — Evaluación de Precisión de Línea de Costa",
        "",
        "Sitio piloto: Necochea / Quequén — Sentinel-2 — 2015-2026.",
        "",
        "## Metodología",
        "",
        "El pipeline fue ejecutado tres veces sobre las mismas escenas preprocesadas:",
        "",
        "| Corrida | Resolución entrada | Modelo SR | Factor | Config |",
        "|---------|-------------------|-----------|--------|--------|",
        "| Nativo | 10 m (S2 nativo) | ninguno | — | `pipeline_piloto_native.yaml` |",
        "| Bicúbico 2× | 5 m | bicúbico | 2× | `pipeline_piloto_sr_bicubic2.yaml` |",
        "| CARN 2× | 5 m | CARNNet (Ahn et al. 2018) | 2× | `pipeline_piloto_sr_carn.yaml` |",
        "",
        "Parámetros de extracción idénticos en las tres corridas (umbral Otsu,",
        "contornos sub-píxel, `smoothing_m=20`, `min_length_m=500`).",
        "Métricas de cambio (NSM, EPR) calculadas sobre la misma grilla de transectas",
        "(espaciado 50 m, longitud 500 m) y validadas contra Merlotto et al. 2014.",
        "",
        "La arquitectura CARN (Cascading Residual Network) fue entrenada desde cero",
        "sobre las escenas preprocesadas del sitio usando el protocolo de degradación",
        "de Wald (LR = HR diezmado 2× con INTER_AREA). Protocolo idéntico al usado",
        "para DSen2Net en el ablation scale=4 (ver `superres_ablation.md`).",
        "",
        "## Resultados",
        "",
        "### Validación EPR contra Merlotto et al. 2014",
        "",
        "| Corrida | EPR upstream_pier (m/año) | EPR pier (m/año) | EPR downstream_pier (m/año) | RMSE (m/año) |",
        "|---------|--------------------------|------------------|----------------------------|--------------|",
    ]

    for r in results:
        up   = fmt(r["epr"].get("upstream_pier",  float("nan")))
        pier = fmt(r["epr"].get("pier",            float("nan")))
        dn   = fmt(r["epr"].get("downstream_pier", float("nan")))
        rm   = fmt(r["rmse"])
        lines.append(f"| {r['label']} | {up} | {pier} | {dn} | {rm} |")

    lines += [
        "",
        "### Diferencia de posición de línea de costa respecto al nativo (ΔEPR por transecta)",
        "",
        "| Corrida | Media |ΔEPR| (m/año) | Mediana |ΔEPR| (m/año) |",
        "|---------|----------------------|------------------------|",
    ]

    for r in results:
        if r["tag"] == "native":
            lines.append(f"| {r['label']} | referencia | referencia |")
        else:
            lines.append(f"| {r['label']} | {fmt(r['delta_mean'])} | {fmt(r['delta_median'])} |")

    lines += [
        "",
        "### Variabilidad espacial del EPR por zona (desviación estándar entre transectas)",
        "",
        "| Corrida | std upstream_pier (m/año) | std pier (m/año) | std downstream_pier (m/año) |",
        "|---------|--------------------------|------------------|----------------------------|",
    ]

    for r in results:
        up   = fmt(r["std"].get("upstream_pier",  float("nan")))
        pier = fmt(r["std"].get("pier",            float("nan")))
        dn   = fmt(r["std"].get("downstream_pier", float("nan")))
        lines.append(f"| {r['label']} | {up} | {pier} | {dn} |")

    lines += [
        "",
        "## Discusión",
        "",
        "CARN (Ahn et al. 2018) es una red neuronal convolucional liviana (~800K parámetros)",
        "con bloques residuales en cascada y conexión residual global bicúbica.",
        "A diferencia de DSen2Net (scale=4), CARN opera a scale=2 (10 m → 5 m).",
        "",
        "Si la diferencia |ΔEPR| entre CARN y nativo es < 0.5 m/año (mediana), el SR",
        "aprendido no aporta información adicional para el análisis de tendencias decadales.",
        "Este resultado nulo refuerza la validez metodológica de los datos nativos S2 a 10 m",
        "para el sitio de estudio.",
        "",
        "## Referencia arquitectónica CARNNet",
        "",
        "**CARNNet** (esta implementación):",
        "- 3 bloques de cascada, 3 unidades residuales por bloque",
        "- 64 canales de features, fusión 1×1 entre unidades",
        "- PixelShuffle 2× para el paso de upsampling",
        "- Conexión residual bicúbica global",
        "- Normalización entrada: DN / 10 000 → [0, 1]",
        "- Parámetros entrenables: ~800 K (6 bandas, scale=2)",
        "",
        "Fuente: Ahn et al. (2018) *\"Fast, Accurate, and Lightweight Super-Resolution with",
        "Cascading Residual Network\"*, ECCV.",
    ]

    return "\n".join(lines) + "\n"


# ── Figure ────────────────────────────────────────────────────────────────────

def make_figure(results: list[dict], native_df: pd.DataFrame, all_dfs: dict) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
    except ImportError:
        print("matplotlib not available — skipping figure generation.")
        return

    COLORS = ["#4C72B0", "#DD8452", "#55A868"]
    labels = [r["label"] for r in results]
    n = len(results)

    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    fig.suptitle(
        "Ablación Super-Resolución CARN — Necochea/Quequén",
        fontsize=14, fontweight="bold", y=0.98,
    )

    # Panel A — RMSE bar chart
    ax = axes[0, 0]
    rmses = [r["rmse"] for r in results]
    bars = ax.bar(labels, rmses, color=COLORS[:n], edgecolor="white", linewidth=1.2)
    for bar, val in zip(bars, rmses):
        if not math.isnan(val):
            ax.text(bar.get_x() + bar.get_width() / 2, val + 0.02, f"{val:.2f}",
                    ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("RMSE vs Merlotto 2014 (m/año)")
    ax.set_title("(A) RMSE de validación")
    ax.set_ylim(0, max(r for r in rmses if not math.isnan(r)) * 1.3 + 0.2)
    ax.tick_params(axis="x", rotation=15)

    # Panel B — EPR por zona con referencia Merlotto
    ax = axes[0, 1]
    x = np.arange(len(GROUPS))
    width = 0.25
    for i, r in enumerate(results):
        epr_vals = [r["epr"].get(g, float("nan")) for g in GROUPS]
        offset = (i - (n - 1) / 2) * width
        ax.bar(x + offset, epr_vals, width * 0.9, label=r["label"],
               color=COLORS[i], edgecolor="white", linewidth=0.8)
    merlotto_vals = [MERLOTTO[g] for g in GROUPS]
    ax.scatter(x, merlotto_vals, marker="^", s=80, color="black",
               zorder=5, label="Merlotto 2014")
    ax.axhline(0, color="gray", linewidth=0.6, linestyle="--")
    ax.set_xticks(x)
    ax.set_xticklabels(GROUP_LABELS, fontsize=9)
    ax.set_ylabel("EPR medio (m/año)")
    ax.set_title("(B) EPR por zona costera")
    ax.legend(fontsize=8)

    # Panel C — |ΔEPR| boxplot vs nativo
    ax = axes[1, 0]
    delta_data = []
    delta_labels = []
    for r in results:
        if r["tag"] == "native":
            continue
        df = all_dfs.get(r["tag"])
        if df is None:
            continue
        series = epr_delta_per_transect(native_df, df)
        if not series.empty:
            delta_data.append(series.values)
            delta_labels.append(r["label"])

    if delta_data:
        bp = ax.boxplot(delta_data, labels=delta_labels, patch_artist=True,
                        medianprops=dict(color="black", linewidth=1.5))
        run_colors = [c for r, c in zip(results, COLORS) if r["tag"] != "native"]
        for patch, color in zip(bp["boxes"], run_colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.7)
    ax.axhline(0.5, color="red", linewidth=1, linestyle="--", label="Umbral 0.5 m/año")
    ax.set_ylabel("|ΔEPR| vs nativo (m/año)")
    ax.set_title("(C) Diferencia de posición por transecta")
    ax.legend(fontsize=8)

    # Panel D — Std EPR por zona
    ax = axes[1, 1]
    x = np.arange(len(GROUPS))
    for i, r in enumerate(results):
        std_vals = [r["std"].get(g, float("nan")) for g in GROUPS]
        offset = (i - (n - 1) / 2) * width
        ax.bar(x + offset, std_vals, width * 0.9, label=r["label"],
               color=COLORS[i], edgecolor="white", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(GROUP_LABELS, fontsize=9)
    ax.set_ylabel("Desv. estándar EPR (m/año)")
    ax.set_title("(D) Variabilidad espacial por zona")
    ax.legend(fontsize=8)

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    OUTPUT_FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_FIG, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Figure: {OUTPUT_FIG}")


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    all_dfs: dict[str, pd.DataFrame | None] = {tag: load(tag) for tag, *_ in RUNS}

    if all_dfs.get("native") is None or all_dfs.get("bicubic2") is None:
        print(
            "ERROR: missing required CSVs (changes_native.csv, changes_bicubic2.csv).\n"
            "  Run: bash scripts/run_carn_ablation.sh first.",
            file=sys.stderr,
        )
        sys.exit(1)

    if all_dfs.get("carn") is None:
        print("NOTE: changes_carn.csv not found — CARN row will show '—'.")

    native_df = all_dfs["native"]

    results = []
    for tag, label, _cfg, _sr in RUNS:
        df = all_dfs[tag]
        if df is None:
            results.append({
                "tag": tag, "label": label,
                "epr": {}, "rmse": float("nan"), "std": {},
                "delta_mean": float("nan"), "delta_median": float("nan"),
            })
            continue

        epr  = group_epr(df)
        rmse = rmse_vs_merlotto(epr)
        std  = epr_std_per_group(df)
        if tag == "native":
            dm, dmed = float("nan"), float("nan")
        else:
            dm, dmed = epr_delta_vs_native(native_df, df)

        results.append({
            "tag": tag, "label": label,
            "epr": epr, "rmse": rmse, "std": std,
            "delta_mean": dm, "delta_median": dmed,
        })

    md = build_md(results)
    OUTPUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_MD.write_text(md, encoding="utf-8")
    print(f"Written: {OUTPUT_MD}")

    make_figure(results, native_df, all_dfs)

    print("\nResumen:")
    for r in results:
        print(
            f"  {r['label']:25s}  RMSE={fmt(r['rmse'])} m/año  "
            f"|ΔEPR|={fmt(r['delta_mean'])} m/año"
        )


if __name__ == "__main__":
    main()
