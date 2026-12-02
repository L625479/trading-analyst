"""市場資料：yfinance 的基本資訊快照與日線。

注意：yfinance 的 info（持股比例、放空、分析師人數、市值）只有「現在」的快照，
不是時點正確的資料。回測時這些欄位要改用歷史資料源（13F、FINRA、I/B/E/S）。
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import yfinance as yf

CACHE = Path(__file__).resolve().parent / ".cache"
CACHE.mkdir(exist_ok=True)

INFO_KEYS = ["quoteType", "longName", "shortName", "sector", "industry", "marketCap", "beta",
             "heldPercentInstitutions", "heldPercentInsiders", "shortPercentOfFloat", "shortRatio",
             "numberOfAnalystOpinions", "floatShares", "sharesOutstanding", "currentPrice",
             "regularMarketPrice", "exchange", "trailingAnnualDividendYield", "fundFamily", "category"]

MACRO = {"SPY": "SPY", "UST10Y": "^TNX", "DXY": "DX-Y.NYB", "WTI": "CL=F", "SOX": "^SOX", "BTC": "BTC-USD"}


def info(ticker: str, refresh: bool = False) -> dict:
    p = CACHE / f"info_{ticker}_{date.today().isoformat()}.json"
    if p.exists() and not refresh:
        return json.loads(p.read_text())
    try:
        raw = yf.Ticker(ticker).info or {}
    except Exception as e:  # noqa: BLE001
        raw = {"_error": str(e)}
    d = {k: raw.get(k) for k in INFO_KEYS}
    p.write_text(json.dumps(d, ensure_ascii=False))
    return d


def history(ticker: str, period: str = "3y", refresh: bool = False) -> pd.DataFrame:
    p = CACHE / f"px_{ticker.replace('^', '_')}_{date.today().isoformat()}.csv"
    if p.exists() and not refresh:
        df = pd.read_csv(p, index_col=0)
        df.index = pd.to_datetime(df.index, utc=True).tz_convert(None)
        return df
    try:
        df = yf.Ticker(ticker).history(period=period, auto_adjust=True)[["Close", "Volume"]]
        df.index = pd.to_datetime(df.index, utc=True).tz_convert(None)
    except Exception:  # noqa: BLE001
        df = pd.DataFrame(columns=["Close", "Volume"])
    df.to_csv(p)
    return df


def macro_weekly(refresh: bool = False) -> pd.DataFrame:
    cols = {}
    for name, sym in MACRO.items():
        h = history(sym, refresh=refresh)
        if h.empty:
            continue
        cols[name] = h["Close"].resample("W-FRI").last()
    return pd.DataFrame(cols)
