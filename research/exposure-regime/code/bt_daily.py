"""Daily implementation check: same phase model, but the trend test runs on every close
(S&P 500 vs its 200-day average, with hysteresis), as the twice-daily report would see it.
Macro / valuation / credit inputs are the month-end values, applied from the next trading day.

Exposure decided at close of day t is held from day t+1 (no same-day trading).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from bt import ROOT, load_panel
from data import daily_prices
from model import Params, classify

COST = 0.001


def daily_panel(exit_band=0.0, entry_band=0.0, confirm_days=1, m: pd.DataFrame | None = None,
                d: pd.DataFrame | None = None) -> pd.DataFrame:
    m = load_panel() if m is None else m
    d = daily_prices() if d is None else d
    c = d["Close"]
    sma = c.rolling(200).mean()
    below = c < sma * (1 - exit_band)
    above = c > sma * (1 + entry_band)
    below_n = below.rolling(confirm_days).sum() >= confirm_days
    state = np.ones(len(c), dtype=bool)
    cur = True
    for i, (b, a) in enumerate(zip(below_n.values, above.values)):
        if cur and b:
            cur = False
        elif (not cur) and a:
            cur = True
        state[i] = cur
    out = pd.DataFrame(index=c.index)
    out["px"] = c
    out["sma10m"] = sma
    out["trend_ok"] = pd.Series(state, index=c.index).where(sma.notna(), True)
    hi = c.rolling(252, min_periods=200).max()
    out["dd_52w"] = c / hi - 1
    out["dd_ath"] = c / c.cummax() - 1
    # month-end info applies from the next month's first trading day
    mm = m.drop(columns=["px", "sma10m", "dd_52w", "dd_ath"]).copy()
    mm.index = mm.index + pd.Timedelta(days=1)
    mm = mm.reindex(out.index.union(mm.index)).ffill().reindex(out.index)
    out = out.join(mm)
    # daily returns
    div_d = (m["div_yield_m"].reindex(out.index, method="ffill") / 21).fillna(0)
    out["ret_eq"] = c.pct_change() + div_d
    out["ret_cash"] = (out["tbill"].shift(1) / 100 / 252).fillna(0)
    return out


def classify_daily(dp: pd.DataFrame, prm: Params, recovery_days=252) -> pd.DataFrame:
    # recovery window is counted in trading days on the daily panel
    return classify(dp, Params(**{**prm.as_dict(), "recovery_months": recovery_days}))


def run_daily(dp: pd.DataFrame, prm: Params, recovery_days=252) -> pd.DataFrame:
    f = classify_daily(dp, prm, recovery_days)
    w = f["exposure"]
    held = w.shift(1)
    trade = (w - w.shift(1)).abs().shift(1).fillna(0)
    r = held * dp["ret_eq"] + (1 - held) * dp["ret_cash"] - COST * trade
    return pd.DataFrame({"w": held, "r": r, "r_bh": dp["ret_eq"], "r_cash": dp["ret_cash"], "trade": trade, "phase": f["phase"]}).dropna(subset=["w", "r"])


def metrics_d(bt, a=None, b=None, col="r"):
    x = bt.loc[a:b]
    r = x[col]
    yrs = len(r) / 252
    eq = (1 + r).cumprod()
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    ex = r - x["r_cash"]
    return {
        "CAGR": cagr,
        "Sharpe": ex.mean() / ex.std() * np.sqrt(252),
        "MaxDD": (eq / eq.cummax() - 1).min(),
        "AvgExp": x["w"].mean() if col == "r" else 1,
        "Turnover/yr": x["trade"].sum() / yrs if col == "r" else 0,
        "Switches/yr": (x["trade"] > 0).sum() / yrs if col == "r" else 0,
    }
