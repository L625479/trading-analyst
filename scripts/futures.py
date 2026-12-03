"""VIX term structure (always) and index futures (on hold) for the report.

User decision 2026-12-03: add the VIX term structure; put "futures as a leading indicator" on hold.
So by default this writes only `vixterm.*` metrics, a `vix_term` section and `series.vix_term`. The
futures part (`fut.*`, `futures` section) runs only when config/universe.yaml has `futures_lead: true`.

Research: research/futures-lead/REPORT.md. VIX/VIX3M forecasts next-month VOLATILITY, not direction (§7).
The futures findings (§2-§5) are kept for reference while the user's decision on them is pending.

Metrics (fractions unless the name says bp/pts). Always:
  vixterm.ratio (VIX/VIX3M), vixterm.ratio9d (VIX9D/VIX), vixterm.backwardation (0/1),
  vixterm.hist_rv20 / vixterm.hist_p10_20d (research: next-20-day realised vol median and 10th-percentile
  return for today's VIX/VIX3M band).
Only with futures_lead: true:
  fut.<F>.last, fut.<F>.ref_close (futures at the last 16:00 ET cash close), fut.<F>.move (since then),
  fut.<F>.cash_close (ETF close), fut.<F>.implied_open (ETF close x (1 + move)),
  fut.<ETF>.gap (today's realised opening gap, intraday runs only),         <F>/<ETF> = ES/SPY, NQ/QQQ, RTY/IWM
  fut.ES.basis_pts, fut.ES.fair_pts, fut.ES.basis_resid_bp, fut.ES.days_to_expiry, fut.ES.dislocation_bp.

Usage: python scripts/futures.py [--snapshot data/latest.json]
Network: Yahoo only (query1/query2.finance.yahoo.com). Falls back to data/cache/futures/ and flags `stale`.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache" / "futures"
RESULTS = ROOT / "research" / "futures-lead" / "output" / "results.json"
ET = ZoneInfo("America/New_York")

PAIRS = [("ES", "ES=F", "SPY", "^GSPC"), ("NQ", "NQ=F", "QQQ", "^NDX"), ("RTY", "RTY=F", "IWM", "^RUT")]
NAMES = {"ES": "S&P 500 futures", "NQ": "Nasdaq-100 futures", "RTY": "Russell 2000 futures"}
VIX_SYMS = ["^VIX", "^VIX9D", "^VIX3M"]
DAILY = ["ES=F", "^GSPC", "SPY", "QQQ", "IWM", "^VIX", "^VIX9D", "^VIX3M", "^IRX"]
DIV_YIELD_FALLBACK = 0.012
BIG_MOVE = 0.005          # research: report-time move >= 0.5% -> same-sign gap 95.5% of days (n 134)


# ---------------------------------------------------------------- calendar helpers

def third_friday(y: int, m: int) -> date:
    d = date(y, m, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def front_expiry(d: date) -> date:
    """Quarterly equity-index futures expiry (third Friday of Mar/Jun/Sep/Dec) on or after d."""
    for y in (d.year, d.year + 1):
        for m in (3, 6, 9, 12):
            e = third_friday(y, m)
            if e >= d:
                return e
    raise ValueError(d)


def is_roll_or_expiry(prev: date, cur: date) -> bool:
    """Yahoo's continuous contract switches on the first trading day after expiry; that day's return
    mixes two contracts, and the expiry day settles to the opening quotation. Skip both."""
    e = front_expiry(prev)
    return prev < e < cur or cur == e or prev == e


# ---------------------------------------------------------------- pure calculations (unit-tested)

def last_cash_close(etf_dates: list, now_et: datetime) -> date | None:
    """Most recent trading date whose 16:00 ET close is at or before now."""
    for d in sorted({pd.Timestamp(x).date() for x in etf_dates}, reverse=True):
        if datetime(d.year, d.month, d.day, 16, 0, tzinfo=ET) <= now_et:
            return d
    return None


def price_at_close(hourly: pd.DataFrame, d: date) -> float | None:
    """Futures price at the 16:00 ET cash close on d: close of the 15:00-16:00 bar, or (half days) the last
    bar that starts before 16:00 that afternoon."""
    if hourly is None or hourly.empty:
        return None
    idx = hourly.index.tz_convert(ET) if hourly.index.tz is not None else hourly.index.tz_localize(ET)
    h = hourly.set_axis(idx)
    lo = pd.Timestamp(datetime(d.year, d.month, d.day, 12, 0), tz=ET)
    hi = pd.Timestamp(datetime(d.year, d.month, d.day, 16, 0), tz=ET)
    win = h[(h.index >= lo) & (h.index < hi)]
    if win.empty:
        return None
    return float(win["Close"].iloc[-1])


def overnight(hourly: pd.DataFrame, etf: pd.DataFrame, now_et: datetime) -> dict:
    """Futures move since the last cash close and the implied ETF open. In an intraday run (cash open)
    also the realised gap of today's ETF bar."""
    out: dict = {}
    d0 = last_cash_close(list(etf.index), now_et)
    if d0 is None or hourly is None or hourly.empty:
        return out
    ref = price_at_close(hourly, d0)
    if ref is None:
        return out
    idx = hourly.index.tz_convert(ET) if hourly.index.tz is not None else hourly.index.tz_localize(ET)
    h = hourly.set_axis(idx)
    h = h[h.index <= pd.Timestamp(now_et)]
    last_ts = h.index[-1]
    last = float(h["Close"].iloc[-1])
    etf_d = etf.copy()
    etf_d.index = [pd.Timestamp(x).date() for x in etf_d.index]
    close0 = float(etf_d.loc[d0, "Close"])
    move = last / ref - 1
    out.update({"ref_date": str(d0), "ref_close": round(ref, 2), "last": round(last, 2),
                "last_time_et": last_ts.strftime("%Y-%m-%d %H:%M"), "move": round(move, 5),
                "cash_close": round(close0, 2), "implied_open": round(close0 * (1 + move), 2),
                "age_hours": round((pd.Timestamp(now_et) - last_ts).total_seconds() / 3600, 1)})
    later = [x for x in etf_d.index if x > d0]
    today = now_et.date()
    if later and later[-1] == today and not pd.isna(etf_d.loc[today, "Open"]):
        out["cash_open"] = True
        out["gap"] = round(float(etf_d.loc[today, "Open"]) / close0 - 1, 5)
    else:
        out["cash_open"] = False
    return out


