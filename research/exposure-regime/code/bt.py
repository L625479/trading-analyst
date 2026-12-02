"""Monthly backtest engine and performance metrics.

Exposure decided with information at the close of month t earns month t+1's return:
    r_{t+1} = w_t * equity_tr_{t+1} + (1 - w_t) * tbill_{t+1} - cost * |w_t - w_{t-1}|
equity_tr = S&P 500 price change + Shiller dividends; cash = 3-month T-bill (commercial paper pre-1934).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
COST = 0.001  # 10 bp per 100% of portfolio traded (ETF spread + slippage)


def load_panel() -> pd.DataFrame:
    return pd.read_csv(ROOT / "output" / "panel_monthly.csv", index_col=0, parse_dates=True)


def run(p: pd.DataFrame, w: pd.Series, cost: float = COST) -> pd.DataFrame:
    w = w.reindex(p.index).astype(float)
    w_prev = w.shift(1)
    held = w_prev  # exposure held during month t was decided at end of t-1
    trade = (w - w_prev).abs().fillna(0)
    r = held * p["ret_eq"] + (1 - held) * p["ret_cash"] - cost * trade.shift(1).fillna(0)
    out = pd.DataFrame({"w": held, "r": r, "r_bh": p["ret_eq"], "r_cash": p["ret_cash"], "trade": trade.shift(1)})
    return out.dropna(subset=["w", "r", "r_bh"])


def _mdd(r: pd.Series) -> float:
    eq = (1 + r).cumprod()
    return float((eq / eq.cummax() - 1).min())


def metrics(bt: pd.DataFrame, start=None, end=None, col="r") -> dict:
    b = bt.loc[start:end]
    r = b[col]
    n = len(r)
    if n < 12:
        return {}
    yrs = n / 12
    cagr = (1 + r).prod() ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(12)
    ex = r - b["r_cash"]
    sharpe = ex.mean() / ex.std() * np.sqrt(12) if ex.std() > 0 else np.nan
    mdd = _mdd(r)
    up = b["r_bh"] > 0
    out = {
        "CAGR": cagr,
        "Vol": vol,
        "Sharpe": sharpe,
        "MaxDD": mdd,
        "Calmar": cagr / abs(mdd) if mdd < 0 else np.nan,
        "AvgExp": b["w"].mean() if col == "r" else 1.0,
        "Turnover/yr": b["trade"].sum() / yrs if col == "r" else 0.0,
        "UpCapture": r[up].mean() / b.loc[up, "r_bh"].mean(),
        "DownCapture": r[~up].mean() / b.loc[~up, "r_bh"].mean(),
        "Worst12m": float(((1 + r).rolling(12).apply(np.prod, raw=True) - 1).min()),
    }
    return out


def table(rows: dict[str, dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows).T
    fmt_pct = ["CAGR", "Vol", "MaxDD", "AvgExp", "Turnover/yr", "Worst12m"]
    for c in fmt_pct:
        if c in df:
            df[c] = (df[c].astype(float) * 100).round(1)
    for c in ["Sharpe", "Calmar", "UpCapture", "DownCapture"]:
        if c in df:
            df[c] = df[c].astype(float).round(2)
    return df


def bear_markets(px: pd.Series, thresh=0.20) -> list[tuple]:
    """Peak-to-trough declines >= thresh on month-end closes (peak = prior all-time high)."""
    out = []
    peak_i, peak = px.index[0], px.iloc[0]
    trough_i, trough = peak_i, peak
    in_bear = False
    for t, v in px.items():
        if v > peak:
            if in_bear:
                out.append((peak_i, trough_i, trough / peak - 1, t))
                in_bear = False
            peak_i, peak = t, v
            trough_i, trough = t, v
        elif v < trough:
            trough_i, trough = t, v
            if trough / peak - 1 <= -thresh:
                in_bear = True
    if in_bear:
        out.append((peak_i, trough_i, trough / peak - 1, None))
    return out
