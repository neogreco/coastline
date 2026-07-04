"""Generate data/external/tides_quequen.csv from SHN Argentina predictions.

Steps:
  1. Scrape high/low tide tables from hidro.gob.ar for 2022-2024 (QUEQ port).
  2. Cosine-interpolate to hourly time series.
  3. Fit harmonic constituents (M2, S2, N2, K1, O1, K2, P1, Q1) via uptide.
  4. Predict hourly for 2016-2024 using the fitted constituents.
  5. Convert from SHN chart datum → MSL (subtract mean level).
  6. Write CSV with columns: datetime (ISO-8601 UTC), height_m.

SHN times are in ART (UTC-3); converted to UTC by +3 h.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import uptide

BASE      = Path(__file__).resolve().parent.parent
OUT_CSV   = BASE / "data" / "external" / "tides_quequen.csv"
SHN_URL   = "https://www.hidro.gob.ar/oceanografia/Tmareas/RE_TablasDeMarea.asp"
SHN_REF   = "https://www.hidro.gob.ar/oceanografia/Tmareas/Form_TMareas.asp"

# Constituents to fit
CONSTITUENTS = ["M2", "S2", "N2", "K1", "O1", "K2", "P1", "Q1"]

# Puerto Quequén coordinates (for uptide epoch reference)
LAT = -38.55
LON = -58.70


# ── 1. Scrape SHN ─────────────────────────────────────────────────────────────

def _scrape_month(year: int, month: int) -> pd.DataFrame:
    """Return DataFrame with columns [datetime_art, height_chart] for one month."""
    resp = requests.post(
        SHN_URL,
        data={"FAnio": str(year), "Localidad": "QUEQ", "FMes": f"{month:02d}"},
        headers={"Referer": SHN_REF},
        timeout=30,
    )
    html = resp.text

    rows = re.findall(r"<tr[^>]*>.*?</tr>", html, re.DOTALL)

    records: list[dict] = []
    current_day: int | None = None

    for row in rows:
        clean = re.sub(r"<[^>]+>", " ", row)
        clean = re.sub(r"&[a-z]+;", "", clean)
        clean = re.sub(r"\s+", " ", clean).strip()

        # Row with leading day number: "01 04:37 1,64"
        m = re.match(r"^(\d{1,2})\s+(\d{2}:\d{2})\s+([\d,]+)$", clean)
        if m:
            current_day = int(m.group(1))
            records.append({
                "day": current_day,
                "time": m.group(2),
                "height": float(m.group(3).replace(",", ".")),
            })
            continue

        # Continuation row (same day): "11:41 0,23"
        m = re.match(r"^(\d{2}:\d{2})\s+([\d,]+)$", clean)
        if m and current_day is not None:
            records.append({
                "day": current_day,
                "time": m.group(1),
                "height": float(m.group(2).replace(",", ".")),
            })

    if not records:
        print(f"  WARNING: no data parsed for {year}-{month:02d}")
        return pd.DataFrame(columns=["datetime_art", "height_chart"])

    df = pd.DataFrame(records)
    df["datetime_art"] = pd.to_datetime(
        df["day"].apply(lambda d: f"{year}-{month:02d}-{d:02d}") + " " + df["time"]
    )
    df = df.rename(columns={"height": "height_chart"})[["datetime_art", "height_chart"]]
    df = df.sort_values("datetime_art").reset_index(drop=True)
    return df


def scrape_shn(years: list[int]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for year in years:
        for month in range(1, 13):
            print(f"  Scraping {year}-{month:02d}...", end=" ", flush=True)
            df = _scrape_month(year, month)
            print(f"{len(df)} events")
            frames.append(df)
            time.sleep(0.4)   # polite delay
    return pd.concat(frames, ignore_index=True).sort_values("datetime_art").reset_index(drop=True)


# ── 2. Cosine interpolation to hourly ─────────────────────────────────────────

def hl_to_hourly(hl: pd.DataFrame, start: datetime, end: datetime) -> pd.DataFrame:
    """Cosine-interpolate high/low tide events to hourly resolution.

    Between consecutive H/L events (t0,h0) and (t1,h1):
        height(t) = mean + amp * cos(pi*(t-t0)/(t1-t0))
    """
    # Convert to numpy timestamps (seconds since epoch)
    t_hl  = hl["datetime_art"].values.astype("datetime64[s]").astype(np.int64)
    h_hl  = hl["height_chart"].values

    # Build hourly grid (ART)
    hourly_idx = pd.date_range(start, end, freq="h")
    t_hr = hourly_idx.values.astype("datetime64[s]").astype(np.int64)

    heights = np.full(len(t_hr), np.nan)

    for i in range(len(t_hl) - 1):
        t0, t1 = t_hl[i], t_hl[i + 1]
        h0, h1 = h_hl[i], h_hl[i + 1]
        mask = (t_hr >= t0) & (t_hr < t1)
        frac = (t_hr[mask] - t0) / (t1 - t0)
        heights[mask] = (h0 + h1) / 2 + (h0 - h1) / 2 * np.cos(np.pi * frac)

    # Fill edges
    first_valid = np.argmax(~np.isnan(heights))
    last_valid  = len(heights) - 1 - np.argmax(~np.isnan(heights[::-1]))
    if first_valid > 0:
        heights[:first_valid] = heights[first_valid]
    if last_valid < len(heights) - 1:
        heights[last_valid + 1:] = heights[last_valid]

    return pd.DataFrame({"datetime_art": hourly_idx, "height_chart": heights})


# ── 3. Fit harmonic constituents ───────────────────────────────────────────────

def fit_constituents(hourly: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Fit tidal harmonic constituents using uptide."""
    # uptide needs time in seconds since a reference epoch (UTC)
    epoch = datetime(2022, 1, 1, tzinfo=timezone.utc)

    # Convert ART → UTC (+3h), strip tz for arithmetic
    t_utc = hourly["datetime_art"] + pd.Timedelta(hours=3)
    epoch_naive = pd.Timestamp(epoch.replace(tzinfo=None))
    t_sec = (t_utc - epoch_naive).dt.total_seconds().values

    heights = hourly["height_chart"].values
    valid   = ~np.isnan(heights)

    tide = uptide.Tides(CONSTITUENTS)
    tide.set_initial_time(epoch)

    amp, pha = uptide.harmonic_analysis(tide, heights[valid], t_sec[valid])
    print(f"  Fitted {len(CONSTITUENTS)} constituents. Amplitudes: " +
          ", ".join(f"{c}={a:.3f}m" for c, a in zip(CONSTITUENTS, amp)))
    return amp, pha


