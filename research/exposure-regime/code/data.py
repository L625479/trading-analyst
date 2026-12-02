"""Build the monthly research panel for the exposure-by-phase study.

Everything here is free data:
  * S&P 500 daily closes (Yahoo ^GSPC, 1927-12 onward)
  * Shiller monthly data (dividends, earnings, CPI, long rate) via github.com/datasets/s-and-p-500
  * FRED series (rates, CPI, labour, housing, credit, NFCI, SLOOS, oil, Z.1 equity, GDP, recessions)

Each feature is stamped at the month-end when it would have been KNOWN (publication lags below),
so a signal at month t only uses information available on the last trading day of month t and is
applied to the return of month t+1 in backtest.py.

Usage:
  python data.py --fetch   # re-download raw files into ../data
  python data.py           # build ../output/panel_monthly.csv from the files already in ../data
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "output"
# Optional directory with fresher copies of the raw files (used by scripts/regime.py in the live report).
OVERRIDE = Path(os.environ["REGIME_CACHE"]) if os.environ.get("REGIME_CACHE") else None


def _path(name: str) -> Path:
    if OVERRIDE is not None and (OVERRIDE / name).exists():
        return OVERRIDE / name
    return DATA / name

FRED_SERIES = [
    "TB3MS", "GS10", "FEDFUNDS", "CPIAUCSL", "UNRATE", "ICSA", "PERMIT", "INDPRO",
    "BAA", "AAA", "NFCI", "DRTSCILM", "USREC", "WTISPLC", "NCBEILQ027S", "GDP",
    "SAHMREALTIME", "T10Y3M", "M1329AUSM193NNBR", "VIXCLS",
]
SHILLER_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500/main/data/data.csv"

# Months between the reference period and the month-end at which the value is known.
LAG = {
    "CPIAUCSL": 1, "UNRATE": 1, "PERMIT": 1, "INDPRO": 1, "ICSA": 0,  # ICSA weekly: month avg known ~1 week later
    "SAHMREALTIME": 1, "WTISPLC": 0, "FEDFUNDS": 0, "TB3MS": 0, "GS10": 0, "BAA": 0, "AAA": 0,
    "M1329AUSM193NNBR": 0,
}


def fetch():
    import requests

    DATA.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    for sid in FRED_SERIES:
        r = s.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", timeout=60)
        r.raise_for_status()
        (DATA / f"fred_{sid}.csv").write_text(r.text)
        time.sleep(0.5)
    r = s.get(SHILLER_URL, timeout=60)
    r.raise_for_status()
    (DATA / "shiller.csv").write_text(r.text)
    import yfinance as yf

    d = yf.download("^GSPC", start="1927-12-01", auto_adjust=False, progress=False)
    d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
    d.to_csv(DATA / "gspc_daily.csv.gz")


def fred(sid: str) -> pd.Series:
    df = pd.read_csv(_path(f"fred_{sid}.csv"))
    df.columns = ["date", sid]
    df["date"] = pd.to_datetime(df["date"])
    s = pd.to_numeric(df[sid], errors="coerce").dropna()
    s.index = df.loc[s.index, "date"]
    return s


def to_month_end(s: pd.Series, how="last") -> pd.Series:
    g = s.resample("ME")
    return (g.last() if how == "last" else g.mean()).dropna()


def lagged(s: pd.Series, months: int) -> pd.Series:
    s = s.copy()
    s.index = s.index + pd.offsets.MonthEnd(months)
    return s


AFV_FILES = [
    # 1) refreshed by scripts/regime.py in the live run, 2) the valuation study (research/valuation, PR #1),
    # 3) snapshot copied from that study on 2026-12-01 (last resort)
    lambda: OVERRIDE / "afv_monthly.csv" if OVERRIDE is not None else None,
    lambda: ROOT.parent / "valuation" / "output" / "afv_monthly.csv",
    lambda: DATA / "afv_monthly.csv",
]


def afv() -> pd.DataFrame:
    """AFV valuation z-score (R2 model; positive = cheap). Picks the source with the latest month."""
    best = None
    for get in AFV_FILES:
        path = get()
        if path is None or not path.exists():
            continue
        a = pd.read_csv(path)
        a.index = pd.to_datetime(a["month"]) + pd.offsets.MonthEnd(0)
        a = a[["z"] + [c for c in ("z_earn", "z_buffett") if c in a]].dropna(subset=["z"])
        if best is None or a.index[-1] > best.index[-1]:
            best = a
            best.attrs["source"] = str(path)
    if best is None:
        raise FileNotFoundError("no afv_monthly.csv found")
    return best


def daily_prices() -> pd.DataFrame:
    p = DATA / "gspc_daily.csv.gz"
    if not p.exists():
        p = DATA / "gspc_daily.csv"
    d = pd.read_csv(p, index_col=0, parse_dates=True)
    d = d[["Close", "High", "Low", "Volume"]].astype(float)
    if OVERRIDE is not None and (OVERRIDE / "gspc_recent.csv").exists():  # fresher tail from the live run
        r = pd.read_csv(OVERRIDE / "gspc_recent.csv", index_col=0, parse_dates=True)[["Close", "High", "Low", "Volume"]].astype(float)
        d = pd.concat([d[d.index < r.index[0]], r])
    return d[d["Close"] > 0]


def build() -> pd.DataFrame:
    d = daily_prices()
    close = d["Close"]

    # ---------------- price & trend (known at month end) ----------------
    m = pd.DataFrame({"px": close.resample("ME").last()})
    m.index.name = "date"
    sma200 = close.rolling(200).mean()
    m["sma200d"] = sma200.resample("ME").last()
    m["dist200d"] = m["px"] / m["sma200d"] - 1
    # share of trading days in the month the index closed below its 200-day average
    below = (close < sma200).astype(float).where(sma200.notna())
    m["frac_below200d"] = below.resample("ME").mean()
    m["sma10m"] = m["px"].rolling(10).mean()
    m["dist10m"] = m["px"] / m["sma10m"] - 1
    m["ret12m_px"] = m["px"].pct_change(12)
    m["ret24m_px"] = m["px"].pct_change(24)
    m["ath"] = m["px"].cummax()
    m["dd_ath"] = m["px"] / m["ath"] - 1
    m["hi12"] = close.rolling(252, min_periods=200).max().resample("ME").last()
    m["dd_52w"] = m["px"] / m["hi12"] - 1
    # realised volatility (annualised) from daily returns
    r = close.pct_change()
    m["vol1m"] = r.resample("ME").std() * np.sqrt(252)
    m["vol12m"] = r.rolling(252).std().resample("ME").last() * np.sqrt(252)

    # ---------------- Shiller: dividends, earnings, CPI, long rate ----------------
    sh = pd.read_csv(_path("shiller.csv"), parse_dates=["Date"]).set_index("Date")
    sh.index = sh.index + pd.offsets.MonthEnd(0)
    # dividends: Shiller's are a 12-month trailing rate, interpolated; treat as known in-month (yield ~ smooth)
    div = sh["Dividend"].ffill()
    m["div_yield_m"] = (div.reindex(m.index).ffill() / 12) / m["px"].shift(1)
    # CAPE built with a 3-month earnings publication lag and Shiller's CPI
    cpi_sh = sh["Consumer Price Index"]
    real_e = sh["Earnings"] / cpi_sh
    e10 = real_e.rolling(120, min_periods=120).mean()
    e10_known = lagged(e10, 3)
    cpi_known = lagged(cpi_sh, 1).reindex(m.index).ffill()
    real_px = m["px"] / cpi_known
    m["cape"] = real_px / e10_known.reindex(m.index).ffill()
    # Shiller long rate fills GS10 before 1953
    long_rate = sh["Long Interest Rate"]

    # ---------------- rates & cash ----------------
    tb3 = fred("TB3MS")
    cp = fred("M1329AUSM193NNBR")  # NBER commercial paper rate 1920-1934 (cash proxy pre-T-bill)
    cash = pd.concat([cp[cp.index < tb3.index[0]], tb3]).pipe(to_month_end)
    m["tbill"] = cash.reindex(m.index).ffill()
    gs10 = fred("GS10").pipe(to_month_end)
    lr = pd.concat([long_rate[long_rate.index < gs10.index[0]], gs10])
    m["gs10"] = lr.reindex(m.index).ffill()
    m["curve"] = m["gs10"] - m["tbill"]
    m["curve_min12"] = m["curve"].rolling(12).min()
    ff = fred("FEDFUNDS").pipe(to_month_end)
    policy = pd.concat([cash[cash.index < ff.index[0]], ff])  # T-bill as policy proxy before 1954
    m["policy"] = policy.reindex(m.index).ffill()
    m["policy_chg12"] = m["policy"] - m["policy"].shift(12)
    m["policy_off_hi12"] = m["policy"] - m["policy"].rolling(12).max()  # <=0, negative = cutting

    # ---------------- inflation ----------------
    cpi = pd.concat([cpi_sh[cpi_sh.index < pd.Timestamp("1947-01-31")], fred("CPIAUCSL").pipe(to_month_end)])
    cpi_k = lagged(cpi, LAG["CPIAUCSL"]).reindex(m.index).ffill()
    m["cpi_yoy"] = cpi_k.pct_change(12)
    m["cpi_accel12"] = m["cpi_yoy"] - m["cpi_yoy"].shift(12)
    # 10y yield minus trailing 10-year average inflation (a slow-moving real-yield proxy)
    m["real_10y"] = m["gs10"] / 100 - ((cpi_k / cpi_k.shift(120)) ** (1 / 10) - 1)

    # ---------------- labour / activity ----------------
    un = lagged(fred("UNRATE").pipe(to_month_end), 1).reindex(m.index).ffill()
    m["unrate"] = un
    m["unrate_vs_12m_ma"] = un - un.rolling(12).mean()
    m["sahm_like"] = un.rolling(3).mean() - un.rolling(3).mean().rolling(12).min()
    sahm_rt = lagged(fred("SAHMREALTIME").pipe(to_month_end), 1)
    m["sahm_rt"] = sahm_rt.reindex(m.index)
    ic = fred("ICSA").pipe(lambda s: to_month_end(s, "mean"))
    ic = lagged(ic, LAG["ICSA"]).reindex(m.index)
    m["icsa_yoy"] = ic.rolling(3).mean() / ic.rolling(3).mean().shift(12) - 1
    permit = lagged(fred("PERMIT").pipe(to_month_end), 1)
    m["permit_yoy"] = (permit.rolling(3).mean() / permit.rolling(3).mean().shift(12) - 1).reindex(m.index).ffill(limit=2)
    ip = lagged(fred("INDPRO").pipe(to_month_end), 1)
    m["indpro_yoy"] = ip.pct_change(12).reindex(m.index).ffill(limit=2)
    oil = fred("WTISPLC").pipe(to_month_end)
    m["oil_yoy"] = oil.pct_change(12).reindex(m.index).ffill(limit=2)  # latest month may be unpublished

    # ---------------- credit & financial conditions ----------------
    baa = fred("BAA").pipe(to_month_end).reindex(m.index).ffill(limit=2)
    m["baa_spread"] = baa - m["gs10"]
    m["baa_spread_chg6"] = m["baa_spread"] - m["baa_spread"].shift(6)
    m["baa_spread_off_min12"] = m["baa_spread"] - m["baa_spread"].rolling(12).min()
    nf = fred("NFCI")
    nf.index = nf.index + pd.Timedelta(days=7)  # weekly, published ~1 week later
    nf = nf.resample("ME").last().reindex(m.index)
    m["nfci"] = nf
    m["nfci_chg3"] = nf - nf.shift(3)
    sloos = fred("DRTSCILM")
    sloos.index = sloos.index + pd.offsets.MonthEnd(0)
    sloos = lagged(sloos, 1)  # survey dated Jan/Apr/Jul/Oct is released early the following month
    m["sloos"] = sloos.reindex(m.index).ffill(limit=3)
    vix = fred("VIXCLS")
    m["vix"] = vix.resample("ME").last().reindex(m.index)
    m["vix_max1m"] = vix.resample("ME").max().reindex(m.index)

    # ---------------- Buffett indicator (Z.1 equity / GDP), price-nowcast between releases ----------------
    eq = fred("NCBEILQ027S")
    gdp = fred("GDP")
    eq.index = eq.index + pd.offsets.QuarterEnd(0)
    gdp.index = gdp.index + pd.offsets.QuarterEnd(0)
    bi = (eq / 1000) / gdp  # equity in $mil -> $bil
    bi_known = lagged(bi, 3)  # Z.1 ~ 10-11 weeks after quarter end
    px_at_q = m["px"].reindex(bi.index, method="ffill")
    adj = pd.Series(px_at_q.values, index=bi_known.index)  # price at the reference quarter end
    base = pd.DataFrame({"bi": bi_known, "px_ref": adj}).reindex(m.index).ffill()
    m["buffett"] = base["bi"] * m["px"] / base["px_ref"]

    # ---------------- valuation percentiles (expanding: no look-ahead) ----------------
    def exp_pct(s: pd.Series, min_n=120) -> pd.Series:
        vals = s.values
        out = np.full(len(vals), np.nan)
        hist = []
        for i, v in enumerate(vals):
            if np.isnan(v):
                continue
            hist.append(v)
            if len(hist) >= min_n:
                out[i] = (np.array(hist) <= v).mean()
        return pd.Series(out, index=s.index)

    # CAPE history before 1928 from Shiller's own PE10 (monthly-average prices), for a longer percentile base
    pe10_hist = sh["PE10"]
    cape_full = pd.concat([pe10_hist[pe10_hist.index < m.index[0]], m["cape"]])
    m["cape_pct"] = exp_pct(cape_full).reindex(m.index)
    m["cape_pct_30y"] = cape_full.rolling(360, min_periods=240).apply(lambda a: (a <= a[-1]).mean(), raw=True).reindex(m.index)
    m["ecy"] = 1 / m["cape"] - m["real_10y"]  # excess CAPE yield (higher = cheaper)
    m["ecy_pct"] = 1 - exp_pct(m["ecy"])  # high = expensive
    m["buffett_pct"] = exp_pct(m["buffett"], min_n=60)
    # AFV (R2 valuation model): z > 0 cheap, < 0 expensive. afv_neg_z is "higher = more expensive".
    try:
        a = afv()
        m["afv_z"] = a["z"].reindex(m.index)
        m["afv_neg_z"] = -m["afv_z"]
        # earnings-lens z: the "is the index expensive" verdict (R2); combined z is the bubble-risk score
        m["afv_z_earn"] = a["z_earn"].reindex(m.index) if "z_earn" in a else np.nan
        m.attrs["afv_source"] = a.attrs.get("source")
    except FileNotFoundError:
        m["afv_z"] = np.nan
        m["afv_neg_z"] = np.nan
        m["afv_z_earn"] = np.nan

    # ---------------- returns ----------------
    m["ret_eq"] = m["px"].pct_change() + m["div_yield_m"].fillna(0)
    m["ret_cash"] = m["tbill"].shift(1) / 1200
    m["usrec"] = fred("USREC").pipe(to_month_end).reindex(m.index)  # labels only, never a signal
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    if a.fetch:
        fetch()
    OUT.mkdir(exist_ok=True, parents=True)
    m = build()
    m.to_csv(OUT / "panel_monthly.csv", float_format="%.6g")
    print(m.tail(3).T.to_string())
    print("rows", len(m), m.index[0].date(), m.index[-1].date(), file=sys.stderr)


if __name__ == "__main__":
    main()
