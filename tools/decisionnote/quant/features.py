"""Monthly point-in-time feature panel for the quant model (doc 07).

For every (ticker, month-end) it stores:
- the doc-06 snapshot (qmodel.factors.snapshot: annual/quarterly XBRL filed <= as_of, PIT market cap, earnings reaction, momentum)
- extra fundamentals (gross profitability, asset growth, payout, SUE, TTM yields ...), all from filings with filed <= as_of
- price-based features from daily data up to as_of (volatility, beta, residual momentum, drawdown, liquidity ...)
- the PIT archetype (classifier v0.3 as of the latest 4/30)
- forward 1/3/6/12-month returns and forward realised risk (targets; never used as inputs)

python3 -m quant.features types     # classify NEW tickers point-in-time (slow, ~40 min)
python3 -m quant.features build [old dev_new holdout]   # build quant/data/panel_m_<sample>.pkl (~25 min in total, 7 workers)
"""
from __future__ import annotations

import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from classifier import data_sec as S
from classifier import metrics as MT
from qmodel import factors as F
from qmodel import pit
from . import universe as U

warnings.filterwarnings("ignore")
ARCH_NEW = U.DATA / "archetypes_new.json"
MONTHS = [d.strftime("%Y-%m-%d") for d in pd.date_range("2014-01-31", "2025-12-31", freq="ME")]
FU_KEYS = ("gp_a", "altman", "roe_5y", "payout_ratio", "consec_div_years", "op_margin_trend", "ebit_dd", "dol", "ppe_a",
           "capex_s", "rev_yoy_sd", "shares_cagr3", "ev_ebit", "ps", "rev_cagr5", "gm_5y", "gm_sd")


# ---------------------------------------------------------------- archetypes
def arch_key(t: str, d: str) -> str:
    ts = pd.Timestamp(d)
    y = ts.year if ts.month >= 5 else ts.year - 1
    return f"{t}|{y}-04-30"


def archetypes() -> dict:
    a = json.loads((pit.CACHE / "archetypes.json").read_text())
    if ARCH_NEW.exists():
        a.update(json.loads(ARCH_NEW.read_text()))
    return a


def _arch_one(t):
    from qmodel import archetype_pit as AP
    r = AP._one(t)
    for fn in (pit.raw_facts, pit.prices, pit.raw_close, F.splits, F.filings_full):
        fn.cache_clear()
    return r


def _has_raw(t) -> bool:
    cik = S.ticker_to_cik(t)
    return bool(cik) and (pit.CACHE / f"raw_{cik}.json").exists() and (pit.CACHE / f"px_{t}.csv").exists()


def types(workers: int = 3):
    res = json.loads(ARCH_NEW.read_text()) if ARCH_NEW.exists() else {}
    todo = [t for t in U.tickers(("dev_new", "holdout")) if f"{t}|2025-04-30" not in res and _has_raw(t)]
    print("classify", len(todo), flush=True)
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(_arch_one, todo, chunksize=2)):
            res.update(r)
            if i % 25 == 0:
                print("arch", i, flush=True)
                ARCH_NEW.write_text(json.dumps(res))
    ARCH_NEW.write_text(json.dumps(res))
    print("TYPES_DONE", len(res), flush=True)


# ---------------------------------------------------------------- price features
def _mdd(p: np.ndarray) -> float:
    if len(p) < 2:
        return np.nan
    peak = np.maximum.accumulate(p)
    return float((p / peak - 1).min())


