"""AWEInsh bias analysis — systematic vs zone-dependent.

Reads:
  data/results/comparison_per_transect.csv  (mean_diff_m per transect × index pair)
  data/results/transects.geojson            (transect_id → group, distance_m)

Writes:
  data/qa/aweinsh_bias.md                   (markdown with stats + Kruskal-Wallis)
  data/qa/figuras/aweinsh_bias_boxplot.png  (boxplot Δ by zone)
  data/qa/figuras/aweinsh_bias_scatter.png  (Δ vs distance to pier)
"""
from __future__ import annotations
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import kruskal

ROOT = Path(__file__).resolve().parent.parent
CSV  = ROOT / "data" / "results" / "comparison_per_transect.csv"
GJ   = ROOT / "data" / "results" / "transects.geojson"
OUT_MD  = ROOT / "data" / "qa" / "aweinsh_bias.md"
OUT_FIG = ROOT / "data" / "qa" / "figuras"
OUT_FIG.mkdir(parents=True, exist_ok=True)


def load_with_groups() -> pd.DataFrame:
    df = pd.read_csv(CSV)
    gj = json.loads(GJ.read_text())
    meta = pd.DataFrame(
        [{"transect_id": f["properties"]["transect_id"],
          "group":       f["properties"].get("group"),
          "distance_m":  f["properties"].get("distance_m")}
         for f in gj["features"]]
    )
    return df.merge(meta, on="transect_id", how="left")


def per_zone_stats(df: pd.DataFrame, pair: str) -> pd.DataFrame:
    a, b = pair.split("-")
    sub = df[(df.index_a == a) & (df.index_b == b) & (df.group != "unassigned")]
    return (sub.groupby("group")["mean_diff_m"]
              .agg(["count", "mean", "std", "median",
                    lambda x: np.percentile(x, 25),
                    lambda x: np.percentile(x, 75)])
              .rename(columns={"<lambda_0>": "q25", "<lambda_1>": "q75"})
              .round(2))


def kruskal_pair(df: pd.DataFrame, pair: str) -> tuple[float, float, int]:
    a, b = pair.split("-")
    sub = df[(df.index_a == a) & (df.index_b == b) & (df.group != "unassigned")]
    groups = [sub[sub.group == g]["mean_diff_m"].values
              for g in ["upstream_pier", "pier", "downstream_pier"]
              if (sub.group == g).any()]
    if len(groups) < 2:
        return float("nan"), float("nan"), 0
    H, p = kruskal(*groups)
    return float(H), float(p), len(groups)


def correlation_with_distance(df: pd.DataFrame, pair: str) -> tuple[float, float]:
    a, b = pair.split("-")
    sub = df[(df.index_a == a) & (df.index_b == b) & (df.group != "unassigned")
             & df["distance_m"].notna()].dropna(subset=["mean_diff_m"])
    if len(sub) < 3:
        return float("nan"), float("nan")
    r = np.corrcoef(sub["distance_m"], sub["mean_diff_m"])[0, 1]
    # Pearson p-value via Fisher z (large-N approx)
    n = len(sub)
    z = 0.5 * np.log((1 + r) / (1 - r))
    se = 1 / np.sqrt(n - 3)
    from scipy.stats import norm
    p = 2 * (1 - norm.cdf(abs(z) / se))
    return float(r), float(p)


