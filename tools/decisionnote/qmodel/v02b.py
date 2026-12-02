"""v0.2b: generic core + type-specific corrections (partial pooling, per 03 §4.3).

Every type shares the same 8 core signals (generic checklist); each type then adds its own candidate signals (the 01-doc reading).
Weights are learned only on the development period (2014–2019): w = max(0, IC_dev) per signal within the type, shrunk toward the core's equal weights,
then tested once on the validation period (2020–2025).

python3 -m qmodel.v02b
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import evaluate as E
from . import pit
from .v02 import DEV_END, GROUP_MIN

CORE = {  # name: (column, sign)
    "ep": ("ep", 1), "g": ("g", 1), "roic": ("roic_5y_xgw", 1), "acc": ("accruals", -1), "lev": ("nd_ebitda_c", -1),
    "mom": ("mom", 1), "ear": ("ear", 1), "sh": ("sh_chg", -1),
}
TYPE_EXTRA = {  # per-type candidates from the 01 doc
    "P1_early": {"runway": ("runway_c", 1), "ev_cash": ("ev_mcap", -1)},
    "P2_distress_turn": {"dm": ("dm", 1), "pb": ("pb_log", -1), "icr": ("icr_c", 1)},
    "P3_deep_cyclical": {"mz_contra": ("mz", -1), "ev_norm": ("ey_norm", 1), "inv_gap": ("inv_gap", -1), "capex_da": ("capex_da", -1)},
    "P4_growth": {"g_accel": ("g_accel", 1), "dm": ("dm", 1), "evs_g": ("evs_g", -1), "sbc": ("sbc_rev", -1)},
    "P5_cyclical": {"mz_contra": ("mz", -1), "ev_norm": ("ey_norm", 1), "g_accel": ("g_accel", 1), "dm": ("dm", 1)},
    "P6_quality": {"gm_sd": ("gm_sd5", -1), "fcf_y": ("fcf_yield", 1), "dm": ("dm", 1)},
    "P7_defensive_income": {"div_y": ("div_yield", 1), "fcf_y": ("fcf_yield", 1), "gm_sd": ("gm_sd5", -1), "cover": ("div_cover", 1)},
    "P8_mature_value": {"fcf_y": ("fcf_yield", 1), "decline": ("g", 1), "gw": ("gw_jump", -1)},
}


def prep(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["nd_ebitda_c"] = d["nd_ebitda"].clip(-5, 10)
    d.loc[(d["ebitda"] <= 0) & (d["debt"] > 0), "nd_ebitda_c"] = 10
    d["runway_c"] = d["runway_m"].clip(upper=60)
    d["ev_mcap"] = d["ev"] / d["mcap"]
    d["pb_log"] = np.log(d["pb"].where(d["pb"] > 0))
    d["icr_c"] = d["icr"].clip(-10, 50) if "icr" in d else np.nan
    d["mz"] = (d["m_ttm"] - d["margin_avg"]) / d["margin_sd"].clip(lower=0.02)
    d["ey_norm"] = np.where((d["ev_norm_ebit"] > 0) & (d["ev_norm_ebit"] < 1e8), 1 / d["ev_norm_ebit"], -0.05)
    d.loc[d["ev_norm_ebit"].isna(), "ey_norm"] = np.nan
    d["evs_g"] = np.where(d["g"] >= 0.10, d["evs"] / (d["g"] * 100), np.nan)
    d["div_cover"] = (d["fcf"] / d["dividends"]).where(d["dividends"] > 0).clip(-5, 10)
    # group: same date, same type; small groups fall back to the whole universe
    d["_grp"] = d["arch"]
    sizes = d.groupby(["as_of", "_grp"])["ticker"].transform("count")
    d.loc[sizes < GROUP_MIN, "_grp"] = "_all"
    allsig = dict(CORE)
    for ex in TYPE_EXTRA.values():
        allsig.update(ex)
    for name, (col, sgn) in allsig.items():
        if col not in d:
            continue
        v = sgn * d[col].replace([np.inf, -np.inf], np.nan)
        d["z_" + name] = d.assign(_v=v).groupby(["as_of", "_grp"])["_v"].rank(pct=True) - 0.5  # -0.5..+0.5
    return d


def learn(dev: pd.DataFrame, shrink=0.5) -> dict:
    W = {}
    for a, extra in TYPE_EXTRA.items():
        sub = dev[dev["arch"] == a]
        names = list(CORE) + list(extra)
        ics = {}
        for n in names:
            c = "z_" + n
            g = sub[[c, "rel_arch"]].dropna()
            ics[n] = g[c].rank().corr(g["rel_arch"].rank()) if len(g) >= 60 else np.nan
        prior = {n: (1.0 if n in CORE else 0.0) for n in names}
        data = {n: max(0.0, ics[n]) if not np.isnan(ics[n]) else prior[n] * 0.02 for n in names}
        tp, td = sum(prior.values()), sum(data.values()) or 1
        W[a] = {n: shrink * prior[n] / tp + (1 - shrink) * data[n] / td for n in names}
        W[a]["_ic"] = {n: (None if np.isnan(v) else round(float(v), 3)) for n, v in ics.items()}
    return W


def score(d: pd.DataFrame, W: dict, core_only=False) -> pd.Series:
    out = pd.Series(np.nan, index=d.index)
    for a, w in W.items():
        idx = d.index[d["arch"] == a]
        if not len(idx):
            continue
        num = pd.Series(0.0, index=idx)
        den = pd.Series(0.0, index=idx)
        for n, wt in w.items():
            if n.startswith("_") or (core_only and n not in CORE):
                continue
            wt = (1.0 / len(CORE)) if core_only else wt
            z = d.loc[idx, "z_" + n] if ("z_" + n) in d else None
            if z is None or wt == 0:
                continue
            m = z.notna()
            num[m] += wt * z[m]
            den[m] += wt
        out[idx] = (num / den.replace(0, np.nan)) * 4  # scale back to roughly -2..+2
    return out


def evaluate(d, col="S", bull=0.5):
    from .v02 import evaluate as ev
    dd = d.copy()
    dd["S"] = d[col]
    return ev(dd, bull)


def main():
    df = prep(E.load("12m"))
    dev = df[df["as_of"] < DEV_END]
    W = learn(dev)
    df["S_core"] = score(df, W, core_only=True)
    df["S_v02b"] = score(df, W)
    rows = []
    for col in ("S_core", "S_v02b"):
        for thr in (0.5, 0.75):
            for per, r in evaluate(df, col, thr).items():
                rows.append({"model": col, "thr": thr, "period": per, **r})
    res = pd.DataFrame(rows)
    print(res.round(3).to_string())
    # by type, validation period
    rr = []
    for a, sub in df.groupby("arch"):
        for per, ss in (("dev", sub[sub.as_of < DEV_END]), ("val", sub[sub.as_of >= DEV_END])):
            for col in ("S_core", "S_v02b"):
                g = ss[[col, "rel_arch"]].dropna()
                b, s = g[g[col] >= 0.5], g[g[col] <= -0.5]
                rr.append({"arch": a, "per": per, "model": col, "n": len(g),
                           "IC": g[col].rank().corr(g["rel_arch"].rank()) if len(g) > 30 else np.nan,
                           "hit": ((b["rel_arch"] > 0).sum() + (s["rel_arch"] < 0).sum()) / max(1, len(b) + len(s)),
                           "spread_med": b["rel_arch"].median() - s["rel_arch"].median()})
    rr = pd.DataFrame(rr)
    print(rr.pivot_table(index="arch", columns=["per", "model"], values="IC").round(3).to_string())
    print(rr.pivot_table(index="arch", columns=["per", "model"], values="hit").round(3).to_string())
    for a, w in W.items():
        print(a, {k: round(v, 3) for k, v in w.items() if not k.startswith("_")})
        print("   dev IC", w["_ic"])
    (pit.CACHE / "v02b_weights.json").write_text(json.dumps(W, indent=1))
    df.to_pickle(pit.CACHE / "v02b_scored.pkl")
    res.to_csv(pit.CACHE / "v02b_results.csv", index=False)
    rr.to_csv(pit.CACHE / "v02b_by_arch.csv", index=False)


if __name__ == "__main__":
    main()