def basis(fut: pd.Series, spx: pd.Series, irx: pd.Series, div_yield: float) -> dict:
    """Futures - index at the last common close, the carry ('fair') part and the residual; plus the
    one-day close dislocation (futures return - index return)."""
    d = pd.concat([fut.rename("f"), spx.rename("s"), irx.rename("r")], axis=1, sort=True).ffill().dropna()
    d = d[d.index.isin(fut.dropna().index) & d.index.isin(spx.dropna().index)]
    if len(d) < 2:
        return {}
    t, p = d.index[-1], d.index[-2]
    row = d.iloc[-1]
    days = (front_expiry(pd.Timestamp(t).date()) - pd.Timestamp(t).date()).days
    fair_log = (row.r / 100 - div_yield) * days / 365
    out = {"date": str(pd.Timestamp(t).date()), "basis_pts": round(row.f - row.s, 2),
           "fair_pts": round(row.s * (math.exp(fair_log) - 1), 2),
           "basis_resid_bp": round(1e4 * (math.log(row.f / row.s) - fair_log), 1),
           "days_to_expiry": int(days), "rate_pct": round(float(row.r), 3), "div_yield_pct": round(100 * div_yield, 2)}
    if not is_roll_or_expiry(pd.Timestamp(p).date(), pd.Timestamp(t).date()):
        prev = d.iloc[-2]
        out["dislocation_bp"] = round(1e4 * (math.log(row.f / prev.f) - math.log(row.s / prev.s)), 1)
    return out


