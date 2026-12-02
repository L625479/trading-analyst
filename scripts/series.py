"""Short daily histories for the report page's charts (no network, unit-tested).

These go into data/latest.json under "series". They are for drawing only: the report must
still cite numbers from "metrics", never from here.

Format per name: {"d": ["2026-01-02", ...], "<field>": [values or null, ...]} (oldest first).
"""
from __future__ import annotations

import math

import pandas as pd

from indicators import clean_bars

DAYS_LONG = 260    # about one year of trading days: market charts
DAYS_SHORT = 126   # about six months: watchlist sparklines
LONG = ("SPY", "VIX", "TNX", "DXY", "HYG", "OIL")


def _vals(s: pd.Series, nd: int) -> list:
    out = []
    for x in s.tolist():
        out.append(None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), nd))
    return out


def _dates(idx) -> list[str]:
    return [str(pd.Timestamp(x).date()) for x in idx]


def one(df: pd.DataFrame, days: int, with_ma: bool = False, with_dd: bool = False) -> dict:
    df = clean_bars(df)
    c = df["Close"].astype(float)
    if c.empty:
        return {}
    nd = 4 if c.iloc[-1] < 10 else 2
    out = {"close": c}
    if with_ma:
        out["sma50"] = c.rolling(50, min_periods=50).mean()
        out["sma200"] = c.rolling(200, min_periods=200).mean()
    if with_dd:
        out["dd"] = c / c.rolling(252, min_periods=1).max() - 1
    tail = {k: v.iloc[-days:] for k, v in out.items()}
    res = {"d": _dates(tail["close"].index)}
    for k, v in tail.items():
        res[k] = _vals(v, 4 if k == "dd" else nd)
    return res


def price_series(bars: dict[str, pd.DataFrame], alias: dict[str, str], watchlist: list[str]) -> dict:
    """bars: Yahoo symbol -> daily bars; alias: report name -> Yahoo symbol."""
    out = {}
    for name in LONG:
        sym = alias.get(name)
        if sym in bars:
            out[name] = one(bars[sym], DAYS_LONG, with_ma=name == "SPY", with_dd=name == "SPY")
    for name in watchlist:
        sym = alias.get(name, name)
        if sym in bars:
            out[name] = one(bars[sym], DAYS_SHORT, with_ma=True)
    return {k: v for k, v in out.items() if v}


def breadth_series(closes: pd.DataFrame, days: int = 160) -> dict:
    """Share of members above their 50- and 200-day averages, day by day."""
    closes = closes.dropna(axis=1, how="all").sort_index()
    last = closes.ffill()
    res = {"d": []}
    for n in (50, 200):
        sma = closes.rolling(n, min_periods=n).mean()
        valid = sma.notna() & last.notna()
        share = (last > sma).where(valid).sum(axis=1) / valid.sum(axis=1).replace(0, float("nan"))
        res[f"above{n}"] = share
    frame = pd.DataFrame({k: v for k, v in res.items() if k != "d"}).iloc[-days:]
    frame = frame.dropna(how="all")
    return {"d": _dates(frame.index), "above50": _vals(frame["above50"], 4), "above200": _vals(frame["above200"], 4)}