def price_feats(t: str) -> pd.DataFrame:
    """Index = month-end strings. Uses adjusted close; features use data <= month-end, targets use data after it."""
    df = pit.prices(t)
    spy = pit.prices("SPY")["Close"]
    if df.empty:
        return pd.DataFrame()
    px = df["Close"].dropna()
    px = px[px > 0]
    vol = df["Volume"].reindex(px.index)
    r = px.pct_change()
    rs = spy.reindex(px.index).pct_change()
    dv = (px * vol).replace(0, np.nan)
    v12 = r.rolling(252, min_periods=200).std()
    v3 = r.rolling(63, min_periods=50).std()
    cov = r.rolling(252, min_periods=200).cov(rs)
    vs = rs.rolling(252, min_periods=200).var()
    beta = cov / vs
    ivar = (v12 ** 2 - beta ** 2 * vs).clip(lower=1e-10)
    cr, crs = r.fillna(0).cumsum(), rs.fillna(0).cumsum()
    illiq = (r.abs() / dv).rolling(63, min_periods=40).mean() * 1e9
    dv3 = dv.rolling(63, min_periods=40).mean()
    max1 = r.rolling(21, min_periods=15).max()
    dn = r.where(rs < 0)
    dbeta = dn.rolling(252, min_periods=60).cov(rs.where(rs < 0)) / rs.where(rs < 0).rolling(252, min_periods=60).var()
    P = px.values
    idx = px.index
    rows = {}
    pos = {}
    for d in MONTHS + [x.strftime("%Y-%m-%d") for x in pd.date_range("2026-01-31", "2026-10-31", freq="ME")]:
        i = idx.searchsorted(pd.Timestamp(d), side="right") - 1
        if i < 0 or (pd.Timestamp(d) - idx[i]).days > 7:
            continue
        pos[d] = i
    sp_idx = spy.index
    S_ = spy.values

    def spy_ret(d0, d1):
        a = sp_idx.searchsorted(pd.Timestamp(d0), side="right") - 1
        b = sp_idx.searchsorted(pd.Timestamp(d1), side="right") - 1
        return S_[b] / S_[a] - 1 if a >= 0 and b > a else np.nan

    all_d = sorted(pos)
    for k, d in enumerate(all_d):
        if d not in MONTHS:
            continue
        i = pos[d]
        m = {}
        if i >= 252:
            m["mom6"] = P[i - 21] / P[i - 126] - 1
            m["rev1m"] = P[i] / P[i - 21] - 1
            m["vol12"] = v12.iloc[i] * np.sqrt(252)
            m["vol3"] = v3.iloc[i] * np.sqrt(252)
            m["beta"] = beta.iloc[i]
            m["dbeta"] = dbeta.iloc[i]
            iv = np.sqrt(ivar.iloc[i])
            m["ivol"] = iv * np.sqrt(252)
            res = (cr.iloc[i - 21] - cr.iloc[i - 252]) - beta.iloc[i] * (crs.iloc[i - 21] - crs.iloc[i - 252])
            m["resmom"] = res / (iv * np.sqrt(231)) if iv > 0 else np.nan
            m["mdd12"] = _mdd(P[i - 252:i + 1])
            m["max1m"] = max1.iloc[i]
            m["illiq"] = illiq.iloc[i]
            m["dvol"] = dv3.iloc[i]
        if i >= 756:
            m["mom36"] = P[i - 252] / P[i - 756] - 1
        # forward targets
        for h, n in (("1m", 1), ("3m", 3), ("6m", 6), ("12m", 12)):
            if k + n < len(all_d):
                d1 = all_d[k + n]
                # the n-th following month-end must be exactly n calendar months ahead (no gaps)
                if (pd.Timestamp(d1).to_period("M") - pd.Timestamp(d).to_period("M")).n == n:
                    j = pos[d1]
                    m[f"ret_{h}"] = P[j] / P[i] - 1
                    m[f"xret_{h}"] = m[f"ret_{h}"] - spy_ret(d, d1)
                    if h in ("3m", "12m") and j - i >= 20 * n:
                        m[f"fvol_{h}"] = float(np.nanstd(r.values[i + 1:j + 1], ddof=1) * np.sqrt(252))
                        m[f"fmdd_{h}"] = _mdd(P[i:j + 1])
        rows[d] = m
    return pd.DataFrame.from_dict(rows, orient="index")


