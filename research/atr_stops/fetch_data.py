"""Download daily OHLC history for the ATR stop study (free Yahoo data via yfinance).

Saves one parquet-free, dependency-light pickle per symbol group into --out (default: research/atr_stops/data/).
Prices are split- and dividend-adjusted (auto_adjust=True), so returns include dividends.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[2]
ETFS = ["SPY", "QQQ", "IWM", "DIA", "MDY", "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU"]
INDEX = ["^GSPC", "^VIX", "^IRX"]


def _download(symbols, start, chunk=40, pause=3.0):
    out = {}
    for i in range(0, len(symbols), chunk):
        part = symbols[i:i + chunk]
        for attempt in range(4):
            try:
                raw = yf.download(part, start=start, interval="1d", auto_adjust=True, group_by="ticker",
                                  progress=False, threads=True)
                if raw is not None and len(raw):
                    break
            except Exception as e:  # noqa: BLE001
                print("retry", part[0], e)
            time.sleep(10 * (attempt + 1))
        for s in part:
            try:
                df = raw[s] if isinstance(raw.columns, pd.MultiIndex) else raw
                df = df[["Open", "High", "Low", "Close"]].dropna()
                if len(df) > 300:
                    out[s] = df
            except Exception:  # noqa: BLE001
                pass
        print(f"{min(i + chunk, len(symbols))}/{len(symbols)} done, kept {len(out)}", flush=True)
        time.sleep(pause)
    return out


WIKI = "https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies"
CHANGES_REV = 1314254751  # 2025-09-30 revision: still carries the "selected changes" table (removed later)


def fetch_membership(out: Path):
    """Current constituents + historical change table from Wikipedia, saved as CSV."""
    import io

    import requests
    hdr = {"User-Agent": "Mozilla/5.0 research-script"}
    cur = pd.read_html(io.StringIO(requests.get(WIKI, headers=hdr, timeout=60).text))[0]
    cur.to_csv(out / "sp500_current.csv", index=False)
    old = pd.read_html(io.StringIO(requests.get(f"{WIKI}&oldid={CHANGES_REV}", headers=hdr, timeout=60).text))[1]
    old.columns = ["date", "add", "add_name", "rem", "rem_name", "reason"]
    old["date"] = pd.to_datetime(old["date"], errors="coerce")
    old.to_csv(out / "sp500_changes.csv", index=False)
    return cur, old


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="1997-01-01")
    ap.add_argument("--out", default=str(Path(__file__).parent / "data"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    syms = pd.read_csv(ROOT / "config" / "sp500.csv")["symbol"].str.replace(".", "-", regex=False).tolist()
    pd.to_pickle(_download(INDEX, "1960-01-01"), out / "index.pkl")
    pd.to_pickle(_download(ETFS, a.start), out / "etfs.pkl")
    pd.to_pickle(_download(syms, a.start), out / "stocks.pkl")
    # former members removed since 2006 that Yahoo still serves (point-in-time universe, see pit.py)
    cur, ch = fetch_membership(out)
    current = set(cur["Symbol"].str.replace(".", "-", regex=False))
    rem = ch[(ch["date"] >= "2006-01-01") & ch["rem"].notna()]["rem"].str.replace(".", "-", regex=False)
    pd.to_pickle(_download(sorted(set(rem) - current), a.start), out / "removed.pkl")


if __name__ == "__main__":
    main()