def load_research(path: Path = RESULTS) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def vix_band(ratio: float, research: dict) -> dict | None:
    for b in (research.get("T6_vix_term") or {}).get("buckets", []):
        lab = b["bucket"]
        if lab.startswith("<"):
            lo, hi = 0.0, float(lab[1:])
        elif lab.startswith(">="):
            lo, hi = float(lab[2:]), 99.0
        else:
            lo, hi = (float(x) for x in lab.split("-"))
        if lo <= ratio < hi:
            return b
    return None


def vix_state(ratio: float) -> str:
    if ratio >= 1.10:
        return "stress backwardation"
    if ratio >= 1.0:
        return "backwardation"
    if ratio >= 0.95:
        return "flat"
    return "contango"


def vix_term(vix: pd.Series, vix9d: pd.Series, vix3m: pd.Series, research: dict) -> dict:
    d = pd.concat([vix.rename("v"), vix9d.rename("v9"), vix3m.rename("v3")], axis=1, sort=True).dropna(subset=["v", "v3"])
    if d.empty:
        return {}
    row = d.iloc[-1]
    ratio = float(row.v / row.v3)
    out = {"date": str(pd.Timestamp(d.index[-1]).date()), "vix": round(float(row.v), 2), "vix3m": round(float(row.v3), 2),
           "ratio": round(ratio, 3), "state": vix_state(ratio), "backwardation": int(ratio >= 1.0)}
    if not pd.isna(row.v9):
        out["vix9d"] = round(float(row.v9), 2)
        out["ratio9"] = round(float(row.v9 / row.v), 3)
    b = vix_band(ratio, research)
    if b:
        out["band"] = b
    tail = d.iloc[-260:]
    out["series"] = {"d": [str(pd.Timestamp(x).date()) for x in tail.index],
                     "ratio": [round(float(a / b_), 3) for a, b_ in zip(tail.v, tail.v3)]}
    return out


def vix_guide(research: dict) -> list[str]:
    """Reading notes for the VIX term structure, with the research numbers."""
    try:
        t6 = research["T6_vix_term"]
        b = {x["bucket"]: x for x in t6["buckets"]}
        lo, hi = b["<0.85"], b[">=1.10"]
        r20 = t6["ret_h20"]["ratio"]["t"]["ratio"]
        rv = t6["rv20"]
    except (KeyError, TypeError):
        return []
    return [
        f"VIX ÷ VIX3M compares 30-day with 3-month implied volatility. Below 1 (contango) is the normal state "
        f"({100 - t6['pct_days_backwardation']:.0f}% of days since 2007); 1 or above (backwardation) means near-term fear is higher.",
        f"It sorts next-month volatility: median next-20-day realised vol {lo['rv_fwd20_median']:.0f}% below 0.85 "
        f"vs {hi['rv_fwd20_median']:.0f}% at 1.10 or above (all days {t6['base']['rv_fwd20_median']:.0f}%); it adds to VIX "
        f"out of sample (R² {rv['oos_vix_only']['r2_oos']:.2f} → {rv['oos_vix_plus_ratio']['r2_oos']:.2f}).",
        f"It does not forecast direction: next-20-day S&P 500 return t {r20:+.2f}; at 1.10 or above the worst 10% of "
        f"20-day returns were {hi['fwd20_p10_pct']:.0f}% or lower, but the average return across bands has no stable sign.",
    ]