# ── 4. Predict hourly for full period ─────────────────────────────────────────

def predict_hourly(
    amp: np.ndarray,
    pha: np.ndarray,
    start: datetime,
    end: datetime,
    msl_offset: float,
) -> pd.DataFrame:
    """Generate hourly tide predictions and convert to MSL."""
    epoch = datetime(2022, 1, 1, tzinfo=timezone.utc)
    tide  = uptide.Tides(CONSTITUENTS)
    tide.set_initial_time(epoch)

    hourly_utc = pd.date_range(
        start.replace(tzinfo=timezone.utc),
        end.replace(tzinfo=timezone.utc),
        freq="h",
    )
    t_sec = np.array([(t - pd.Timestamp(epoch)).total_seconds() for t in hourly_utc])

    # from_amplitude_phase returns the oscillatory signal centred on 0,
    # which is already height relative to MSL (harmonic_analysis discards the
    # non-zero mean of the chart-datum input as a residual).
    heights_msl = tide.from_amplitude_phase(amp, pha, t_sec)

    return pd.DataFrame({
        "datetime": hourly_utc.strftime("%Y-%m-%dT%H:%M:%S"),
        "height_m": np.round(heights_msl, 3),
    })


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 60)
    print("  Tide generator — Puerto Quequén (SHN QUEQ)")
    print("=" * 60)

    # 1. Scrape
    print("\n[1/4] Scraping SHN 2022-2024...")
    hl_raw = scrape_shn([2022, 2023, 2024])
    print(f"  Total H/L events: {len(hl_raw)}")

    if len(hl_raw) < 100:
        print("ERROR: too few events scraped — check network/SHN availability.")
        return

    # 2. Cosine interpolation to hourly (2022-2024 only, for fitting)
    print("\n[2/4] Cosine-interpolating to hourly (2022-2024)...")
    fit_start = datetime(2022, 1, 1)
    fit_end   = datetime(2024, 12, 31, 23)
    hourly_fit = hl_to_hourly(hl_raw, fit_start, fit_end)
    print(f"  Hourly records: {len(hourly_fit)}")

    # Mean sea level: mean of the interpolated heights (chart datum → MSL offset)
    msl_offset = float(hourly_fit["height_chart"].mean())
    print(f"  MSL offset (chart datum): {msl_offset:.3f} m")

    # 3. Fit constituents
    print("\n[3/4] Fitting harmonic constituents...")
    amp, pha = fit_constituents(hourly_fit)

    # 4. Predict full period — must cover the entire multi-sensor series
    # (2007-2026, including the 1989 L5 test scene). Harmonic constituents
    # are periodic, so extrapolating outside the 2022-2024 fit window is
    # standard tidal-prediction practice (unlike np.interp clamping — see
    # docs/plan_code_review_fixes.md P0-1). Extend if the thesis period changes.
    print("\n[4/4] Generating hourly predictions 2007-2026...")
    full_start = datetime(2007, 1, 1)
    full_end   = datetime(2026, 12, 31, 23)
    df_out = predict_hourly(amp, pha, full_start, full_end, msl_offset)
    print(f"  Records generated: {len(df_out)}")

    # Save
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_csv(OUT_CSV, index=False)
    print(f"\n  Saved → {OUT_CSV}")

    # Quick sanity check: range should be ~0.8-1.0 m
    rng = df_out["height_m"].max() - df_out["height_m"].min()
    print(f"  Tidal range (full): {rng:.2f} m  (expected ~0.8-1.1 m for Quequén)")
    print("\nDone.")


if __name__ == "__main__":
    main()
