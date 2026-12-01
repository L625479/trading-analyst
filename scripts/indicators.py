"""Pure indicator math on a daily OHLCV DataFrame (no network). Unit-tested in tests/."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's RSI (same smoothing as TradingView's ta.rsi)."""
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / down
    out = 100 - 100 / (1 + rs)
    return out.where(down != 0, 100.0)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["Close"].shift()
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def _ret(close: pd.Series, bars: int):
    if len(close) <= bars:
        return None
    return float(close.iloc[-1] / close.iloc[-1 - bars] - 1)


def _num(x, nd=4):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, nd)


def clean_bars(df: pd.DataFrame) -> pd.DataFrame:
    """Drop rows without a positive close; repair bad High/Low/Open (Yahoo sometimes sends 0).

    Example: ^VIX on 2026-11-30 came back with High = Low = 0, which made the 52-week low 0.
    """
    df = df.copy()
    df = df[pd.to_numeric(df["Close"], errors="coerce") > 0]
    c = df["Close"]
    for col in ("Open", "High", "Low"):
        if col in df.columns:
            v = pd.to_numeric(df[col], errors="coerce")
            df[col] = v.where(v > 0, c)
    if {"High", "Low"} <= set(df.columns):
        cols = [x for x in ("Open", "High", "Low", "Close") if x in df.columns]
        df["High"] = df[cols].max(axis=1)
        df["Low"] = df[cols].min(axis=1)
    return df


def _div(a, b):
    return a / b - 1 if b and b > 0 else None


def technicals(df: pd.DataFrame) -> dict:
    """Snapshot of one symbol's technical state from daily bars (oldest first).

    Returns floats rounded for readability; returns are fractions (0.05 = +5%).
    """
    df = clean_bars(df)
    if len(df) < 2:
        return {}
    c = df["Close"]
    last = float(c.iloc[-1])
    out = {
        "close": last,
        "date": str(pd.Timestamp(df.index[-1]).date()),
        "prev_close": float(c.iloc[-2]),
        "bars": len(df),
        "ret_1d": _ret(c, 1),
        "ret_5d": _ret(c, 5),
        "ret_1m": _ret(c, 21),
        "ret_3m": _ret(c, 63),
        "ret_6m": _ret(c, 126),
        "ret_1y": _ret(c, 252),
    }
    idx = pd.DatetimeIndex(pd.to_datetime(df.index))
    this_year = c[idx.year == idx[-1].year]
    prior = c[idx.year < idx[-1].year]
    out["ret_ytd"] = float(last / prior.iloc[-1] - 1) if len(prior) and len(this_year) else None

    for n in (20, 50, 100, 200):
        if len(c) >= n:
            sma = float(c.rolling(n).mean().iloc[-1])
            out[f"sma{n}"] = sma
            out[f"dist_sma{n}"] = _div(last, sma)
    for n in (21, 50):
        if len(c) >= n:
            out[f"ema{n}"] = float(c.ewm(span=n, adjust=False).mean().iloc[-1])
    if len(c) >= 200:
        sma200 = c.rolling(200).mean()
        out["sma200_slope_1m"] = _div(float(sma200.iloc[-1]), float(sma200.iloc[-22])) if len(c) >= 221 else None

    r = rsi(c, 14)
    out["rsi14"] = float(r.iloc[-1]) if not np.isnan(r.iloc[-1]) else None
    if {"High", "Low"} <= set(df.columns):
        a = atr(df, 14)
        if not np.isnan(a.iloc[-1]):
            out["atr14"] = float(a.iloc[-1])
            out["atr14_pct"] = float(a.iloc[-1]) / last
        win = df.iloc[-252:]
        hi, lo = float(win["High"].max()), float(win["Low"].min())
        out["high_52w"], out["low_52w"] = hi, lo
        out["dd_52w"] = _div(last, hi)
        out["from_low_52w"] = _div(last, lo)
        m = df.iloc[-21:]
        out["high_1m"], out["low_1m"] = float(m["High"].max()), float(m["Low"].min())
    if "Volume" in df.columns and df["Volume"].iloc[-21:].sum() > 0:
        v = df["Volume"]
        avg = float(v.iloc[-21:-1].mean())
        out["vol_ratio_20d"] = float(v.iloc[-1]) / avg if avg else None
    if len(c) >= 21:
        out["vol_realized_1m"] = float(np.log(c).diff().iloc[-21:].std() * math.sqrt(252))

    nd = 4 if last < 10 else 2
    rounded = {}
    for k, v in out.items():
        if isinstance(v, str):
            rounded[k] = v
        elif k.startswith(("ret_", "dist_", "dd_", "from_", "atr14_pct", "vol_r", "sma200_slope")):
            rounded[k] = _num(v, 4)
        else:
            rounded[k] = _num(v, nd)
    return rounded


def breadth(closes: pd.DataFrame) -> dict:
    """Market breadth from a wide DataFrame of closes (columns = tickers)."""
    closes = closes.dropna(axis=1, how="all")
    last = closes.ffill().iloc[-1]
    out = {"n": int(last.notna().sum())}
    for n in (50, 200):
        sma = closes.rolling(n, min_periods=n).mean().iloc[-1]
        valid = sma.notna() & last.notna()
        out[f"pct_above_{n}d"] = _num((last[valid] > sma[valid]).mean(), 4) if valid.any() else None
    hi = closes.iloc[-252:].max()
    lo = closes.iloc[-252:].min()
    out["pct_new_52w_high"] = _num((last >= hi * 0.999).mean(), 4)
    out["pct_new_52w_low"] = _num((last <= lo * 1.001).mean(), 4)
    r1 = closes.ffill().pct_change(fill_method=None).iloc[-1]
    out["adv_decl_ratio"] = _num((r1 > 0).sum() / max((r1 < 0).sum(), 1), 3)
    out["median_ret_1d"] = _num(r1.median(), 4)
    return out


def movers(closes: pd.DataFrame, top: int = 10) -> dict:
    r1 = closes.ffill().pct_change(fill_method=None).iloc[-1].dropna().sort_values()
    return {
        "gainers": [{"ticker": t, "ret_1d": _num(v, 4)} for t, v in r1.iloc[::-1].head(top).items()],
        "losers": [{"ticker": t, "ret_1d": _num(v, 4)} for t, v in r1.head(top).items()],
    }