def guide(research: dict) -> list[str]:
    """Plain-English reading notes with the research numbers (shown on the page; the md rule repeats them)."""
    r = research
    try:
        t1 = r["T1_T2_hourly"]["ES"]
        t2 = r["T2_long_proxy"]
        t6 = r["T6_vix_term"]
        t4 = r["T4_basis"]
        big = t1["gap_sign_agree_rep_big"]
        ab = t1["after_open"]
        buckets = {b["bucket"]: b for b in t2["buckets"]}
        fills = [buckets[k]["full_fill_pct"] for k in ("<=-2%", "-2..-1%", "+1..2%", ">=+2%") if k in buckets]
        hi = {b["bucket"]: b for b in t6["buckets"]}.get(">=1.10", {})
    except (KeyError, TypeError):
        return []
    return [
        f"Overnight futures set the open: the futures move from the 16:00 ET close explains "
        f"{t1['gap_on_x_pre']['r2']:.0%} of SPY's opening gap at 09:00 ET and {t1['gap_on_x_rep']['r2']:.0%} "
        f"already at the 18:37 Taipei report time ({t1['from']} to {t1['to']}, {t1['n']} days).",
        f"A move of 0.5% or more at report time gave a same-direction gap on {big['agree']:.1%} of days (n {big['n']}).",
        f"After the open the move says nothing: open to close t {ab['intra']['is']['t']['x_pre']:+.2f}, "
        f"next 5 days t {ab['o_5d']['is']['t']['x_pre']:+.2f}, next 20 days t {ab['o_20d']['is']['t']['x_pre']:+.2f}; "
        f"1993-2026 check with the SPY gap: t {t2['intra']['is']['t']['gap']:+.2f}. Do not extrapolate it.",
        f"Gaps of 1% or more fully filled the same day only {min(fills):.0f}-{max(fills):.0f}% of the time (SPY 1993-2026)."
        if fills else "",
        f"Basis is carry: futures minus fair value has sd {t4['resid_bp_std']:.0f} bp and 90% of days within "
        f"±{t4['resid_bp_abs_p90']:.0f} bp; it does not predict returns. Outside ±30 bp suspect a stale quote.",
        f"VIX/VIX3M forecasts volatility, not direction (return t-stats near 0 at 1-60 days). At 1.10 or above, "
        f"next-20-day realised vol was {hi.get('rv_fwd20_median', float('nan')):.0f}% (median) and the worst 10% of "
        f"20-day returns {hi.get('fwd20_p10_pct', float('nan')):.0f}% or lower ({hi.get('spells', '?')} spells since 2007).",
    ]