# ---------------------------------------------------------------- extra fundamentals
def _sue(q: pd.Series, n_min: int = 6):
    """Standardised seasonal difference of the latest quarter (seasonal random walk)."""
    if len(q) < 5:
        return None
    d4 = (q - q.shift(4)).dropna()
    d4 = d4[(d4.index.to_series().diff().dt.days.fillna(91).between(60, 130))] if len(d4) > 1 else d4
    if len(d4) < n_min:
        return None
    sd = d4.iloc[-9:-1].std()
    return F._f(d4.iloc[-1] / sd) if sd and sd > 0 else None


# F.snapshot already builds the annual frame and the classifier fundamentals; remember them so extras() need not redo the work
_LAST: dict = {}
_fundamentals_orig = MT.fundamentals


def _fundamentals_memo(df, sic, mcap):
    r = _fundamentals_orig(df, sic, mcap)
    _LAST["df"], _LAST["fu"] = df, r
    return r


MT.fundamentals = _fundamentals_memo


def extras(t: str, cik: int, d: str, m: dict) -> dict:
    out = {}
    ts = pd.Timestamp(d)
    mcap, ev = m.get("mcap"), m.get("ev")
    df, fu = _LAST.get("df"), _LAST.get("fu")
    if df is None or df.empty or fu is None:
        return out
    for k in FU_KEYS:
        out[k] = F._f(fu.get(k))
    a = df["assets"]
    if len(a) >= 2 and pd.notna(a.iloc[-1]) and pd.notna(a.iloc[-2]) and a.iloc[-2] > 0:
        out["asset_g"] = F._f(a.iloc[-1] / a.iloc[-2] - 1)
        ltd = np.fmax(df["ltd"].fillna(0), df["ltd_noncurrent"].fillna(0) + df["ltd_current"].fillna(0)) + df["st_borrow"].fillna(0)
        out["debt_iss"] = F._f((ltd.iloc[-1] - ltd.iloc[-2]) / a.iloc[-2])
    bb = df["buyback"].iloc[-1] if "buyback" in df else np.nan
    dv = df["dividends"].iloc[-1]
    if mcap:
        out["bb_yield"] = F._f((bb if pd.notna(bb) else 0) / mcap)
        out["sh_yield"] = F._f(((bb if pd.notna(bb) else 0) + (dv if pd.notna(dv) else 0)) / mcap)
        if pd.notna(a.iloc[-1]):
            out["cash_mcap"] = F._f((m.get("cash") or 0) / mcap)
    if pd.notna(a.iloc[-1]) and a.iloc[-1] > 0:
        out["cash_a"] = F._f((m.get("cash") or 0) / a.iloc[-1])
        out["lev_a"] = F._f((m.get("debt") or 0) / a.iloc[-1])
    sga, rev = df["sga"].iloc[-1], df["revenue"].iloc[-1]
    out["sga_rev"] = F._f(sga / rev) if pd.notna(sga) and pd.notna(rev) and rev > 0 else None
    if ev and ev > 0 and m.get("ebitda") is not None:
        out["ebitda_ev"] = F._f(m["ebitda"] / ev)
    # quarterly
    qn = pit.quarterly(cik, d, "net_income")
    qr = pit.quarterly(cik, d, "revenue")
    if len(qn) and (ts - qn.index[-1]).days <= 200:
        out["sue"] = _sue(qn)
        ni_ttm = F._ttm(qn, 0)
        if ni_ttm is not None and mcap:
            out["ep_ttm"] = F._f(ni_ttm / mcap)
        ni_prev = F._ttm(qn, 4)
        if ni_ttm is not None and ni_prev is not None and mcap:
            out["de_p"] = F._f((ni_ttm - ni_prev) / mcap)          # change in TTM earnings / price
    if len(qr) and (ts - qr.index[-1]).days <= 200:
        out["sur"] = _sue(qr)
        qg = pit.quarterly(cik, d, "gross_profit")
        if qg.empty:
            qc = pit.quarterly(cik, d, "cogs")
            if len(qc):
                qg = (qr - qc.reindex(qr.index)).dropna()
        if len(qg) >= 5 and qg.index[-1] == qr.index[-1]:
            gm = (qg / qr.reindex(qg.index)).replace([np.inf, -np.inf], np.nan)
            if len(gm) >= 5 and pd.notna(gm.iloc[-1]) and pd.notna(gm.iloc[-5]):
                out["dgm_q"] = F._f(gm.iloc[-1] - gm.iloc[-5])      # yoy change in quarterly gross margin
        qo = pit.quarterly(cik, d, "ocf")
        qc2 = pit.quarterly(cik, d, "capex")
        if len(qo) and (ts - qo.index[-1]).days <= 200:
            o = F._ttm(qo, 0)
            c = F._ttm(qc2, 0) if len(qc2) and qc2.index[-1] == qo.index[-1] else None
            if o is not None and mcap:
                out["fcfy_ttm"] = F._f((o - (c or 0)) / mcap)
                out["acc_ttm"] = F._f(((F._ttm(qn, 0) or np.nan) - o) / a.iloc[-1]) if len(qn) and pd.notna(a.iloc[-1]) and a.iloc[-1] > 0 else None
    return out


