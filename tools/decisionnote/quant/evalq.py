"""Evaluation: within-type rank IC, Newey-West t, tranche long-short portfolios with costs, regimes, BH, deflated Sharpe."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from qmodel import pit
from . import lab as L
from . import universe as U

NW_LAG = {"1m": 1, "3m": 3, "6m": 6, "12m": 12}
COST = L.SPEC["verdict"]["costs_one_way_bps"]


# ---------------------------------------------------------------- statistics
def nw(x, lag=3):
    """mean, Newey-West t, n"""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 8:
        return (np.nan if n == 0 else x.mean()), np.nan, n
    e = x - x.mean()
    s = (e @ e) / n
    for l in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - l / (lag + 1)) * (e[l:] @ e[:-l]) / n
    return x.mean(), (x.mean() / math.sqrt(s / n) if s > 0 else np.nan), n


def p_one_sided(t, n):
    """one-sided p for mean > 0 (normal approximation; n is large enough here)"""
    if t is None or np.isnan(t):
        return np.nan
    return 0.5 * math.erfc(t / math.sqrt(2))


def bh(pvals: dict, q=0.10) -> dict:
    """Benjamini-Hochberg: returns {key: passes}"""
    items = sorted([(k, p) for k, p in pvals.items() if p is not None and not np.isnan(p)], key=lambda x: x[1])
    m = len(items)
    kmax = 0
    for i, (_, p) in enumerate(items, 1):
        if p <= q * i / m:
            kmax = i
    ok = {k: False for k in pvals}
    for i, (k, _) in enumerate(items, 1):
        ok[k] = i <= kmax
    return ok


def _spearman(a, b):
    a, b = pd.Series(a).rank().values, pd.Series(b).rank().values
    a, b = a - a.mean(), b - b.mean()
    den = math.sqrt((a @ a) * (b @ b))
    return (a @ b) / den if den > 0 else np.nan


# ---------------------------------------------------------------- IC
def ic_table(d: pd.DataFrame, col: str, h="3m", min_n=8) -> pd.DataFrame:
    """One row per (month, type): within-type Spearman IC of score vs forward return."""
    rows = []
    sub = d[[col, f"ret_{h}", "as_of", "arch"]].dropna()
    for (m, a), g in sub.groupby(["as_of", "arch"]):
        if len(g) >= min_n:
            rows.append((m, a, _spearman(g[col].values, g[f"ret_{h}"].values), len(g)))
    return pd.DataFrame(rows, columns=["as_of", "arch", "ic", "n"])


def overall_series(ict: pd.DataFrame) -> pd.Series:
    """Stock-count-weighted average of the type ICs each month."""
    if ict.empty:
        return pd.Series(dtype=float)
    return ict.groupby("as_of").apply(lambda g: np.average(g["ic"], weights=g["n"]))


def ic_summary(ict: pd.DataFrame, h="3m") -> pd.DataFrame:
    rows = []
    for a, g in list(ict.groupby("arch")) + [("ALL", None)]:
        s = overall_series(ict) if g is None else g.set_index("as_of")["ic"]
        mu, t, n = nw(s.values, NW_LAG[h])
        yrs = s.groupby(s.index.str[:4]).mean()
        rows.append({"arch": a, "IC": mu, "t": t, "months": n, "pos_m": (s > 0).mean(), "pos_y": int((yrs > 0).sum()),
                     "years": len(yrs), "n_med": (ict["n"].groupby(ict["as_of"]).sum().median() if g is None else g["n"].median())})
    return pd.DataFrame(rows).set_index("arch")


# ---------------------------------------------------------------- regimes (known at formation date)
def regimes(months) -> pd.DataFrame:
    out = {}
    y10, vix = pit.fred("DGS10"), pit.fred("VIXCLS")
    for m in months:
        t = pd.Timestamp(m)
        a, b = y10[y10.index <= t], y10[y10.index <= t - pd.Timedelta(days=182)]
        v = vix[vix.index <= t]
        out[m] = {"rate_up": bool(a.iloc[-1] > b.iloc[-1]), "vix": float(v.iloc[-21:].mean())}
    r = pd.DataFrame(out).T
    r["high_vix"] = r["vix"].astype(float) > r["vix"].astype(float).median()
    return r


# ---------------------------------------------------------------- portfolios
def tranche_ls(d: pd.DataFrame, col: str, K=3, min_n=15, long_only=False):
    """Within each type: long top third, short bottom third (equal weight), held K months in overlapping tranches.
    Returns (returns DataFrame month x type with gross and net columns, turnover DataFrame)."""
    R = d.pivot(index="as_of", columns="ticker", values="ret_1m")
    S = d.pivot(index="as_of", columns="ticker", values=col).reindex_like(R)
    A = d.pivot(index="as_of", columns="ticker", values="arch").reindex_like(R)
    tab = U.table().set_index("ticker")["index"]
    cost = np.array([COST.get(tab.get(t, "sp600"), 30) / 1e4 for t in R.columns])
    Rv, Sv, Av = R.values, S.values, A.values
    M, N = Rv.shape
    gross, net, turn, nstk = {}, {}, {}, {}
    for k in L.TYPES:
        Wl, Ws, Wb = np.zeros((M, N)), np.zeros((M, N)), np.zeros((M, N))
        have = np.zeros(M, bool)
        nk = np.zeros(M)
        for m in range(M):
            idx = np.where((Av[m] == k) & ~np.isnan(Sv[m]) & ~np.isnan(Rv[m]))[0]
            nk[m] = len(idx)
            if len(idx) < min_n:
                continue
            o = idx[np.argsort(Sv[m, idx])]
            n3 = len(o) // 3
            Ws[m, o[:n3]] = 1 / n3
            Wl[m, o[-n3:]] = 1 / n3
            Wb[m, idx] = 1 / len(idx)
            have[m] = True
        g, nt, tv = np.full(M, np.nan), np.full(M, np.nan), np.full(M, np.nan)
        prev_l = prev_s = None
        R0 = np.nan_to_num(Rv)
        for m in range(M):
            tr = [s for s in range(max(0, m - K + 1), m + 1) if have[s]]
            if not tr or not have[m]:
                prev_l = prev_s = None
                continue
            wl, ws = Wl[tr].mean(axis=0), Ws[tr].mean(axis=0)
            other = Wb[m] if long_only else ws
            g[m] = wl @ R0[m] - other @ R0[m]
            if prev_l is None:
                dl, ds = wl, ws
            else:
                dl, ds = np.abs(wl - prev_l), np.abs(ws - prev_s)
            c = dl @ cost + (0 if long_only else ds @ cost)
            tv[m] = dl.sum() / 2 if prev_l is not None else np.nan
            nt[m] = g[m] - c
            prev_l, prev_s = wl, ws
        gross[k], net[k], turn[k], nstk[k] = g, nt, tv, nk
    G, Nt = pd.DataFrame(gross, index=R.index), pd.DataFrame(net, index=R.index)
    W = pd.DataFrame(nstk, index=R.index).where(G.notna())
    G["ALL"] = (G[L.TYPES] * W).sum(axis=1) / W.sum(axis=1)
    Nt["ALL"] = (Nt[L.TYPES] * W).sum(axis=1) / W.sum(axis=1)
    return G, Nt, pd.DataFrame(turn, index=R.index)


def perf(r: pd.Series) -> dict:
    r = r.dropna()
    if len(r) < 12:
        return {"ann": np.nan, "sharpe": np.nan, "t": np.nan, "months": len(r)}
    mu, t, n = nw(r.values, 1)
    return {"ann": mu * 12, "sharpe": mu / r.std() * math.sqrt(12) if r.std() > 0 else np.nan, "t": t, "months": n,
            "maxdd": float(((1 + r).cumprod() / (1 + r).cumprod().cummax() - 1).min()), "pos_m": float((r > 0).mean())}


def deflated_sharpe(r: pd.Series, n_trials: int, sr_trials_sd: float | None = None) -> float:
    """Bailey & Lopez de Prado (2014). Monthly returns; returns the probability that the true Sharpe > 0 after deflation."""
    r = r.dropna()
    T = len(r)
    sr = r.mean() / r.std()
    sk = float(((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3)
    ku = float(((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4)
    sd = sr_trials_sd if sr_trials_sd else math.sqrt(1 / T)
    em = 0.5772156649
    from statistics import NormalDist
    nd = NormalDist()
    if n_trials > 1:
        sr0 = sd * ((1 - em) * nd.inv_cdf(1 - 1 / n_trials) + em * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    else:
        sr0 = 0.0
    z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return nd.cdf(z)