def compute(hourly: dict, daily: dict, now_utc: datetime, div_yield: float, research: dict,
            div_stale: bool = False, futures_lead: bool = False) -> tuple[dict, dict, dict | None]:
    """hourly: futures name -> hourly bars; daily: Yahoo symbol -> daily bars (unadjusted).
    Returns (metrics, vix_term section, futures section or None when futures_lead is off)."""
    now_et = now_utc.astimezone(ET)
    metrics: dict = {}
    vsec: dict = {"errors": []}
    try:
        v = vix_term(daily["^VIX"]["Close"], daily.get("^VIX9D", pd.DataFrame({"Close": []}))["Close"],
                     daily["^VIX3M"]["Close"], research)
        if v:
            vsec.update(v)
            metrics["vixterm.ratio"] = v["ratio"]
            metrics["vixterm.backwardation"] = v["backwardation"]
            if "ratio9" in v:
                metrics["vixterm.ratio9d"] = v["ratio9"]
            if v.get("band"):
                metrics["vixterm.hist_rv20"] = v["band"]["rv_fwd20_median"]
                metrics["vixterm.hist_p10_20d"] = round(v["band"]["fwd20_p10_pct"] / 100, 4)
    except Exception as e:  # noqa: BLE001
        vsec["errors"].append(f"VIX term structure: {type(e).__name__}: {e}")
    vsec["guide"] = vix_guide(research)
    vsec["research"] = "research/futures-lead/REPORT.md §7"
    base = (research.get("T6_vix_term") or {}).get("base") or {}
    if base.get("rv_fwd20_median") is not None:
        vsec["vol_base"] = base["rv_fwd20_median"]
    if not futures_lead:
        return metrics, vsec, None

    sec: dict = {"asof_et": now_et.strftime("%Y-%m-%d %H:%M"), "pairs": [], "errors": []}
    for f, fsym, etf, _ in PAIRS:
        try:
            o = overnight(hourly.get(f), daily.get(etf), now_et)
        except Exception as e:  # noqa: BLE001
            sec["errors"].append(f"futures {f}: {type(e).__name__}: {e}")
            continue
        if not o:
            sec["errors"].append(f"futures {f}: no overnight data")
            continue
        o.update({"name": f, "label": NAMES[f], "etf": etf, "stale": o["age_hours"] > 3})
        sec["pairs"].append(o)
        for k in ("last", "ref_close", "move", "cash_close", "implied_open"):
            metrics[f"fut.{f}.{k}"] = o[k]
        if "gap" in o:
            metrics[f"fut.{etf}.gap"] = o["gap"]
    try:
        b = basis(daily["ES=F"]["Close"], daily["^GSPC"]["Close"], daily["^IRX"]["Close"], div_yield)
        if b:
            b["div_yield_stale"] = div_stale
            sec["basis"] = b
            for k in ("basis_pts", "fair_pts", "basis_resid_bp", "days_to_expiry", "dislocation_bp"):
                if k in b:
                    metrics[f"fut.ES.{k}"] = b[k]
    except Exception as e:  # noqa: BLE001
        sec["errors"].append(f"futures basis: {type(e).__name__}: {e}")
    sec["guide"] = [g for g in guide(research) if g]
    sec["research"] = "research/futures-lead/REPORT.md"
    if research.get("T1_T2_hourly", {}).get("ES"):
        sec["gap_known_at_report"] = research["T1_T2_hourly"]["ES"]["gap_on_x_rep"]["r2"]
    return metrics, vsec, sec


def futures_lead_enabled(root: Path = ROOT) -> bool:
    try:
        import yaml
        cfg = yaml.safe_load((root / "config" / "universe.yaml").read_text(encoding="utf-8")) or {}
        return bool(cfg.get("futures_lead", False))
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- network