# ---------------------------------------------------------------- build
def _one(args):
    t, arches = args
    rows = []
    try:
        cik = S.ticker_to_cik(t)
        if not cik:
            return rows
        pf = price_feats(t)
        if pf.empty:
            return rows
        px = pit.prices(t)["Close"]
        for d in MONTHS:
            a = arches.get(arch_key(t, d)) or {}
            if not a.get("arch") or d not in pf.index:
                continue
            if px.index[0] > pd.Timestamp(d) - pd.Timedelta(days=380):
                continue
            try:
                _LAST.clear()
                m = F.snapshot(t, cik, d)
                m.update(extras(t, cik, d, m))
            except Exception as e:  # noqa: BLE001
                m = {"ticker": t, "as_of": d, "err": str(e)[:120]}
            m.pop("ret_6m", None)
            m["arch"], m["mode"] = a["arch"], a.get("mode")
            m["overlays"] = ",".join(a.get("overlays") or [])
            m.update({k: (None if pd.isna(v) else float(v)) for k, v in pf.loc[d].items()})
            rows.append(m)
    except Exception as e:  # noqa: BLE001
        print("ERR", t, str(e)[:200], file=sys.stderr, flush=True)
    # parsed XBRL facts are large; keep memory flat (SPY prices are re-read per ticker, which is cheap)
    for fn in (pit.raw_facts, pit.prices, pit.raw_close, F.splits, F.filings_full):
        fn.cache_clear()
    return rows


def build(workers: int = 4, samples=("old", "dev_new", "holdout")):
    """One pickle per sample (panel_m_<sample>.pkl), so a sample can be rebuilt without touching the others."""
    arches = archetypes()
    so = U.sample_of()
    tab = U.table().set_index("ticker")
    for smp in samples:
        tick = U.tickers((smp,))
        by_t = {t: {k: v for k, v in arches.items() if k.startswith(t + "|")} for t in tick}
        rows = []
        with ProcessPoolExecutor(workers) as ex:
            for i, r in enumerate(ex.map(_one, [(t, by_t[t]) for t in tick], chunksize=4)):
                rows.extend(r)
                if i % 50 == 0:
                    print(smp, i, len(rows), flush=True)
        df = pd.DataFrame(rows)
        df["sample"] = df["ticker"].map(so)
        df["sector"] = df["ticker"].map(tab["sector"])
        df["idx"] = df["ticker"].map(tab["index"])
        df.to_pickle(U.DATA / f"panel_m_{smp}.pkl")
        print("PANEL_DONE", smp, df.shape, flush=True)


def load_panel(samples=("old", "dev_new", "holdout")) -> pd.DataFrame:
    return pd.concat([pd.read_pickle(U.DATA / f"panel_m_{s}.pkl") for s in samples], ignore_index=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "types":
        types()
    elif cmd == "build":
        build(samples=tuple(sys.argv[2:]) or ("old", "dev_new", "holdout"))
