"""12-factor qualitative composite model: rule-based (reproducible) layer.

snapshot(): computes raw indicators for one stock at one date from PIT data.
score():    turns raw indicators into -2..+2 factor scores under the archetype's interpretation, then a weighted composite.
score_generic(): a type-agnostic baseline (same data, one generic reading for every stock), used for comparison.

Q9 (policy/geopolitics) and Q10 (concentration) need 10-K text and news, so the rule layer leaves them null (LLM layer, see doc 06).
"""
from __future__ import annotations

import functools
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from classifier import data_sec as S
from classifier import metrics as MT
from . import pit

HERE = Path(__file__).resolve().parent
SPEC = yaml.safe_load((HERE / "spec_v0_1.yaml").read_text())
FACTORS = [f"Q{i}" for i in range(1, 13)]


def _f(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


# ---------------------------------------------------------------- splits, shares, market cap
@functools.lru_cache(maxsize=None)
def splits(ticker: str) -> pd.Series:
    p = pit.CACHE / f"splits_{ticker}.json"
    if p.exists():
        d = json.loads(p.read_text())
    else:
        import yfinance as yf
        try:
            s = yf.Ticker(ticker).splits
            d = {str(k.date()): float(v) for k, v in s.items()}
        except Exception:  # noqa: BLE001
            d = {}
        p.write_text(json.dumps(d))
    ser = pd.Series(d, dtype=float)
    if not ser.empty:
        ser.index = pd.to_datetime(ser.index)
    return ser


def _shares_raw(ticker: str, cik: int, as_of: str, lag_q: int = 0):
    """Latest diluted share count as of as_of as filed (split-adjusted to today's basis), before the unit repair.
    lag_q=4 gives the count about a year earlier."""
    facts = pit.raw_facts(cik)
    rows = []
    for tag in S.DURATION["shares_diluted"]:
        node = facts.get(tag)
        if not node:
            continue
        for f in node["units"].get("shares", []):
            if f.get("filed", "9999") <= as_of and "start" in f:
                rows.append((f["end"], f["filed"], float(f["val"])))
        if rows:
            break
    if not rows:
        return None
    by_end = {}
    for e, fl, v in rows:
        if e not in by_end or fl > by_end[e][0]:
            by_end[e] = (fl, v)
    ends = sorted(by_end)
    # spread out by quarter-ends, take the lag_q-th from the latest
    picked = [ends[-1]]
    for e in reversed(ends[:-1]):
        if (pd.Timestamp(picked[-1]) - pd.Timestamp(e)).days >= 80:
            picked.append(e)
        if len(picked) > lag_q:
            break
    if len(picked) <= lag_q:
        return None
    e = picked[lag_q]
    fl, v = by_end[e]
    sp = splits(ticker)
    if not sp.empty:
        v *= float(sp[sp.index > pd.Timestamp(fl)].prod())
    return v if v > 0 else None


def _px_at(series: pd.Series, d) -> float | None:
    s = series[series.index <= pd.Timestamp(d)]
    if s.empty or (pd.Timestamp(d) - s.index[-1]).days > 10:
        return None
    return _f(s.iloc[-1])


# ---- share-count unit repair (2026-11-16; found while building doc 07, see doc 06 section 12 and doc 07 section 2.3)
# Some companies file share counts in thousands or millions, which makes price x shares 1e3 or 1e6 too small (MCD at
# USD 0.2m). Daily turnover = 63-day average dollar volume / market cap does not depend on the share count: its log10 is
# normally about -2.2 (0.7% a day) and a unit error shifts it by +3 or +6. Same rule as quant/clean.py.
UNIT_LT_MED = -2.16          # universe median of log10 turnover (S&P 1500 non-financials, 2014-2025)


@functools.lru_cache(maxsize=None)
def _dvol(ticker: str) -> pd.Series:
    px = pit.prices(ticker)
    if px is None or px.empty or "Volume" not in px:
        return pd.Series(dtype=float)
    return (px["Close"] * px["Volume"]).replace(0, np.nan).rolling(63, min_periods=40).mean()


def _lt(ticker: str, shares, d) -> float | None:
    """log10 of daily turnover at date d implied by a split-adjusted share count."""
    px = _px_at(pit.raw_close(ticker), d)
    dv = _dvol(ticker)
    dv = dv[dv.index <= pd.Timestamp(d)]
    if not shares or not px or dv.empty or (pd.Timestamp(d) - dv.index[-1]).days > 10:
        return None
    v = _f(dv.iloc[-1])
    return math.log10(v / (shares * px)) if v and v > 0 else None


def _unit_class(lt):
    """1.0 = looks right; 1e3 / 1e6 = filed in thousands / millions; None = implausible and not repairable."""
    if lt is None:
        return 1.0
    if lt >= 2.6:
        return 1e6
    if lt >= 0.4:
        return 1e3
    if lt >= -0.3 or lt < -4:
        return None
    return 1.0


@functools.lru_cache(maxsize=None)
def _lt_ref(ticker: str, cik: int):
    """(median, count) of the stock's own log turnover over month-ends where the filed share count looks right.
    Uses the whole price history: it only calibrates the unit check and carries no return information."""
    px = pit.raw_close(ticker)
    if px.empty:
        return None, 0
    vals = []
    for d in pd.date_range(max(px.index[0], pd.Timestamp("2014-01-01")), px.index[-1], freq="ME"):
        ds = d.strftime("%Y-%m-%d")
        lt = _lt(ticker, _shares_raw(ticker, cik, ds), ds)
        if lt is not None and _unit_class(lt) == 1.0:
            vals.append(lt)
    return (float(np.median(vals)) if vals else None), len(vals)


def unit_factor(ticker: str, cik: int, shares: float, d: str):
    """Multiplier that repairs a share count filed in thousands or millions (1.0 = no change); None = unusable."""
    lt = _lt(ticker, shares, d)
    k = _unit_class(lt)
    if k in (1e3, 1e6):
        med, n = _lt_ref(ticker, cik)
        ref, tol = (med, 0.8) if n >= 12 else (UNIT_LT_MED, 1.0)
        if abs(lt - math.log10(k) - ref) > tol:
            k = None
    elif k == 1.0:
        px = _px_at(pit.raw_close(ticker), d)
        if px and shares * px < 1e6:          # below USD 1m and no repair possible
            k = None
    return k


def shares_pit(ticker: str, cik: int, as_of: str, lag_q: int = 0):
    """Diluted share count as of as_of (split-adjusted), with unit errors repaired; None when the count is unusable."""
    v = _shares_raw(ticker, cik, as_of, lag_q)
    if not v:
        return None
    d = (pd.Timestamp(as_of) - pd.Timedelta(days=91 * lag_q)).strftime("%Y-%m-%d")
    k = unit_factor(ticker, cik, v, d)
    return v * k if k else None


def mcap_pit(ticker: str, cik: int, as_of: str):
    sh = shares_pit(ticker, cik, as_of)
    px = _px_at(pit.raw_close(ticker), as_of)
    return sh * px if sh and px else None


# ---------------------------------------------------------------- full 8-K history (earnings dates, red flags)
@functools.lru_cache(maxsize=None)
def filings_full(cik: int) -> list[dict]:
    p = pit.CACHE / f"subfull_{cik}.json"
    if p.exists():
        return json.loads(p.read_text())
    d = S._get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    blocks = [d["filings"]["recent"]]
    for fdesc in d["filings"].get("files", []):
        if fdesc.get("filingTo", "9999") < "2010-01-01":
            continue
        try:
            blocks.append(S._get(f"https://data.sec.gov/submissions/{fdesc['name']}"))
        except Exception:  # noqa: BLE001
            pass
    rows = []
    for r in blocks:
        n = len(r.get("form", []))
        items = r.get("items", [""] * n)
        for i in range(n):
            f = r["form"][i]
            if f in ("8-K", "8-K/A", "NT 10-K", "NT 10-Q", "10-K", "10-K/A"):
                rows.append({"form": f, "date": r["filingDate"][i], "items": items[i] or ""})
    p.write_text(json.dumps(rows))
    return rows


def events(cik: int, as_of: str) -> dict:
    rows = [r for r in filings_full(cik) if r["date"] <= as_of]
    t = pd.Timestamp(as_of)
    age = lambda r: (t - pd.Timestamp(r["date"])).days  # noqa: E731
    it = lambda r: set(r["items"].split(","))  # noqa: E731
    return {
        "earn_dates": sorted(r["date"] for r in rows if r["form"] == "8-K" and "2.02" in it(r) and age(r) <= 400),
        "non_reliance_3y": any(r["form"].startswith("8-K") and "4.02" in it(r) and age(r) <= 1095 for r in rows),
        "nt10k_3y": any(r["form"].startswith("NT 10") and age(r) <= 1095 for r in rows),
        "auditor_change_3y": any(r["form"].startswith("8-K") and "4.01" in it(r) and age(r) <= 1095 for r in rows),
        "restructuring_1y": any(r["form"].startswith("8-K") and "2.05" in it(r) and age(r) <= 365 for r in rows),
    }


# ---------------------------------------------------------------- macro
_MAC = {}


def macro_at(as_of: str) -> dict:
    if as_of in _MAC:
        return _MAC[as_of]
    t = pd.Timestamp(as_of)
    out = {}
    lag = pd.Timedelta(days=1)
    tips = pit.fred("DFII10")
    a, b = tips[tips.index <= t - lag], tips[tips.index <= t - pd.Timedelta(days=182)]
    out["tips"] = _f(a.iloc[-1]) / 100 if len(a) else None
    out["tips_6m"] = (_f(a.iloc[-1]) - _f(b.iloc[-1])) if len(a) and len(b) else None
    ip = pit.fred("INDPRO")
    ipy = ip.pct_change(12)
    a = ipy[ipy.index <= t - pd.Timedelta(days=45)]  # publication lag
    b = ipy[ipy.index <= t - pd.Timedelta(days=45 + 182)]
    out["ip_accel"] = (_f(a.iloc[-1]) - _f(b.iloc[-1])) if len(a) and len(b) else None
    sp = pit.fred("BAA10Y")
    a, b = sp[sp.index <= t - lag], sp[sp.index <= t - pd.Timedelta(days=182)]
    out["spread_6m"] = (_f(a.iloc[-1]) - _f(b.iloc[-1])) if len(a) and len(b) else None
    _MAC[as_of] = out
    return out


# ---------------------------------------------------------------- snapshot
def _ttm(q: pd.Series, k: int = 0):
    """Trailing 4 quarters ending k quarters ago; returns None if quarters are missing."""
    if len(q) < 4 + k:
        return None
    w = q.iloc[len(q) - 4 - k: len(q) - k]
    span = (w.index[-1] - w.index[0]).days
    if not (250 <= span <= 300):
        return None
    return _f(w.sum())


def _last_inst(cik, as_of, concept, lag_days=0):
    s = pit.instant_series(cik, as_of, concept)
    if s.empty:
        return None, None
    if lag_days:
        s = s[s.index <= s.index[-1] - pd.Timedelta(days=lag_days)]
        if s.empty:
            return None, None
    return _f(s.iloc[-1]), s.index[-1]


def snapshot(ticker: str, cik: int, as_of: str, sic=None) -> dict:
    m: dict = {"ticker": ticker, "as_of": as_of}
    t = pd.Timestamp(as_of)
    mcap = mcap_pit(ticker, cik, as_of)
    m["mcap"] = mcap
    df = MT._frame(pit.annual(cik, as_of))
    if df.empty:
        return m
    # annual-statement metrics: reuse classifier definitions (fed the PIT market cap)
    fu = MT.fundamentals(df, sic, mcap)
    for k in ("roic_5y_xgw", "roic_5y", "gm_sd5", "nd_ebitda", "icr", "accruals", "beneish_m", "fcf", "fcf_yield",
              "div_yield", "dividends", "sbc_rev", "net_debt", "ebitda", "ocf", "op_margin", "fin_years", "rev_cagr3"):
        m[k] = _f(fu.get(k))
    last_fy = df.index[-1]
    m["fy_age_days"] = (t - last_fy).days
    # annual margin history (for cycle position)
    rev_a = df["revenue"]
    op_a = df["op_income"].fillna(df["pretax"] + df["interest"].fillna(0))
    marg = (op_a / rev_a).replace([np.inf, -np.inf], np.nan).dropna()
    marg = marg[(marg > -1) & (marg < 1)]
    m["margin_hist_n"] = len(marg)
    m["margin_avg"] = _f(marg.mean()) if len(marg) >= 5 else None
    m["margin_sd"] = _f(marg.std()) if len(marg) >= 5 else None
    # capex / D&A
    cap, dna = df["capex"].iloc[-1], df["dna"].iloc[-1]
    m["capex_da"] = _f(cap / dna) if pd.notna(cap) and pd.notna(dna) and dna > 0 else None
    # goodwill jump
    if len(df) >= 2 and pd.notna(df["goodwill"].iloc[-1]) and pd.notna(df["assets"].iloc[-2]) and df["assets"].iloc[-2] > 0:
        m["gw_jump"] = _f((df["goodwill"].iloc[-1] - (df["goodwill"].iloc[-2] if pd.notna(df["goodwill"].iloc[-2]) else 0)) / df["assets"].iloc[-2])
    # quarterly TTM
    qr = pit.quarterly(cik, as_of, "revenue")
    qo = pit.quarterly(cik, as_of, "op_income")
    fresh = len(qr) and (t - qr.index[-1]).days <= 200
    if fresh:
        r0, r4, r2, r6 = _ttm(qr, 0), _ttm(qr, 4), _ttm(qr, 2), _ttm(qr, 6)
        m["rev_ttm"] = r0
        m["g"] = (r0 / r4 - 1) if r0 and r4 and r4 > 0 else None
        g2 = (r2 / r6 - 1) if r2 and r6 and r6 > 0 else None
        m["g_accel"] = (m["g"] - g2) if m["g"] is not None and g2 is not None else None
        if len(qo) and qo.index[-1] == qr.index[-1]:
            qo = qo.reindex(qr.index)
            o0, o4 = _ttm(qo, 0), _ttm(qo, 4)
            m["m_ttm"] = (o0 / r0) if o0 is not None and r0 else None
            m["dm"] = (m["m_ttm"] - o4 / r4) if m.get("m_ttm") is not None and o4 is not None and r4 else None
    if m.get("rev_ttm") is None and (t - last_fy).days <= 460:
        m["rev_ttm"] = _f(rev_a.iloc[-1])
        if len(rev_a) >= 2 and rev_a.iloc[-2] > 0:
            m["g"] = _f(rev_a.iloc[-1] / rev_a.iloc[-2] - 1)
        if len(marg):
            m["m_ttm"] = _f(marg.iloc[-1])
            if len(marg) >= 2:
                m["dm"] = _f(marg.iloc[-1] - marg.iloc[-2])
    # inventory vs sales
    inv0, d0 = _last_inst(cik, as_of, "inventory")
    if inv0 and d0 is not None:
        inv4, _ = _last_inst(cik, as_of, "inventory", lag_days=330)
        if inv4 and m.get("g") is not None:
            m["inv_gap"] = (inv0 / inv4 - 1) - m["g"]
    # balance sheet (latest quarter) → EV
    cash = (_last_inst(cik, as_of, "cash")[0] or 0) + (_last_inst(cik, as_of, "st_inv")[0] or 0)
    ltd = max(_last_inst(cik, as_of, "ltd")[0] or 0,
              (_last_inst(cik, as_of, "ltd_noncurrent")[0] or 0) + (_last_inst(cik, as_of, "ltd_current")[0] or 0))
    debt = ltd + (_last_inst(cik, as_of, "st_borrow")[0] or 0)
    m["cash"], m["debt"] = cash, debt
    eq, _ = _last_inst(cik, as_of, "equity")
    if mcap:
        m["ev"] = mcap + debt - cash
        m["pb"] = mcap / eq if eq and eq > 0 else None
        m["ep"] = _f(fu.get("net_income")) / mcap if fu.get("net_income") is not None else None
        if m.get("rev_ttm"):
            m["evs"] = m["ev"] / m["rev_ttm"]
            if m.get("margin_avg") is not None:
                ne = m["margin_avg"] * m["rev_ttm"]
                m["ev_norm_ebit"] = m["ev"] / ne if ne > 0 else 1e9
    # cash runway (months)
    ocf, capx = fu.get("ocf"), df["capex"].iloc[-1]
    if ocf is not None:
        burn = -(ocf - (capx if pd.notna(capx) else 0))
        m["runway_m"] = (cash / burn * 12) if burn > 0 else 999.0
    # share count change
    s0, s4 = shares_pit(ticker, cik, as_of), shares_pit(ticker, cik, as_of, lag_q=4)
    m["sh_chg"] = (s0 / s4 - 1) if s0 and s4 else None
    # events and earnings reaction
    ev = events(cik, as_of)
    m.update({k: v for k, v in ev.items() if k != "earn_dates"})
    px, spy = pit.prices(ticker)["Close"], pit.prices("SPY")["Close"]
    recent = [d for d in ev["earn_dates"] if (t - pd.Timestamp(d)).days <= SPEC["rules"]["Q8"]["max_age_days"]]
    if recent:
        d = pd.Timestamp(recent[-1])
        i = px.index.searchsorted(d)
        if 1 <= i < len(px) - 1 and px.index[i + 1] <= t:
            a, b = px.index[i - 1], px.index[i + 1]
            sa, sb = _px_at(spy, a), _px_at(spy, b)
            if sa and sb:
                m["ear"] = _f(px.loc[b] / px.loc[a] - sb / sa)
    # momentum
    p = px[px.index <= t]
    if len(p) >= 253 and (t - p.index[-1]).days <= 10:
        m["mom"] = _f(p.iloc[-22] / p.iloc[-253] - 1)
        m["hi52"] = _f(p.iloc[-1] / p.iloc[-252:].max())
    m.update(macro_at(as_of))
    return m


# ---------------------------------------------------------------- scoring helpers
def _band(x, cuts, scores=(2, 1, 0, -1, -2)):
    """cuts in ascending order; smaller is better by default (2,1,0,-1,-2)."""
    if x is None:
        return None
    for c, s in zip(cuts, scores):
        if x < c:
            return s
    return scores[len(cuts)]


def _clip(x):
    return None if x is None else int(max(-2, min(2, round(x))))


def q1(m):
    r = SPEC["rules"]["Q1"]
    if any(m.get(k) for k in r["red_flags"]):
        return -2
    a = m.get("accruals")
    s = None
    if a is not None:
        s = 1 if a <= r["accrual_good"] else (-2 if a >= r["accrual_very_bad"] else (-1 if a >= r["accrual_bad"] else 0))
    b = m.get("beneish_m")
    if b is not None and b > r["beneish_flag"]:
        s = min(s if s is not None else 0, -1)
    if m.get("auditor_change_3y") and s is not None:
        s = min(s, 0)
    return s


def q2(m, arch):
    r = SPEC["rules"]["Q2"]
    if arch == "P1_early":
        rw = m.get("runway_m")
        return _band(rw, r["runway_months"], (-2, -1, 0, 1, 2)) if rw is not None else None
    nd, icr, mc = m.get("net_debt"), m.get("icr"), m.get("mcap")
    nde = m.get("nd_ebitda")
    if nd is None:
        return None
    if nd < 0:
        return 2 if mc and -nd > 0.2 * mc else 1
    ebitda = m.get("ebitda")
    if ebitda is not None and ebitda <= 0:
        return -2
    if (icr is not None and icr < r["icr_distress"]) or (nde is not None and nde >= r["nde_high"]):
        return -2
    if (icr is not None and icr < r["icr_low"]) or (nde is not None and nde >= r["nde_mid"]):
        return -1
    if nde is not None and nde < r["nde_ok"] and (icr is None or icr >= r["icr_ok"]):
        return 1
    return 0


def q3(m, arch):
    r = SPEC["rules"]["Q3"]
    g, acc, dm = m.get("g"), m.get("g_accel"), m.get("dm")
    if g is None and dm is None:
        return None
    if arch in ("P8_mature_value", "P7_defensive_income"):
        s = 0
        if g is not None:
            s += -2 if g <= r["decline_severe"] else (-1 if g <= r["decline_mild"] else (1 if g >= 0.05 else 0))
        if dm is not None:
            s += 1 if dm >= r["margin_pp"] else (-1 if dm <= -r["margin_pp"] else 0)
        return _clip(s)
    if arch == "P2_distress_turn":
        if dm is None:
            return None
        return 2 if dm >= 0.03 else (1 if dm >= 0.01 else (-1 if dm <= -0.03 else 0))
    s = 0
    if acc is not None:
        s += 1 if acc >= r["accel_pp"] else (-1 if acc <= -r["accel_pp"] else 0)
    if dm is not None:
        s += 1 if dm >= r["margin_pp"] else (-1 if dm <= -r["margin_pp"] else 0)
    if arch == "P4_growth" and g is not None and g < 0.05:
        s -= 1  # the growth thesis is breaking down
    return _clip(s)


def q4(m):
    r = SPEC["rules"]["Q4"]
    roic, sd = m.get("roic_5y_xgw") or m.get("roic_5y"), m.get("gm_sd5")
    if roic is None:
        return None
    if roic < 0:
        return -2
    if roic >= r["oligo"]["roic"] and (sd is None or sd <= r["oligo"]["gm_sd"]):
        return 2
    if roic >= r["diff"]["roic"] and (sd is None or sd <= r["diff"]["gm_sd"]):
        return 1
    if roic < r["weak_roic"]:
        return -1
    return 0


def q5(m):
    r = SPEC["rules"]["Q5"]
    mt, avg, sd = m.get("m_ttm"), m.get("margin_avg"), m.get("margin_sd")
    if mt is None or avg is None:
        return None
    z = (mt - avg) / max(sd or 0, 0.02)
    s = _band(z, r["margin_z"])  # far below average → +2 (trough), far above → -2 (peak)
    ig = m.get("inv_gap")
    if ig is not None and ig >= r["inv_gap_pp"]:
        s -= 1
    return _clip(s)


def q6(m, arch):
    r = SPEC["rules"]["Q6"]
    if arch in ("P3_deep_cyclical", "P5_cyclical"):
        return _band(m.get("ev_norm_ebit"), r["cyc_ev_norm_ebit"])
    if arch == "P4_growth":
        g, evs = m.get("g"), m.get("evs")
        if g is None or evs is None:
            return None
        if g < 0.10:  # growth too low for EV/S ÷ g to mean anything; fall back to FCF yield
            fy = m.get("fcf_yield")
            return _band(fy, r["quality_fcf_yield"], (-2, -1, 0, 1, 2)) if fy is not None else None
        return _band(evs / (g * 100), r["growth_evs_per_g"])
    if arch == "P6_quality":
        fy = m.get("fcf_yield")
        return _band(fy, r["quality_fcf_yield"], (-2, -1, 0, 1, 2)) if fy is not None else None
    if arch == "P7_defensive_income":
        dy, tips = m.get("div_yield"), m.get("tips")
        s1 = _band(dy - tips, r["defensive_yield_spread"], (-2, -1, 0, 1, 2)) if dy is not None and tips is not None else None
        fy = m.get("fcf_yield")
        s2 = _band(fy, r["value_fcf_yield"], (-2, -1, 0, 1, 2)) if fy is not None else None
        xs = [x for x in (s1, s2) if x is not None]
        return _clip(sum(xs) / len(xs)) if xs else None
    if arch == "P8_mature_value":
        fy = m.get("fcf_yield")
        return _band(fy, r["value_fcf_yield"], (-2, -1, 0, 1, 2)) if fy is not None else None
    if arch == "P2_distress_turn":
        pb = m.get("pb")
        return _band(pb, r["distress_pb"], (2, 1, 0, -1)) if pb is not None else None
    if arch == "P1_early":
        ev = m.get("ev")
        if ev is None:
            return None
        return 2 if ev < 0 else 0
    return None


def q7(m, arch):
    r = SPEC["rules"]["Q7"]
    sc = m.get("sh_chg")
    s = None
    if sc is not None:
        s = 1 if sc <= r["buyback"] else (-2 if sc >= r["dilution_severe"] else (-1 if sc >= r["dilution"] else 0))
    if (m.get("sbc_rev") or 0) >= r["sbc_rev"]:
        s = (s or 0) - 1
    if (m.get("gw_jump") or 0) >= r["goodwill_jump"]:
        s = (s or 0) - 1
    if arch in ("P3_deep_cyclical", "P5_cyclical"):
        mt, avg, sd = m.get("m_ttm"), m.get("margin_avg"), m.get("margin_sd")
        if mt is not None and avg is not None and m.get("capex_da") is not None:
            z = (mt - avg) / max(sd or 0, 0.02)
            if z > 0.5 and m["capex_da"] > r["peak_capex_da"]:
                s = (s or 0) - 1
    if arch == "P7_defensive_income" and m.get("fcf") is not None and m.get("dividends"):
        cov = m["fcf"] / m["dividends"]
        if cov < 1:
            s = (s or 0) - (2 if cov < 0.7 else 1)
    if arch == "P1_early" and sc is not None and sc >= 0.20:
        s = -2
    return _clip(s)


def q8(m):
    return _band(m.get("ear"), SPEC["rules"]["Q8"]["ear"], (-2, -1, 0, 1, 2))


def q11(m, arch):
    r = SPEC["rules"]["Q11"]
    if arch in ("P4_growth", "P6_quality", "P7_defensive_income"):
        d = m.get("tips_6m")
        if d is None:
            return None
        lo, hi = r["real_rate_6m"]
        if d <= -lo:
            return 1
        if d >= hi and arch != "P6_quality":
            return -2
        return -1 if d >= lo else 0
    if arch in ("P3_deep_cyclical", "P5_cyclical"):
        a = m.get("ip_accel")
        if a is None:
            return None
        return 1 if a >= r["ip_accel_pp"] else (-1 if a <= -r["ip_accel_pp"] else 0)
    if arch == "P2_distress_turn":
        d = m.get("spread_6m")
        if d is None:
            return None
        return 1 if d <= -r["spread_6m"] else (-1 if d >= r["spread_6m"] else 0)
    return None


def q12(m):
    p = m.get("mom_pctl")
    if p is None:
        return None
    a, b, c = SPEC["rules"]["Q12"]["mom_pctl"]
    return -2 if p < a else (-1 if p < b else (1 if p > c else 0))


def factor_scores(m: dict, arch: str) -> dict:
    return {"Q1": q1(m), "Q2": q2(m, arch), "Q3": q3(m, arch), "Q4": q4(m), "Q5": q5(m) if arch in ("P3_deep_cyclical", "P5_cyclical") else None,
            "Q6": q6(m, arch), "Q7": q7(m, arch), "Q8": q8(m), "Q9": None, "Q10": None, "Q11": q11(m, arch), "Q12": q12(m)}


def composite(fs: dict, weights: dict, arch: str | None = None, gates: bool = True):
    num = den = 0.0
    for k, w in weights.items():
        if w and fs.get(k) is not None:
            num += w * fs[k]
            den += w
    tot = sum(weights.values())
    if den == 0:
        return None, 0.0
    s = num / den
    if gates:
        if fs.get("Q1") == -2:
            s = min(s, SPEC["gates"]["Q1_red_cap"])
        if fs.get("Q2") == -2 and arch not in ("P1_early", "P2_distress_turn"):
            s = min(s, SPEC["gates"]["Q2_red_cap"])
    return s, 100 * den / tot


def score(m: dict, arch: str, weights: dict | None = None) -> dict:
    fs = factor_scores(m, arch)
    w = weights or SPEC["weights"][arch]
    s, cov = composite(fs, w, arch)
    return {"factors": fs, "S": s, "coverage": cov}


# ---------------------------------------------------------------- baselines
EQUAL = {k: (0 if k in ("Q5", "Q9", "Q10") else 1) for k in FACTORS}


def score_generic(m: dict) -> dict:
    """Type-agnostic checklist: one reading for every stock (P/E as the valuation anchor, growth faster is better, no cycle position)."""
    fs = {
        "Q1": q1(m),
        "Q2": q2(m, "P8_mature_value"),
        "Q3": None if m.get("g") is None else (1 if m["g"] >= 0.10 else (-1 if m["g"] < 0 else 0)) + (0 if m.get("dm") is None else (1 if m["dm"] >= 0.02 else (-1 if m["dm"] <= -0.02 else 0))),
        "Q4": q4(m),
        "Q6": _band(m.get("ep"), [0.0, 0.025, 0.04, 0.06, 0.08], (-2, -2, -1, 0, 1, 2)) if m.get("ep") is not None else None,
        "Q7": q7(m, "P8_mature_value"),
        "Q8": q8(m),
        "Q12": q12(m),
    }
    fs["Q3"] = _clip(fs["Q3"])
    s, cov = composite(fs, {k: 1 for k in fs}, None, gates=True)
    return {"factors": fs, "S": s}