def _flat(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df


def fetch(errors: list[str], futures_lead: bool = False) -> tuple[dict, dict, float, bool]:
    import yfinance as yf
    CACHE.mkdir(parents=True, exist_ok=True)
    hourly, daily = {}, {}
    if not futures_lead:
        try:
            raw = yf.download(VIX_SYMS, period="2y", interval="1d", auto_adjust=False, group_by="ticker",
                              progress=False, threads=False, timeout=20)
            for s in VIX_SYMS:
                df = raw[s].dropna(how="all") if isinstance(raw.columns, pd.MultiIndex) else raw
                if len(df):
                    df.index = pd.to_datetime(df.index).tz_localize(None)
                    daily[s] = df
        except Exception as e:  # noqa: BLE001
            errors.append(f"VIX term structure: download failed ({type(e).__name__}: {str(e)[:120]})")
        missing = [s for s in VIX_SYMS if s not in daily]
        if missing:
            errors.append(f"VIX term structure: no daily data for {', '.join(missing)}")
        return hourly, daily, DIV_YIELD_FALLBACK, True
    try:
        raw = yf.download([s for _, s, _, _ in PAIRS], period="5d", interval="1h", group_by="ticker",
                          progress=False, threads=False, timeout=20)
        for f, s, _, _ in PAIRS:
            df = raw[s].dropna(how="all") if isinstance(raw.columns, pd.MultiIndex) else raw
            if len(df):
                hourly[f] = df
                df.to_csv(CACHE / f"hourly_{f}.csv")
    except Exception as e:  # noqa: BLE001
        errors.append(f"futures: hourly download failed ({type(e).__name__}: {str(e)[:120]})")
    for f, _, _, _ in PAIRS:
        if f not in hourly and (CACHE / f"hourly_{f}.csv").exists():
            df = pd.read_csv(CACHE / f"hourly_{f}.csv", index_col=0)
            df.index = pd.to_datetime(df.index, utc=True)
            hourly[f] = df
            errors.append(f"futures: {f} hourly from cache (stale)")
    try:
        raw = yf.download(DAILY, period="2y", interval="1d", auto_adjust=False, group_by="ticker",
                          progress=False, threads=False, timeout=20)
        for s in DAILY:
            df = raw[s].dropna(how="all") if isinstance(raw.columns, pd.MultiIndex) else raw
            if len(df):
                df.index = pd.to_datetime(df.index).tz_localize(None)
                daily[s] = df
    except Exception as e:  # noqa: BLE001
        errors.append(f"futures: daily download failed ({type(e).__name__}: {str(e)[:120]})")
    missing = [s for s in DAILY if s not in daily]
    if missing:
        errors.append(f"futures: no daily data for {', '.join(missing)}")
    div_p = CACHE / "spy_div_yield.json"
    div_y, stale = DIV_YIELD_FALLBACK, True
    try:
        divs = yf.Ticker("SPY").dividends
        divs.index = pd.to_datetime(divs.index).tz_localize(None)
        ttm = float(divs[divs.index > divs.index[-1] - pd.Timedelta(days=365)].sum())
        px = float(daily["SPY"]["Close"].iloc[-1])
        div_y, stale = ttm / px, False
        div_p.write_text(json.dumps({"div_yield": div_y, "date": str(date.today())}))
    except Exception as e:  # noqa: BLE001
        if div_p.exists():
            div_y = json.loads(div_p.read_text())["div_yield"]
        errors.append(f"futures: SPY dividends unavailable, using {'cached' if div_p.exists() else 'default'} "
                      f"yield {div_y:.2%} ({type(e).__name__})")
    return hourly, daily, div_y, stale


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "latest.json"))
    a = ap.parse_args()
    on = futures_lead_enabled()
    errors: list[str] = []
    hourly, daily, div_y, stale = fetch(errors, on)
    metrics, vsec, fsec = compute(hourly, daily, datetime.now(timezone.utc), div_y, load_research(), stale, on)
    errors += vsec.pop("errors") + (fsec.pop("errors") if fsec else [])
    vsec["errors"] = [e for e in errors if e.startswith("VIX")]
    series = vsec.pop("series", None)
    p = Path(a.snapshot)
    if p.exists():
        snap = json.loads(p.read_text(encoding="utf-8"))
        m = snap.setdefault("metrics", {})
        for k in [k for k in m if k.startswith(("fut.", "vixterm."))]:
            del m[k]
        m.update(metrics)
        snap["vix_term"] = vsec
        snap.pop("futures", None)
        if fsec is not None:
            fsec["errors"] = [e for e in errors if not e.startswith("VIX")]
            snap["futures"] = fsec
        if series:
            snap.setdefault("series", {})["vix_term"] = series
        snap.setdefault("errors", []).extend(errors)
        p.write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if vsec.get("ratio") is not None:
        print(f"== VIX/VIX3M {vsec['ratio']:.3f} ({vsec['state']}), VIX {vsec['vix']:.2f}, VIX3M {vsec['vix3m']:.2f}")
    if fsec:
        for o in fsec["pairs"]:
            print(f"== {o['name']}: {o['move']:+.2%} since the {o['ref_date']} 16:00 ET close "
                  f"-> {o['etf']} implied open {o['implied_open']:.2f} (close {o['cash_close']:.2f}){' [stale]' if o['stale'] else ''}")
    else:
        print("== index futures lead: on hold (config/universe.yaml futures_lead: false)")
    for e in errors:
        print(f"WARNING: {e}")
    return 0 if vsec.get("ratio") is not None else 1


if __name__ == "__main__":
    sys.exit(main())
