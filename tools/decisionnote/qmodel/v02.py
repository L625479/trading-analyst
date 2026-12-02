"""v0.2: switch to relative scoring (quintiles within same date and type), then test candidate fixes on the development period (2014–2019) and validation period (2020–2025).

Why change: under v0.1's absolute thresholds, 45% of stocks got Q4=+2, 41% of cyclicals got Q5=-2, and valuation skewed to -1/-2,
so the composite leaned bearish (mean -0.19) and could not separate good from bad. The scale itself is the problem, not the direction.

python3 -m qmodel.v02
"""
from __future__ import annotations

import copy
import json

import numpy as np
import pandas as pd

from . import evaluate as E
from . import factors as F
from . import pit

DEV_END = "2020-01-01"
GROUP_MIN = 15  # if a (date, type) group has fewer stocks than this, rank against the whole universe on that date instead


# ---------------------------------------------------------------- continuous signals per factor (higher = better), interpretation follows type
def _nz(x):
    return None if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))) else x


def signals(m: dict, arch: str, cfg: dict) -> dict:
    g = lambda k: _nz(m.get(k))  # noqa: E731
    s = {}
    # Q1 earnings quality: lower accruals is better; red flags handled separately
    s["Q1"] = -g("accruals") if g("accruals") is not None else None
    # Q2 financial strength
    if arch == "P1_early":
        s["Q2"] = min(g("runway_m") or 0, 60) if g("runway_m") is not None else None
    else:
        nde, eb = g("nd_ebitda"), g("ebitda")
        if eb is not None and eb <= 0 and (g("debt") or 0) > 0:
            s["Q2"] = -20.0
        elif nde is not None:
            s["Q2"] = -max(min(nde, 10), -5)
        else:
            s["Q2"] = None
    # Q3 operating momentum
    ga, dm, gr = g("g_accel"), g("dm"), g("g")
    if arch == "P2_distress_turn":
        s["Q3"] = dm
    elif arch in ("P7_defensive_income", "P8_mature_value") or cfg.get("q3_level"):
        s["Q3"] = (np.clip(gr, -0.5, 1) if gr is not None else 0) + (np.clip(dm, -0.3, 0.3) if dm is not None else 0) if (gr is not None or dm is not None) else None
    else:
        s["Q3"] = (np.clip(ga, -0.5, 0.5) if ga is not None else 0) + (np.clip(dm, -0.3, 0.3) if dm is not None else 0) if (ga is not None or dm is not None) else None
    # Q4 moat: ROIC level minus margin volatility
    roic, sd = g("roic_5y_xgw"), g("gm_sd5")
    s["Q4"] = (np.clip(roic, -0.5, 1.0) if roic is not None else None)
    if s["Q4"] is not None and sd is not None:
        s["Q4"] = s["Q4"] - 0.02 * min(sd, 20)
    # Q5 cycle position (cyclical types only)
    if arch in ("P3_deep_cyclical", "P5_cyclical"):
        mt, avg, msd = g("m_ttm"), g("margin_avg"), g("margin_sd")
        if mt is not None and avg is not None:
            z = (mt - avg) / max(msd or 0, 0.02)
            s["Q5"] = (-z if cfg.get("q5_contrarian", True) else z) - (1.0 if (g("inv_gap") or 0) >= 0.15 else 0)
            if cfg.get("h1") and dm is not None and dm <= -0.05 and mt <= avg + 0.02:
                s["Q5"] += 1.0
        else:
            s["Q5"] = None
    else:
        s["Q5"] = None
    # Q6 valuation (type-specific anchor)
    if arch in ("P3_deep_cyclical", "P5_cyclical"):
        v = g("ev_norm_ebit")
        s["Q6"] = 1 / v if v is not None and 0 < v < 1e8 else (-0.5 if v is not None else None)
    elif arch == "P4_growth":
        evs = g("evs")
        if evs is not None and gr is not None and gr >= 0.10:
            s["Q6"] = -evs / (gr * 100)
        else:
            s["Q6"] = g("fcf_yield")
    elif arch in ("P6_quality", "P8_mature_value"):
        s["Q6"] = g("fcf_yield")
    elif arch == "P7_defensive_income":
        dy, fy = g("div_yield"), g("fcf_yield")
        s["Q6"] = ((dy or 0) + (fy or 0)) / 2 if dy is not None or fy is not None else None
    elif arch == "P2_distress_turn":
        pb = g("pb")
        s["Q6"] = -np.log(pb) if pb and pb > 0 else None
    else:
        ev, mc = g("ev"), g("mcap")
        s["Q6"] = -ev / mc if ev is not None and mc else None
    # Q7 capital allocation
    sc = g("sh_chg")
    if sc is not None:
        v = -np.clip(sc, -0.2, 0.5) - 0.5 * max(0, (g("sbc_rev") or 0) - 0.05) - (0.05 if (g("gw_jump") or 0) >= 0.25 else 0)
        if arch in ("P3_deep_cyclical", "P5_cyclical"):
            mt, avg, msd = g("m_ttm"), g("margin_avg"), g("margin_sd")
            if mt is not None and avg is not None and g("capex_da") is not None:
                if (mt - avg) / max(msd or 0, 0.02) > 0.5 and g("capex_da") > 1.8:
                    v -= 0.05
        if arch == "P7_defensive_income" and g("fcf") is not None and g("dividends"):
            cov = g("fcf") / g("dividends")
            v -= 0.05 if cov < 1 else 0
        s["Q7"] = v
    else:
        s["Q7"] = None
    s["Q8"] = g("ear")
    s["Q12"] = g("mom")
    return s