def plot_boxplot(df: pd.DataFrame, pair: str, out: Path) -> None:
    a, b = pair.split("-")
    sub = df[(df.index_a == a) & (df.index_b == b) & (df.group != "unassigned")]
    order = ["upstream_pier", "pier", "downstream_pier"]
    data = [sub[sub.group == g]["mean_diff_m"].values for g in order]
    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=150)
    ax.boxplot(data, labels=order, showmeans=True)
    ax.axhline(0, color="grey", linewidth=0.8, linestyle="--")
    ax.set_ylabel(f"Δ posición (m): {a} − {b}")
    ax.set_title(f"Sesgo {a.upper()} respecto a {b.upper()} por zona")
    ax.grid(True, axis="y", linewidth=0.3, alpha=0.5)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def plot_scatter_distance(df: pd.DataFrame, pair: str, out: Path) -> None:
    a, b = pair.split("-")
    sub = df[(df.index_a == a) & (df.index_b == b) & (df.group != "unassigned")
             & df["distance_m"].notna()]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    colors = {"upstream_pier": "tab:blue", "pier": "tab:orange",
              "downstream_pier": "tab:green"}
    for g, c in colors.items():
        s = sub[sub.group == g]
        ax.scatter(s["distance_m"] / 1000, s["mean_diff_m"],
                   s=12, alpha=0.7, color=c, label=g)
    if len(sub) >= 3:
        coef = np.polyfit(sub["distance_m"], sub["mean_diff_m"], 1)
        xline = np.linspace(sub["distance_m"].min(), sub["distance_m"].max(), 50)
        ax.plot(xline / 1000, np.polyval(coef, xline),
                color="black", linewidth=1.0, linestyle="--",
                label=f"tend. lineal: {coef[0]*1000:+.2f} m/km")
    ax.axhline(0, color="grey", linewidth=0.8, linestyle="--")
    ax.set_xlabel("Distancia a lo largo de la baseline (km, W→E)")
    ax.set_ylabel(f"Δ posición (m): {a} − {b}")
    ax.set_title(f"Sesgo {a.upper()} vs distancia (referencia {b.upper()})")
    ax.legend(loc="best", fontsize=8)
    ax.grid(True, linewidth=0.3, alpha=0.5)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def main() -> None:
    df = load_with_groups()

    # AWEInsh vs NDWI as primary; AWEInsh vs MNDWI as secondary
    primary = "aweinsh-ndwi"
    secondary = "aweinsh-mndwi"

    z_pri = per_zone_stats(df, primary)
    z_sec = per_zone_stats(df, secondary)
    H_pri, p_pri, _ = kruskal_pair(df, primary)
    H_sec, p_sec, _ = kruskal_pair(df, secondary)
    r_pri, pr_pri  = correlation_with_distance(df, primary)
    r_sec, pr_sec  = correlation_with_distance(df, secondary)

    plot_boxplot(df, primary,   OUT_FIG / "aweinsh_bias_boxplot_vs_ndwi.png")
    plot_boxplot(df, secondary, OUT_FIG / "aweinsh_bias_boxplot_vs_mndwi.png")
    plot_scatter_distance(df, primary,   OUT_FIG / "aweinsh_bias_scatter_vs_ndwi.png")
    plot_scatter_distance(df, secondary, OUT_FIG / "aweinsh_bias_scatter_vs_mndwi.png")

    md = []
    md.append("# AWEInsh — análisis de sesgo sistemático vs zona-dependiente\n")
    md.append("Comparación de la posición de la línea de costa AWEInsh respecto a "
              "NDWI (referencia primaria) y MNDWI (referencia secundaria), agregada "
              "por zona del muelle.\n")

    md.append("## Estadísticos por zona — AWEInsh vs NDWI (m)\n")
    md.append(z_pri.to_markdown())
    md.append("\n")
    md.append(f"**Kruskal-Wallis** entre zonas (H₀: misma distribución): "
              f"H = {H_pri:.3f}, p = {p_pri:.4f}\n")
    md.append(f"**Correlación Δ vs distancia** (Pearson): "
              f"r = {r_pri:.3f}, p = {pr_pri:.4f}\n")

    md.append("\n## Estadísticos por zona — AWEInsh vs MNDWI (m)\n")
    md.append(z_sec.to_markdown())
    md.append("\n")
    md.append(f"**Kruskal-Wallis** entre zonas: H = {H_sec:.3f}, p = {p_sec:.4f}\n")
    md.append(f"**Correlación Δ vs distancia** (Pearson): "
              f"r = {r_sec:.3f}, p = {pr_sec:.4f}\n")

    md.append("\n## Lectura\n")
    if p_pri < 0.05:
        md.append(f"- p < 0.05 en Kruskal-Wallis vs NDWI → el sesgo AWEInsh **varía "
                  f"significativamente entre zonas** (rechazo H₀ de igualdad).\n")
    else:
        md.append(f"- p ≥ 0.05 en Kruskal-Wallis vs NDWI → no se rechaza H₀; "
                  f"el sesgo es **estadísticamente uniforme entre zonas**.\n")
    if abs(r_pri) > 0.3 and pr_pri < 0.05:
        md.append(f"- Correlación moderada con distancia (r = {r_pri:.3f}, p < 0.05): "
                  f"el sesgo presenta gradiente espacial sugerente de pluma turbia "
                  f"asociada al muelle.\n")
    else:
        md.append(f"- Correlación con distancia débil o no significativa "
                  f"(r = {r_pri:.3f}, p = {pr_pri:.3f}): el sesgo es predominantemente "
                  f"**sistemático** (offset constante).\n")

    md.append("\n## Figuras\n")
    md.append("- `figuras/aweinsh_bias_boxplot_vs_ndwi.png`\n")
    md.append("- `figuras/aweinsh_bias_boxplot_vs_mndwi.png`\n")
    md.append("- `figuras/aweinsh_bias_scatter_vs_ndwi.png`\n")
    md.append("- `figuras/aweinsh_bias_scatter_vs_mndwi.png`\n")

    OUT_MD.write_text("".join(md))
    print(f"Wrote {OUT_MD}")
    print(f"\nSummary AWEInsh vs NDWI:")
    print(z_pri.to_string())
    print(f"\nKruskal-Wallis: H={H_pri:.3f} p={p_pri:.4f}")
    print(f"Pearson Δ vs distance: r={r_pri:.3f} p={pr_pri:.4f}")


if __name__ == "__main__":
    main()
