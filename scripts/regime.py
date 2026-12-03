"""Market phase + recommended total exposure for the twice-daily report (draft rule core-exposure).

Runs the exact model tested in research/exposure-regime/ (code/model.py, daily trend version):
  * trend  = S&P 500 close vs its 200-day average, exit after 3 closes >1% below, re-enter on a close >1% above
  * macro, credit and valuation inputs = last month-end values (same publication lags as the backtest)
  * valuation = AFV z-score from the R2 valuation model (research/valuation); recomputed here when that
    code is in the repo, otherwise read from research/exposure-regime/data/afv_monthly.csv (snapshot)

It refreshes the raw files it can reach (FRED, Shiller CSV on GitHub, Yahoo ^GSPC) into data/cache/regime/
and falls back to the research snapshot when a source is blocked, reporting how stale each input is.
Then it adds `regime.*` metrics and a `regime` section to data/latest.json.

Usage: python scripts/regime.py [--snapshot data/latest.json] [--no-refresh]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache" / "regime"
CODE = ROOT / "research" / "exposure-regime" / "code"
os.environ.setdefault("REGIME_CACHE", str(CACHE))
sys.path.insert(0, str(CODE))

import pandas as pd  # noqa: E402

import data as rdata  # noqa: E402
from bt_daily import classify_daily, daily_panel  # noqa: E402
from model import PHASE_ZH, flags  # noqa: E402
from params import DAILY_BANDS, FINAL  # noqa: E402

VAL_CODE = ROOT / "research" / "valuation" / "code"  # R2 valuation study (AFV), PR #1

PHASE_CODE = {"EXPANSION": 1, "LATE": 2, "CORRECTION": 3, "BEAR": 4, "RECOVERY": 5}
PRESSURE_KEYS = ["curve_inv12", "fed_hike", "cpi_accel", "oil_spike", "permits_fall", "sloos_tight"]
PRESSURE_EN = {
    "curve_inv12": "yield curve (10y - 3m) inverted in the past 12 months",
    "fed_hike": "fed funds rate up >= 1pp in 12 months",
    "cpi_accel": "CPI inflation >= 1pp faster than a year ago",
    "oil_spike": "oil up > 40% year on year",
    "permits_fall": "building permits (3-month avg) down > 15% year on year",
    "sloos_tight": "banks' net tightening of lending standards > 20 (SLOOS)",
}
PHASE_EN = {"EXPANSION": "expansion", "LATE": "late cycle", "CORRECTION": "correction", "BEAR": "bear market",
            "RECOVERY": "recovery"}
MAX_AGE_H = 20  # refresh raw files older than this


def refresh(errors: list[str]):
    import requests

    CACHE.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.headers["User-Agent"] = "trading-analyst research script"
    # FRED through scripts/macro.py: it must use the default python-requests User-Agent (a custom or
    # browser UA gets stalled on the way out of the cloud environment), and it stops after 2 dead series.
    from macro import Fred

    fred_errors: list[str] = []
    fred = Fred("1900-01-01", fred_errors)
    for sid in rdata.FRED_SERIES:
        f = CACHE / f"fred_{sid}.csv"
        if f.exists() and time.time() - f.stat().st_mtime < MAX_AGE_H * 3600:
            continue
        df = fred.get(sid)
        if df is None:
            continue
        df["date"] = df["date"].dt.strftime("%Y-%m-%d")
        df.rename(columns={"date": "observation_date", "value": sid}).to_csv(f, index=False)
    errors.extend(f"regime: {e}, using older copy" for e in fred_errors)
    f = CACHE / "shiller.csv"
    if not f.exists() or time.time() - f.stat().st_mtime > MAX_AGE_H * 3600:
        try:
            r = s.get(rdata.SHILLER_URL, timeout=30)
            r.raise_for_status()
            f.write_text(r.text)
        except Exception as e:  # noqa: BLE001
            errors.append(f"regime: Shiller CSV (raw.githubusercontent.com): {type(e).__name__}")
    try:
        import yfinance as yf

        d = yf.download("^GSPC", period="2y", auto_adjust=False, progress=False)
        if d is None or d.empty:
            raise ValueError("empty")
        d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
        d[["Close", "High", "Low", "Volume"]].to_csv(CACHE / "gspc_recent.csv")
    except Exception as e:  # noqa: BLE001
        errors.append(f"regime: Yahoo ^GSPC: {type(e).__name__}: {e}")


def refresh_afv(errors: list[str]):
    """Recompute the AFV z-score with the valuation study's own code, when it is in the repo."""
    import importlib.util
    import subprocess

    if not (VAL_CODE / "model.py").exists():
        return  # PR #1 not merged yet: data.afv() falls back to the committed snapshot
    out = CACHE / "afv_monthly.csv"
    if out.exists() and time.time() - out.stat().st_mtime < MAX_AGE_H * 3600:
        return
    raw = CACHE / "valuation_raw"
    raw.mkdir(parents=True, exist_ok=True)
    for f in raw.iterdir():  # build_data.py caches downloads forever; expire them daily
        if time.time() - f.stat().st_mtime > MAX_AGE_H * 3600:
            f.unlink()
    try:
        r = subprocess.run([sys.executable, str(VAL_CODE / "build_data.py"), "--raw", str(raw)],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else f"exit {r.returncode}")
        spec = importlib.util.spec_from_file_location("afv_model", VAL_CODE / "model.py")
        vm = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = vm  # dataclasses look their module up in sys.modules while executing it
        spec.loader.exec_module(vm)
        res = vm.compute(vm.base_features(vm.load_panel()), vm.FINAL)
        res = res[["z", "z_earn", "z_buffett"]].dropna(subset=["z"])
        res.index = res.index.astype(str)
        res.index.name = "month"
        res.to_csv(out)
    except Exception as e:  # noqa: BLE001
        errors.append(f"regime: AFV refresh failed ({type(e).__name__}: {e}); using the last saved AFV")


