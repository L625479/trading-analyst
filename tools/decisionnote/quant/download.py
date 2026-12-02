"""Download PIT inputs for every ticker of the quant universe into the local cache (same formats as qmodel.pit / qmodel.factors).
Files that already exist are skipped, unless --refresh is given (monthly update before quant.live build; a failed download keeps the old file).

python3 -m quant.download sec      # XBRL company facts + full filing list + submissions (SEC, ~2 s per ticker)
python3 -m quant.download yahoo    # prices (adjusted + raw), splits, info (Yahoo, ~2 s per ticker)
python3 -m quant.download macro    # extra FRED series and ETFs used by the quant model

Requires SEC_USER_AGENT in the environment (see classifier/data_sec.py).
"""
from __future__ import annotations

import json
import sys
import time

import pandas as pd

from classifier import data_market as M
from classifier import data_sec as S
from qmodel import factors as F
from qmodel import pit
from . import universe as U

FRED_EXTRA = ["DGS2", "DCOILWTICO", "DTWEXBGS", "VIXCLS", "T10Y2Y", "BAMLH0A0HYM2"]
ETFS = ["SPY", "MDY", "IJR", "IWM", "XLE", "XLB", "XLI", "XLK", "XLV", "XLP", "XLU", "XLY", "XLC"]
REFRESH = "--refresh" in sys.argv      # re-download files that already exist (monthly update for quant.live)


def _refetch(path, fetch):
    """Replace a cached file with a fresh download; keep the old file if the download fails."""
    bak = path.with_suffix(path.suffix + ".bak")
    if path.exists():
        path.rename(bak)
    try:
        fetch()
    except Exception:
        if bak.exists() and not path.exists():
            bak.rename(path)
        raise
    if path.exists():
        bak.unlink(missing_ok=True)
    elif bak.exists():
        bak.rename(path)


def sec():
    todo = U.tickers()
    if "rev" in sys.argv:                  # second process working from the end of the list
        todo = todo[::-1]
    for a in sys.argv:                     # off=0.4 -> start 40% into the list (extra parallel processes; SEC allows 10 requests/s)
        if a.startswith("off="):
            k = int(len(todo) * float(a[4:]))
            todo = todo[k:] + todo[:k]
    t0 = time.time()
    for i, t in enumerate(todo):
        try:
            cik = S.ticker_to_cik(t)
            if not cik:
                print("NOCIK", t, flush=True)
                continue
            if REFRESH:
                _refetch(pit.CACHE / f"raw_{cik}.json", lambda: pit.raw_facts(cik))
                _refetch(pit.CACHE / f"subfull_{cik}.json", lambda: F.filings_full(cik))
            if not (pit.CACHE / f"raw_{cik}.json").exists():
                pit.raw_facts(cik)
            if not (pit.CACHE / f"subfull_{cik}.json").exists():
                F.filings_full(cik)
            pit.raw_facts.cache_clear()              # parsed facts are large; do not keep them in memory
            F.filings_full.cache_clear()
            S.submissions(cik)
        except Exception as e:  # noqa: BLE001
            print("ERR", t, str(e)[:100], flush=True)
        if i % 25 == 0:
            print("sec", i, t, round(time.time() - t0), flush=True)
    print("SEC_DONE", round(time.time() - t0), flush=True)


def _yahoo_one(t: str):
    """One history call fills the three caches (adjusted close+volume, raw close, splits)."""
    import yfinance as yf
    p1 = pit.CACHE / f"px_{t}.csv"
    p2 = pit.CACHE / f"pxraw_{t}.csv"
    p3 = pit.CACHE / f"splits_{t}.json"
    if p1.exists() and p2.exists() and p3.exists() and not REFRESH:
        return
    df = None
    for attempt in range(3):
        try:
            df = yf.Ticker(t).history(start="2011-01-01", auto_adjust=False)
            if len(df):
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2 * (attempt + 1))
    if df is None or df.empty:
        print("NOPX", t, flush=True)
        return
    df.index = pd.to_datetime(df.index, utc=True).tz_convert(None).normalize()
    adj = df[["Adj Close", "Volume"]].rename(columns={"Adj Close": "Close"})
    adj.to_csv(p1)
    df[["Close"]].to_csv(p2)
    sp = df["Stock Splits"][df["Stock Splits"] != 0]
    p3.write_text(json.dumps({str(k.date()): float(v) for k, v in sp.items()}))


def yahoo():
    todo = U.tickers() + (ETFS if REFRESH else [])      # a refresh must also bring SPY up to date (beta, residual momentum)
    new = set(U.tickers(("dev_new", "holdout")))
    t0 = time.time()
    for i, t in enumerate(todo):
        try:
            _yahoo_one(t)
            if t in new:                      # info is only needed to classify the new tickers
                M.info(t)
            for fn in (pit.prices, pit.raw_close, F.splits):
                fn.cache_clear()
        except Exception as e:  # noqa: BLE001
            print("ERR", t, str(e)[:100], flush=True)
        if i % 25 == 0:
            print("yahoo", i, t, round(time.time() - t0), flush=True)
    print("YAHOO_DONE", round(time.time() - t0), flush=True)


def macro():
    for s in FRED_EXTRA:
        try:
            print(s, len(pit.fred(s)))
        except Exception as e:  # noqa: BLE001
            print("ERR", s, e)
    for t in ETFS:
        print(t, len(pit.prices(t)))


if __name__ == "__main__":
    {"sec": sec, "yahoo": yahoo, "macro": macro}[sys.argv[1]]()
