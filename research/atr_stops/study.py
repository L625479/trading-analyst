"""Shared data preparation and scoring for the ATR stop study.

Regimes (known at each day's close, from S&P 500 and VIX):
  0 bull_calm  S&P 500 >= 200-day SMA and VIX < 20
  1 bull_vol   S&P 500 >= 200-day SMA and 20 <= VIX < 30
  2 bear       S&P 500 <  200-day SMA and VIX < 30
  3 crisis     VIX >= 30 (either side of the 200-day SMA)
Before 1990 (no VIX) VIX is proxied by 21-day realized volatility x 1.15.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
sys.path.insert(0, str(HERE))
from indicators import atr as wilder_atr  # noqa: E402
from engine import simulate  # noqa: E402

REGIMES = ["bull_calm", "bull_vol", "bear", "crisis"]
REGIME_ZH = {"bull_calm": "多頭平穩", "bull_vol": "多頭震盪", "bear": "空頭", "crisis": "危機"}
ATR_NS = (10, 14, 22, 50)
COST = 0.001  # 10 bps per side


def regimes(index: dict, calendar: pd.DatetimeIndex) -> np.ndarray:
    spx = index["^GSPC"]["Close"]
    sma = spx.rolling(200).mean()
    vix = index["^VIX"]["Close"]
    rv = np.log(spx).diff().rolling(21).std() * np.sqrt(252) * 100 * 1.15
    v = vix.reindex(spx.index).combine_first(rv)
    reg = pd.Series(2, index=spx.index)
    reg[(spx >= sma) & (v < 20)] = 0
    reg[(spx >= sma) & (v >= 20) & (v < 30)] = 1
    reg[v >= 30] = 3
    return reg.reindex(calendar).ffill().fillna(0).astype(np.int64).to_numpy()


def cash_rate(index: dict, calendar: pd.DatetimeIndex) -> np.ndarray:
    irx = index["^IRX"]["Close"].reindex(calendar).ffill().fillna(0)
    return (irx.to_numpy() / 100.0) / 252.0


@dataclass
class Panel:
    calendar: pd.DatetimeIndex
    syms: list
    O: np.ndarray
    H: np.ndarray
    L: np.ndarray
    C: np.ndarray
    atr: dict          # n -> (T, N)
    sma50: np.ndarray
    regime: np.ndarray
    cash: np.ndarray
    member: np.ndarray = None   # (T, N) bool: S&P 500 member that day (point-in-time universe only)
    first_entry: str = "1999-01-01"


def build_panel(bars: dict, index: dict, start="1997-01-01", calendar=None) -> Panel:
    if calendar is None:
        calendar = index["^GSPC"].loc[start:].index
    syms = sorted(bars)
    T, N = len(calendar), len(syms)
    O, Hh, L, C = (np.full((T, N), np.nan) for _ in range(4))
    atrs = {n: np.full((T, N), np.nan) for n in ATR_NS}
    sma50 = np.full((T, N), np.nan)
    for i, s in enumerate(syms):
        df = bars[s].copy()
        df = df[(df["Close"] > 0)]
        for col in ("Open", "High", "Low"):
            df[col] = df[col].where(df[col] > 0, df["Close"])
        df["High"] = df[["Open", "High", "Low", "Close"]].max(axis=1)
        df["Low"] = df[["Open", "High", "Low", "Close"]].min(axis=1)
        first = df.index[0]
        d = df.reindex(calendar)
        live = calendar >= first
        d.loc[live] = d.loc[live].ffill()
        O[:, i], Hh[:, i], L[:, i], C[:, i] = (d[c].to_numpy() for c in ("Open", "High", "Low", "Close"))
        for n in ATR_NS:
            atrs[n][:, i] = wilder_atr(d, n).to_numpy()
        sma50[:, i] = d["Close"].rolling(50).mean().to_numpy()
    return Panel(calendar, syms, O, Hh, L, C, atrs, sma50, regimes(index, calendar), cash_rate(index, calendar))


def entry_grid(p: Panel, first=None, step=21) -> np.ndarray:
    i0 = int(np.searchsorted(p.calendar, pd.Timestamp(first or p.first_entry)))
    return np.arange(i0, len(p.calendar), step, dtype=np.int64)


@dataclass
class Config:
    stype: str = "none"
    k: object = 0.0          # float, or dict regime->k
    n: int = 22
    trigger: str = "close"
    reentry: int = 0          # 0 none, 1 above exit price and SMA50, 2 above SMA50

    def label(self):
        if self.stype == "none":
            return "no_stop"
        k = self.k if not isinstance(self.k, dict) else "/".join(f"{self.k[r]:g}" for r in REGIMES)
        tag = f"{self.stype}|k={k}"
        if "atr" in self.stype or self.stype in ("chandelier", "trail_ratchet"):
            tag += f"|n={self.n}"
        return f"{tag}|{self.trigger}" + {0: "", 1: "|re", 2: "|re50"}[int(self.reentry)]


def k_series(cfg: Config, regime: np.ndarray) -> np.ndarray:
    if isinstance(cfg.k, dict):
        return np.array([cfg.k[r] for r in REGIMES], dtype=float)[regime]
    return np.full(regime.shape[0], float(cfg.k))


def run(p: Panel, cfg: Config, entries: np.ndarray, H=252, keep_paths=False, cols=None):
    from engine import STYPES, TRIGGERS
    kd = k_series(cfg, p.regime)
    cols = range(len(p.syms)) if cols is None else cols
    out = {k: [] for k in ("V", "Vbh", "nst", "fex", "fpx", "endpx", "gap", "din", "mdd")}
    psum = np.zeros((len(entries), H + 1))
    pcnt = np.zeros((len(entries), H + 1))
    for i in cols:
        r = simulate(p.O[:, i], p.H[:, i], p.L[:, i], p.C[:, i], p.atr[cfg.n][:, i], p.sma50[:, i], kd, p.cash,
                     entries, H, STYPES[cfg.stype], TRIGGERS[cfg.trigger], int(cfg.reentry), COST)
        r = list(r)
        if p.member is not None:  # only trades opened while the stock was in the index
            off = ~p.member[entries, i]
            for j in (0, 1, 4, 5, 6, 8, 9):
                r[j] = r[j].astype(float)
                r[j][off] = np.nan
        for key, arr in zip(out, r[:9]):
            out[key].append(arr)
        if keep_paths:
            pth = r[9] / r[9][:, :1]
            ok = ~np.isnan(pth)
            psum += np.where(ok, pth, 0)
            pcnt += ok
    res = {k: np.stack(v, axis=1) for k, v in out.items()}  # (entries, symbols)
    if keep_paths:
        res["path_mean"] = psum / np.maximum(pcnt, 1)
    return res


def bootstrap_portfolios(V: np.ndarray, size=8, draws=200, seed=7, rows=None):
    """Equal-weight random portfolios of `size` names drawn from those alive at each entry date."""
    rng = np.random.default_rng(seed)
    rows = range(V.shape[0]) if rows is None else rows
    outs = []
    for t in rows:
        v = V[t][~np.isnan(V[t])]
        if len(v) < size * 3:
            continue
        idx = rng.integers(0, len(v), size=(draws, size))
        outs.append(v[idx].mean(axis=1))
    return np.concatenate(outs) if outs else np.array([])


def port_stats(Vp: np.ndarray) -> dict:
    if len(Vp) == 0:
        return {}
    srt = np.sort(Vp)
    q = max(1, int(len(srt) * 0.05))
    return {
        "mean_ret": float(Vp.mean() - 1),
        "geo_ret": float(np.exp(np.log(Vp).mean()) - 1),
        "cvar5": float(srt[:q].mean() - 1),
        "p_loss20": float((Vp < 0.8).mean()),
        # certainty-equivalent 1-year return for a CRRA investor with risk aversion gamma (log utility = gamma 1)
        "ce_g2": float(np.mean(Vp ** -1.0) ** -1.0 - 1),
        "ce_g4": float(np.mean(Vp ** -3.0) ** (-1 / 3) - 1),
    }


def staggered_curve(path_mean: np.ndarray, cash: np.ndarray, entries: np.ndarray, H=252, step=21):
    """Daily equity of `H/step` staggered tranches, each re-investing every H days into all names.

    Tranche j buys at entries j, j+12, j+24, ... Portfolio daily return = average tranche daily return.
    """
    per = H // step
    m = path_mean.shape[0]
    T0, T1 = entries[0], entries[-1] + H
    rets = np.full((per, T1 - T0 + 1), np.nan)
    for j in range(per):
        for e_i in range(j, m, per):
            e = entries[e_i]
            seg = path_mean[e_i]
            if np.isnan(seg[-1]) or seg[-1] == 0:
                continue
            r = seg[1:] / seg[:-1] - 1
            rets[j, e - T0 + 1: e - T0 + 1 + H] = r
    daily = np.nanmean(rets, axis=0)
    valid = ~np.isnan(daily)
    return T0, daily, valid


def curve_stats(daily: np.ndarray, cash: np.ndarray) -> dict:
    d = daily[~np.isnan(daily)]
    eq = np.cumprod(1 + d)
    yrs = len(d) / 252
    cagr = eq[-1] ** (1 / yrs) - 1
    vol = d.std() * np.sqrt(252)
    ex = d - np.nanmean(cash)
    sharpe = ex.mean() / d.std() * np.sqrt(252)
    mdd = float((eq / np.maximum.accumulate(eq) - 1).min())
    return {"cagr": float(cagr), "vol": float(vol), "sharpe": float(sharpe), "mdd": mdd,
            "calmar": float(cagr / -mdd) if mdd < 0 else np.nan}


def trade_stats(r: dict) -> dict:
    V, Vbh = r["V"], r["Vbh"]
    ok = ~np.isnan(V)
    v, vb = V[ok], Vbh[ok]
    stopped = r["nst"][ok] > 0
    fpx, endpx = r["fpx"][ok], r["endpx"][ok]
    whip = (endpx[stopped] > fpx[stopped]).mean() if stopped.any() else np.nan
    srt = np.sort(v)
    q = max(1, int(len(srt) * 0.05))
    return {
        "trades": int(ok.sum()),
        "mean": float(v.mean() - 1),
        "median": float(np.median(v) - 1),
        "geo": float(np.exp(np.log(v).mean()) - 1),
        "cvar5": float(srt[:q].mean() - 1),
        "p_loss30": float((v < 0.7).mean()),
        "stopped": float(stopped.mean()),
        "whipsaw": float(whip),
        "in_mkt": float(r["din"][ok].mean()),
        "mdd_med": float(np.median(r["mdd"][ok])),
        "edge_vs_bh": float((v - vb).mean()),
    }