AFV_BAND = [(-1.5, "very expensive"), (-0.75, "expensive"), (0.75, "fair"), (1.5, "cheap")]


def afv_band(z: float) -> str:
    for th, name in AFV_BAND:
        if z <= th if th < 0 else z < th:
            return name
    return "very cheap"


def latest_obs(sid: str) -> str | None:
    try:
        s = rdata.fred(sid)
        return str(s.index[-1].date())
    except Exception:  # noqa: BLE001
        return None


def compute(errors: list[str]) -> tuple[dict, dict]:
    m = rdata.build()
    d = rdata.daily_prices()
    dp = daily_panel(m=m, d=d, **DAILY_BANDS)
    f = classify_daily(dp, FINAL)
    fl = flags(dp, FINAL)
    last = dp.index[-1]
    row, frow = dp.iloc[-1], f.iloc[-1]
    phase = frow["phase"]
    # the month-end panel row the macro inputs came from
    macro_row = m[m.index < last.normalize()].iloc[-1] if (m.index < last.normalize()).any() else m.iloc[-1]
    age_days = (datetime.now(timezone.utc).date() - last.date()).days
    pressures = {k: bool(fl[k].iloc[-1]) for k in PRESSURE_KEYS}
    val = float(frow["val"]) if pd.notna(frow["val"]) else None
    afv_z = float(macro_row["afv_z"]) if pd.notna(macro_row.get("afv_z")) else None
    afv_month = m["afv_z"].dropna().index[-1] if m["afv_z"].notna().any() else None
    # monthly reading (the backtested month-end version) for reference
    from model import classify as classify_m

    fm = classify_m(m, FINAL).iloc[-1]
    metrics = {
        "regime.exposure": round(float(frow["exposure"]), 2),
        "regime.phase_code": PHASE_CODE[phase],
        "regime.trend_ok": int(bool(frow["trend_ok"])),
        "regime.econ_bad": int(bool(frow["econ_bad"])),
        "regime.stress": int(bool(frow["stress"])),
        "regime.pressure": int(frow["pressure"]),
        "regime.afv_z": round(afv_z, 2) if afv_z is not None else None,
        "regime.val_hi": int(bool(frow["val_hi"])),
        "regime.val_very_hi": int(val is not None and val >= FINAL.val_very_hi),
        "regime.cape": round(float(macro_row["cape"]), 2),
        "regime.gspc_close": round(float(row["px"]), 2),
        "regime.gspc_sma200": round(float(row["sma10m"]), 2),
        "regime.gspc_vs_sma200": round(float(row["px"] / row["sma10m"] - 1), 4),
        "regime.gspc_dd_52w": round(float(row["dd_52w"]), 4),
        "regime.unrate_vs_12m_ma": round(float(macro_row["unrate_vs_12m_ma"]), 2),
        "regime.baa_off_min12": round(float(macro_row["baa_spread_off_min12"]), 2) if pd.notna(macro_row["baa_spread_off_min12"]) else None,
        "regime.cpi_accel12": round(float(macro_row["cpi_accel12"]), 4),
        "regime.oil_yoy": round(float(macro_row["oil_yoy"]), 3) if pd.notna(macro_row["oil_yoy"]) else None,
        "regime.curve_min12": round(float(macro_row["curve_min12"]), 2),
        "regime.policy_chg12": round(float(macro_row["policy_chg12"]), 2),
        "regime.monthly_exposure": round(float(fm["exposure"]), 2),
        "regime.price_age_days": age_days,
    }
    for k, v in pressures.items():
        metrics[f"regime.p_{k}"] = int(v)
    metrics = {k: v for k, v in metrics.items() if v is not None}
    why = []
    why.append(("Trend intact" if frow["trend_ok"] else "Trend broken")
               + f": S&P 500 {row['px']:.0f} vs 200-day {row['sma10m']:.0f} ({row['px']/row['sma10m']-1:+.2%};"
               f" breaks after 3 closes more than 1% below, restored on a close more than 1% above)")
    why.append(f"Valuation: AFV z = {afv_z:+.2f} ({afv_band(afv_z)}; expensive at <= -{FINAL.val_hi}, very expensive at"
               f" <= -{FINAL.val_very_hi}); CAPE {macro_row['cape']:.1f} for reference only"
               if afv_z is not None else "Valuation: no AFV data")
    why.append(f"Economy: unemployment {macro_row['unrate_vs_12m_ma']:+.2f}pp vs its 12-month average"
               f" (weak above +{FINAL.econ_unrate_th}pp)")
    why.append(f"Credit: Baa spread +{macro_row['baa_spread_off_min12']:.2f}pp above its 12-month low"
               f" (stress at >= {FINAL.baa_widen}pp)")
    on = [PRESSURE_EN[k] for k, v in pressures.items() if v]
    why.append(f"Macro pressure: {sum(pressures.values())} signals (>= {FINAL.pressure_k} with high valuation = late cycle)"
               + (": " + "; ".join(on) if on else ""))
    section = {
        "as_of_price": str(last.date()),
        "as_of_macro_month": str(macro_row.name.date()),
        "phase": phase,
        "phase_en": PHASE_EN[phase],
        "phase_zh": PHASE_ZH[phase],
        "exposure": float(frow["exposure"]),
        "valuation": {"afv_z": afv_z, "band": afv_band(afv_z) if afv_z is not None else None,
                      "afv_month": str(afv_month.date()) if afv_month is not None else None,
                      "source": m.attrs.get("afv_source")},
        "monthly_phase": fm["phase"],
        "monthly_exposure": float(fm["exposure"]),
        "monthly_note": ("the backtested month-end rule applied to the latest close (provisional until month-end);"
                         " the daily report uses exposure"),
        "why": why,
        "latest_obs": {sid: latest_obs(sid) for sid in ["UNRATE", "CPIAUCSL", "BAA", "WTISPLC", "FEDFUNDS", "TB3MS", "GS10"]},
        "rule": "knowledge/rules/exposure.md (core-exposure)",
    }
    if age_days > 5:
        errors.append(f"regime: latest S&P 500 close is {age_days} days old (Yahoo refresh failed?)")
    if afv_month is None or (last - afv_month).days > 75:
        errors.append(f"regime: AFV valuation is older than ~2 months (latest {afv_month.date() if afv_month is not None else 'none'})")
    stale = [sid for sid, dt in section["latest_obs"].items() if dt and (last - pd.Timestamp(dt)).days > 75]
    if stale:
        errors.append(f"regime: macro inputs older than ~2 months: {', '.join(stale)}")
    return metrics, section


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "latest.json"))
    ap.add_argument("--no-refresh", action="store_true")
    a = ap.parse_args()
    errors: list[str] = []
    if not a.no_refresh:
        refresh(errors)
        refresh_afv(errors)
    metrics, section = compute(errors)
    section["errors"] = errors
    snap_p = Path(a.snapshot)
    if snap_p.exists():
        snap = json.loads(snap_p.read_text(encoding="utf-8"))
        snap.setdefault("metrics", {}).update(metrics)
        snap["regime"] = section
        snap.setdefault("errors", []).extend(errors)
        snap_p.write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"== regime: {section['phase']} ({section['phase_en']}) -> total exposure {section['exposure']:.0%}"
          f" (monthly rule on latest close, provisional until month-end: {section['monthly_phase']} {section['monthly_exposure']:.0%})")
    for w in section["why"]:
        print("   -", w)
    for e in errors:
        print(f"WARNING: {e}")


if __name__ == "__main__":
    main()