def score_panel(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Score every row: signals → quintiles within (date, type) → -2..+2 → weighted composite."""
    d = df.copy()
    archs = []
    for m in d.to_dict("records"):
        a = m["arch"]
        if cfg.get("h4") and a == "P2_distress_turn":
            q2 = F.q2(m, "P8_mature_value")
            if q2 is not None and q2 >= 0:
                a = "P8_mature_value"
        archs.append(a)
    d["arch_used"] = archs
    sig = pd.DataFrame([signals(m, a, cfg) for m, a in zip(d.to_dict("records"), archs)], index=d.index)
    d["_grp"] = d["arch_used"]
    sizes = d.groupby(["as_of", "_grp"])["ticker"].transform("count")
    d.loc[sizes < GROUP_MIN, "_grp"] = "_all"
    for q in sig.columns:
        d["s_" + q] = sig[q]
        pct = d.groupby(["as_of", "_grp"])["s_" + q].rank(pct=True)
        d["f_" + q] = np.select([pct <= 0.2, pct <= 0.4, pct <= 0.6, pct <= 0.8, pct <= 1.0], [-2, -1, 0, 1, 2], default=np.nan)
        d.loc[d["s_" + q].isna(), "f_" + q] = np.nan
    # Q1 red flags stay absolute
    red = d["non_reliance_3y"].fillna(False) | d["nt10k_3y"].fillna(False)
    d.loc[red, "f_Q1"] = -2
    # Q11 is a time-series signal (same for every stock on a date), so keep the v0.1 absolute rule
    d["f_Q11"] = [F.q11(m, a) for m, a in zip(d.to_dict("records"), archs)]
    W = cfg["weights"]
    S = []
    for r, a in zip(d.to_dict("records"), archs):
        fs = {q: (None if pd.isna(r.get("f_" + q)) else r.get("f_" + q)) for q in F.FACTORS}
        s, cov = F.composite(fs, W[a] if a in W else W["_all"], a, gates=cfg.get("gates", True))
        S.append(s if cov >= 60 else None)
    d["S"] = S
    return d


def generic_panel(df: pd.DataFrame) -> pd.DataFrame:
    """Generic checklist (percentile version): one reading for every stock; E/P for valuation, growth level, ROIC, accruals, leverage, momentum, earnings reaction, buybacks."""
    d = df.copy()
    sig = {"ep": d["ep"], "g": d["g"], "roic": d["roic_5y_xgw"], "acc": -d["accruals"], "lev": -d["nd_ebitda"].clip(-5, 10),
           "mom": d["mom"], "ear": d["ear"], "sh": -d["sh_chg"]}
    sc = []
    for k, v in sig.items():
        d["_" + k] = v
        pct = d.groupby("as_of")["_" + k].rank(pct=True)
        sc.append(((pct * 5).clip(upper=4.999).fillna(np.nan) // 1 - 2).where(v.notna()))
    d["S"] = pd.concat(sc, axis=1).mean(axis=1)
    return d


def evaluate(d: pd.DataFrame, bull=0.5) -> dict:
    out = {}
    for per, sub in (("all", d), ("dev", d[d["as_of"] < DEV_END]), ("val", d[d["as_of"] >= DEV_END])):
        ics = E.ic_by_date(sub, "S")
        g = sub[["S", "rel"]].dropna()
        b, s = g[g["S"] >= bull], g[g["S"] <= -bull]
        hit = ((b["rel"] > 0).sum() + (s["rel"] < 0).sum()) / max(1, len(b) + len(s))
        out[per] = {"IC": float(np.mean(ics)), "t": float(E.nw_t(ics)), "hit": float(hit),
                    "spread_mean": float(b["rel"].mean() - s["rel"].mean()), "spread_med": float(b["rel"].median() - s["rel"].median()),
                    "calls": int(len(b) + len(s)), "n": int(len(g))}
    return out


def by_arch(d: pd.DataFrame, col="arch_used") -> pd.DataFrame:
    rows = []
    for a, sub in d.groupby(col):
        if len(sub) < 100:
            continue
        r = {"arch": a, "n": len(sub)}
        for per, ss in (("dev", sub[sub["as_of"] < DEV_END]), ("val", sub[sub["as_of"] >= DEV_END])):
            g = ss[["S", "rel_arch"]].dropna()
            r[f"IC_{per}"] = g["S"].rank().corr(g["rel_arch"].rank()) if len(g) > 30 else np.nan
            b, s = g[g["S"] >= 0.5], g[g["S"] <= -0.5]
            r[f"hit_{per}"] = ((b["rel_arch"] > 0).sum() + (s["rel_arch"] < 0).sum()) / max(1, len(b) + len(s))
        rows.append(r)
    return pd.DataFrame(rows)


def learn_weights(dev: pd.DataFrame, base: dict, k=10.0, shrink=0.5, drop_negative=True):
    W = copy.deepcopy(base)
    for a, w in base.items():
        sub = dev[dev["arch_used"] == a]
        if len(sub) < 100:
            continue
        new = {}
        for q, v in w.items():
            col = "f_" + q
            if v == 0 or col not in sub or sub[col].notna().sum() < 50:
                new[q] = v
                continue
            ic, _ = E.pooled_ic(sub, col)
            if np.isnan(ic):
                new[q] = v
            elif drop_negative and ic < 0:
                new[q] = 0.0
            else:
                new[q] = v * max(0.0, 1 + k * ic)
        tot = sum(new.values()) or 1
        new = {q: 100 * x / tot for q, x in new.items()}
        W[a] = {q: round(shrink * w[q] + (1 - shrink) * new[q], 1) for q in w}
    return W


def main():
    df = E.load("12m")
    base = F.SPEC["weights"]
    eq = {a: {q: (0 if q in ("Q9", "Q10") or (q == "Q5" and a not in ("P3_deep_cyclical", "P5_cyclical")) else 10) for q in F.FACTORS} for a in base}
    res, keep = {}, {}
    variants = {
        "R0 percentile, v0.1 weights": {"weights": base},
        "R1 percentile, equal weights": {"weights": eq},
        "R2 +H4 healthy P2 rerouted": {"weights": base, "h4": True},
        "R3 +H1 trough signal": {"weights": base, "h4": True, "h1": True},
        "R4 Q5 momentum (not contrarian)": {"weights": base, "h4": True, "q5_contrarian": False},
    }
    for name, cfg in variants.items():
        d = score_panel(df, cfg)
        res[name] = evaluate(d)
        keep[name] = d
    # weights learned on dev only (H2+H3), applied to val
    dR2 = keep["R2 +H4 healthy P2 rerouted"]
    W_learn = learn_weights(dR2[dR2["as_of"] < DEV_END], base)
    d = score_panel(df, {"weights": W_learn, "h4": True})
    res["R5 R2 + dev-learned weights"] = evaluate(d)
    keep["R5 R2 + dev-learned weights"] = d
    g = generic_panel(df)
    res["GEN-P generic checklist (percentile)"] = evaluate(g)
    rows = []
    for k, v in res.items():
        for per, r in v.items():
            rows.append({"variant": k, "period": per, **r})
    out = pd.DataFrame(rows)
    print(out.round(3).to_string())
    print(by_arch(keep["R2 +H4 healthy P2 rerouted"]).round(3).to_string())
    print(by_arch(keep["R5 R2 + dev-learned weights"]).round(3).to_string())
    out.to_csv(pit.CACHE / "v02_results.csv", index=False)
    (pit.CACHE / "v02_weights.json").write_text(json.dumps(W_learn, indent=1))
    for k, d in keep.items():
        d.to_pickle(pit.CACHE / f"v02_{k.split()[0]}.pkl")
    return out


if __name__ == "__main__":
    main()
