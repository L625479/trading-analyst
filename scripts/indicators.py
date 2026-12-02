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


def technicals(df: pd.DataFrame, partial_last: bool = False, with_volume: bool = True) -> dict:
    """Snapshot of one symbol's technical state from daily bars (oldest first).

    Returns floats rounded for readability; returns are fractions (0.05 = +5%).
    partial_last: the last bar is today's session still in progress. Prices use it (latest
    price), volume statistics skip it (a 10:00 ET volume is not comparable to full days).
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
    if with_volume:
        rounded.update(volume_stats(df, partial_last=partial_last))
    return rounded


# ---------------------------------------------------------------- price-volume
# Definitions follow the user's bottoming study (knowledge/situational/bottoming.md §3):
# "relative volume" = volume / median volume of the prior 252 sessions (one-year median).
def _clean_volume(df: pd.DataFrame, partial_last: bool) -> pd.DataFrame | None:
    """Bars with usable volume, ending at the last *complete* session with real volume.

    Returns None when the symbol has no meaningful volume (^VIX, ^TNX, DX-Y.NYB report 0).
    Zero / missing volumes inside the history become NaN instead of fake "dry-ups".
    """
    if "Volume" not in df.columns or len(df) < 2:
        return None
    d = df.iloc[:-1] if partial_last else df
    v = pd.to_numeric(d["Volume"], errors="coerce")
    v = v.where(v > 0)
    recent = v.iloc[-252:]
    if recent.notna().sum() < 60 or recent.notna().mean() < 0.8:
        return None
    last_ok = v.last_valid_index()
    d = d.loc[:last_ok].copy()        # a latest bar with volume 0 (bad Yahoo data) is skipped
    d["Volume"] = v.loc[:last_ok]
    return d


def volume_stats(df: pd.DataFrame, partial_last: bool = False) -> dict:
    """Price-volume state of one symbol (all values as of the last complete session).

    vol_rel_1y        volume / prior 1-year median           (V1b capitulation: >= 2)
    vol_rel_50d       volume / prior 50-day median           (V1: >= 2)
    vol_ratio_20d     volume / prior 20-day mean
    vol_avg10_rel_1y  10-day mean of vol_rel_1y              (V6 dry-up: <= 0.9)
    vol_avg20_rel_1y  20-day mean of vol_rel_1y              (§3.2: <1 on a -8% month = no capitulation yet)
    vol_max_rel_63d   highest vol_rel_1y in the last 63 sessions
    vol_spike_63d     sessions with vol_rel_1y >= 2 in the last 63
    vol_spike_days_ago  sessions since the latest such spike (only when there is one)
    climax_today / climax_63d   V2b selling climax: day return <= -2% and vol_rel_1y >= 1.8
    low63_days_ago, low63_vol_rel   when the 63-day closing low was set and its relative volume
                                    (compare with today's for the §3.3 retest divergence)
    v6_retest_dryup   1 when close is within 3% of the 63-day low, vol_avg10_rel_1y <= 0.9 and a
                      >= 2x spike happened in the last 63 sessions (V6), else 0
    updown_vol_20d    volume on up days / volume on down days, last 20 sessions (OBV direction)
    obv_net_20d       (up volume - down volume) / total volume, last 20 sessions (-1..1)
    dist_days_25      down >= 0.2% on higher volume than the day before, last 25 sessions
                      (O'Neil distribution days; NOT tested in the user's research)
    amihud_rel_1y     20-day mean |return| / dollar volume, relative to its 1-year median
                      (§3.5 liquidity stress: >= 1.5)
    ret_20d           20-session return, the price half of the §3.2 test
    """
    d = _clean_volume(df, partial_last)
    if d is None or len(d) < 61:
        return {}
    v, c = d["Volume"], d["Close"]
    r = c.pct_change(fill_method=None)
    med1y = v.rolling(252, min_periods=120).median().shift(1)
    med50 = v.rolling(50, min_periods=40).median().shift(1)
    mean20 = v.rolling(20, min_periods=15).mean().shift(1)
    rel = v / med1y
    out: dict = {"vol_asof": str(pd.Timestamp(d.index[-1]).date()), "volume": float(v.iloc[-1])}

    def last(s):
        x = s.iloc[-1]
        return None if pd.isna(x) else float(x)

    out["vol_rel_1y"] = last(rel)
    out["vol_rel_50d"] = last(v / med50)
    out["vol_ratio_20d"] = last(v / mean20)
    out["vol_avg10_rel_1y"] = last(rel.rolling(10, min_periods=8).mean())
    out["vol_avg20_rel_1y"] = last(rel.rolling(20, min_periods=15).mean())
    w = rel.iloc[-63:]
    if w.notna().any():
        out["vol_max_rel_63d"] = float(w.max())
        spikes = w[w >= 2.0]
        out["vol_spike_63d"] = int(len(spikes))
        if len(spikes):
            out["vol_spike_days_ago"] = int(len(w) - 1 - w.index.get_loc(spikes.index[-1]))
        climax = (r.iloc[-63:] <= -0.02) & (w >= 1.8)
        out["climax_63d"] = int(climax.sum())
        out["climax_today"] = int(bool(climax.iloc[-1]))
    cw = c.iloc[-63:]
    low_at = cw.idxmin()
    out["low63_days_ago"] = int(len(cw) - 1 - cw.index.get_loc(low_at))
    out["low63_vol_rel"] = None if pd.isna(rel.loc[low_at]) else float(rel.loc[low_at])
    near_low = float(c.iloc[-1]) <= float(cw.min()) * 1.03
    avg10 = out.get("vol_avg10_rel_1y")
    out["v6_retest_dryup"] = int(bool(near_low and avg10 is not None and avg10 <= 0.9
                                      and out.get("vol_spike_63d", 0) > 0))
    r20, v20 = r.iloc[-20:], v.iloc[-20:]
    up, down = float(v20[r20 > 0].sum()), float(v20[r20 < 0].sum())
    out["updown_vol_20d"] = up / down if down > 0 else None
    out["obv_net_20d"] = (up - down) / (up + down) if up + down > 0 else None
    r25, v25, pv25 = r.iloc[-25:], v.iloc[-25:], v.shift(1).iloc[-25:]
    out["dist_days_25"] = int(((r25 <= -0.002) & (v25 > pv25)).sum())
    illiq = (r.abs() / (c * v)).rolling(20, min_periods=15).mean()
    illiq_med = illiq.rolling(252, min_periods=120).median().shift(1)
    out["amihud_rel_1y"] = last(illiq / illiq_med)
    out["ret_20d"] = _ret(c, 20)

    rounded = {}
    for k, x in out.items():
        if isinstance(x, str) or isinstance(x, int) and not isinstance(x, bool):
            rounded[k] = x
        elif k == "volume":
            rounded[k] = _num(x, 0)
        else:
            rounded[k] = _num(x, 4 if k == "ret_20d" else 3)
    return rounded


def breadth_volume(closes: pd.DataFrame, volumes: pd.DataFrame, partial_last: bool = False) -> dict:
    """Volume breadth of the S&P 500 members (as of the last complete session).

    up_vol_pct_1d    share of member volume traded in advancing stocks (Lowry "90% day" = >= 0.9 / <= 0.1;
                     the user's research found 90% down days carry no edge once already down 15%)
    up_vol_pct_10d   the same over the last 10 sessions
    agg_vol_rel_1y   total member volume / its prior 1-year median (market-wide capitulation check)
    agg_vol_avg20_rel_1y  20-day mean of agg_vol_rel_1y
    median_vol_rel_50d    median across members of volume / own prior 50-day median
    pct_vol_spike    share of members with volume >= 2x their own prior 50-day median
    """
    if closes is None or volumes is None or closes.empty or volumes.empty:
        return {}
    cols = [c for c in closes.columns if c in volumes.columns]
    if not cols:
        return {}
    c = closes[cols].sort_index()
    v = volumes[cols].reindex(c.index).apply(pd.to_numeric, errors="coerce")
    v = v.where(v > 0)
    if partial_last:
        c, v = c.iloc[:-1], v.iloc[:-1]
    # last session where most members reported volume (skips a half-empty latest row)
    ok_rows = v.notna().mean(axis=1) >= 0.8
    if not ok_rows.any():
        return {}
    end = ok_rows[ok_rows].index[-1]
    c, v = c.loc[:end], v.loc[:end]
    r = c.ffill().pct_change(fill_method=None)
    out: dict = {"vol_asof": str(pd.Timestamp(end).date())}

    def up_share(rr, vv):
        up = vv.where(rr > 0).sum().sum()
        down = vv.where(rr < 0).sum().sum()
        return up / (up + down) if up + down > 0 else None

    out["up_vol_pct_1d"] = up_share(r.iloc[[-1]], v.iloc[[-1]])
    out["up_vol_pct_10d"] = up_share(r.iloc[-10:], v.iloc[-10:])
    # aggregate volume over members that have (almost) full history, so joins/missing days don't fake a trend
    full = v.columns[v.iloc[-252:].notna().mean() >= 0.95]
    if len(full) >= 50:
        agg = v[full].sum(axis=1, min_count=int(len(full) * 0.9))
        agg_rel = agg / agg.rolling(252, min_periods=120).median().shift(1)
        x = agg_rel.iloc[-1]
        out["agg_vol_rel_1y"] = None if pd.isna(x) else float(x)
        y = agg_rel.rolling(20, min_periods=15).mean().iloc[-1]
        out["agg_vol_avg20_rel_1y"] = None if pd.isna(y) else float(y)
    rel50 = (v / v.rolling(50, min_periods=40).median().shift(1)).iloc[-1].dropna()
    if len(rel50):
        out["median_vol_rel_50d"] = float(rel50.median())
        out["pct_vol_spike"] = float((rel50 >= 2).mean())
    return {k: (x if isinstance(x, str) else _num(x, 3)) for k, x in out.items()}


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
