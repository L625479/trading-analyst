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
PRESSURE_ZH = {
    "curve_inv12": "殖利率曲線（10年−3個月）過去 12 個月曾倒掛",
    "fed_hike": "聯邦基金利率 12 個月升 ≥1pp",
    "cpi_accel": "CPI 年增率比一年前加速 ≥1pp",
    "oil_spike": "油價年增 >40%",
    "permits_fall": "建照（3 個月均）年減 >15%",
    "sloos_tight": "銀行放款標準淨緊縮 >20（SLOOS）",
}
MAX_AGE_H = 20  # refresh raw files older than this


def refresh(errors: list[str]):
    import requests

    CACHE.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.headers["User-Agent"] = "trading-analyst research script"
    fred_fail = 0
    for sid in rdata.FRED_SERIES:
        f = CACHE / f"fred_{sid}.csv"
        if f.exists() and time.time() - f.stat().st_mtime < MAX_AGE_H * 3600:
            continue
        if fred_fail >= 2:  # FRED clearly unreachable: don't wait on every series
            errors.append(f"regime: FRED {sid} skipped (FRED unreachable), using older copy")
            continue
        try:
            r = s.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", timeout=20)
            r.raise_for_status()
            if not r.text.startswith("observation_date") and not r.text.startswith("DATE"):
                raise ValueError("unexpected FRED response")
            f.write_text(r.text)
        except Exception as e:  # noqa: BLE001
            fred_fail += 1
            errors.append(f"regime: FRED {sid}: {type(e).__name__}")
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
        spec.loader.exec_module(vm)
        res = vm.compute(vm.base_features(vm.load_panel()), vm.FINAL)
        res = res[["z", "z_earn", "z_buffett"]].dropna(subset=["z"])
        res.index = res.index.astype(str)
        res.index.name = "month"
        res.to_csv(out)
    except Exception as e:  # noqa: BLE001
        errors.append(f"regime: AFV refresh failed ({type(e).__name__}: {e}); using the last saved AFV")


AFV_BAND = [(-1.5, "極貴"), (-0.75, "偏貴"), (0.75, "合理"), (1.5, "偏便宜")]


def afv_band(z: float) -> str:
    for th, name in AFV_BAND:
        if z <= th if th < 0 else z < th:
            return name
    return "便宜"


RISK_ZH = {"極貴": "極高", "偏貴": "偏高", "合理": "中性", "偏便宜": "偏低", "便宜": "低"}


def risk_band(z: float) -> str:
    """Bubble-risk wording for the combined AFV z (same thresholds as the valuation bands)."""
    return RISK_ZH[afv_band(z)]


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
    afv_z_earn = float(macro_row["afv_z_earn"]) if pd.notna(macro_row.get("afv_z_earn")) else None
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
        "regime.afv_z_earn": round(afv_z_earn, 2) if afv_z_earn is not None else None,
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
    why.append(("趨勢完好" if frow["trend_ok"] else "趨勢破壞") + f"：S&P 500 {row['px']:.0f} vs 200 日線 {row['sma10m']:.0f}（{row['px']/row['sma10m']-1:+.2%}）")
    why.append(f"泡沫風險分數（AFV 合併 z，決定減碼深度）= {afv_z:+.2f}（{risk_band(afv_z)}；≤ −{FINAL.val_hi} 偏高、≤ −{FINAL.val_very_hi} 極高）"
               if afv_z is not None else "泡沫風險分數：AFV 無資料")
    why.append((f"估值分數（AFV 盈餘鏡頭，描述貴不貴）= {afv_z_earn:+.2f}（{afv_band(afv_z_earn)}），" if afv_z_earn is not None
                else "估值分數：無盈餘鏡頭資料，") + f"CAPE {macro_row['cape']:.1f} 僅供參考")
    why.append(f"景氣：失業率比 12 個月均值 {macro_row['unrate_vs_12m_ma']:+.2f}pp（>+{FINAL.econ_unrate_th}pp 算轉弱）")
    why.append(f"信用：Baa 利差比 12 個月低點 +{macro_row['baa_spread_off_min12']:.2f}pp（≥{FINAL.baa_widen}pp 算壓力）")
    on = [PRESSURE_ZH[k] for k, v in pressures.items() if v]
    why.append(f"總經壓力 {sum(pressures.values())} 項（≥{FINAL.pressure_k} 且泡沫風險偏高 → 過熱晚期）" + ("：" + "；".join(on) if on else ""))
    section = {
        "as_of_price": str(last.date()),
        "as_of_macro_month": str(macro_row.name.date()),
        "phase": phase,
        "phase_zh": PHASE_ZH[phase],
        "exposure": float(frow["exposure"]),
        "valuation": {"afv_z": afv_z, "bubble_risk": risk_band(afv_z) if afv_z is not None else None,
                      "afv_z_earn": afv_z_earn, "verdict_earn": afv_band(afv_z_earn) if afv_z_earn is not None else None,
                      "afv_month": str(afv_month.date()) if afv_month is not None else None,
                      "source": m.attrs.get("afv_source")},
        "monthly_phase": fm["phase"],
        "monthly_exposure": float(fm["exposure"]),
        "monthly_note": "回測用的月線規則套在最新收盤（月中為暫估，以月底收盤為準）；每日報告以 exposure 為準",
        "why": why,
        "latest_obs": {sid: latest_obs(sid) for sid in ["UNRATE", "CPIAUCSL", "BAA", "WTISPLC", "FEDFUNDS", "TB3MS", "GS10"]},
        "rule": "knowledge/core/exposure.md (core-exposure)",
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
    print(f"== regime: {section['phase']} {section['phase_zh']} -> total exposure {section['exposure']:.0%}"
          f" (monthly rule on latest close, provisional until month-end: {section['monthly_phase']} {section['monthly_exposure']:.0%})")
    for w in section["why"]:
        print("   -", w)
    for e in errors:
        print(f"WARNING: {e}")


if __name__ == "__main__":
    main()
