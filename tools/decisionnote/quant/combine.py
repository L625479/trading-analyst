"""Doc-06 v0.2 rule-layer score (S02) rebuilt on the monthly panel, and its combination with the quant score.

S02 follows qmodel/spec_v0_2.yaml exactly: 8 core signals, percentile within same month and type (whole cross-section if the type
has < 15 stocks), mean x 4; P2 uses accruals + earnings reaction only; P3/P7/P8 are neutral (0). Verdict at +-0.5.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import evalq as E
from . import lab as L

CORE = {"ep": 1, "g": 1, "roic_5y_xgw": 1, "accruals": -1, "nd_ebitda_c": -1, "mom": 1, "ear": 1, "sh_chg": -1}
RELIABLE = ["P1_early", "P4_growth", "P5_cyclical", "P6_quality"]
NEUTRAL = ["P3_deep_cyclical", "P7_defensive_income", "P8_mature_value"]


def s02(d: pd.DataFrame) -> pd.Series:
    n = d.groupby(["as_of", "arch"])["ticker"].transform("count")
    grp = np.where(n >= 15, d["arch"], "_all")
    Z = {}
    for c, sgn in CORE.items():
        v = sgn * d[c].replace([np.inf, -np.inf], np.nan)
        Z[c] = v.groupby([d["as_of"], grp]).rank(pct=True) - 0.5
    Z = pd.DataFrame(Z)
    core = (Z.mean(axis=1) * 4).where(Z.notna().sum(axis=1) >= 5)
    p2 = Z[["accruals", "ear"]].mean(axis=1) * 4
    s = pd.Series(np.where(d["arch"].isin(RELIABLE), core, np.where(d["arch"] == "P2_distress_turn", p2, 0.0)), index=d.index)
    return s


def pct_in_type(d, col):
    return d.groupby(["as_of", "arch"])[col].rank(pct=True) - 0.5


def summary(dd: pd.DataFrame, qcol="Q", h="12m") -> pd.DataFrame:
    """dd: quarter-end rows of one sample with S02, the quant score and forward returns. Within-type IC by type and overall."""
    dd = dd.copy()
    E.NW_LAG["12m"] = E.NW_LAG["12mN"] = 4      # quarter-end observations: a 12-month return overlaps 4 quarters
    dd["S02p"], dd["Qp"] = pct_in_type(dd, "S02"), pct_in_type(dd, qcol)
    dd["COMBO"] = np.where(dd["arch"].isin(NEUTRAL), dd["Qp"], dd[["S02p", "Qp"]].mean(axis=1))
    out = []
    for name, col in (("S02", "S02"), ("Q", qcol), ("COMBO", "COMBO")):
        sub = dd if name != "S02" else dd[~dd["arch"].isin(NEUTRAL)]
        s = E.ic_summary(E.ic_table(sub, col, h), h)[["IC", "t"]]
        s.columns = [f"{name}_IC", f"{name}_t"]
        out.append(s)
    res = pd.concat(out, axis=1)
    cov = dd[~dd["arch"].isin(NEUTRAL)]
    cov = cov.dropna(subset=["S02", qcol])
    corr = cov.groupby(["as_of", "arch"]).apply(lambda g: E._spearman(g["S02"].values, g[qcol].values) if len(g) >= 8 else np.nan)
    res["corr_S02_Q"] = corr.groupby("arch").mean()
    res.loc["ALL", "corr_S02_Q"] = corr.mean()
    return res


def verdict_table(dd: pd.DataFrame, qcol="Q", h="12m") -> pd.DataFrame:
    """Hit rate of 06 bull/bear calls, split by whether the quant score (top/bottom third within type) agrees."""
    dd = dd.dropna(subset=["S02", qcol, f"ret_{h}"]).copy()
    dd["rel"] = dd[f"ret_{h}"] - dd.groupby("as_of")[f"ret_{h}"].transform("median")
    dd["Qp"] = pct_in_type(dd, qcol)
    dd["call"] = np.where(dd["S02"] >= 0.5, 1, np.where(dd["S02"] <= -0.5, -1, 0))
    dd["qcall"] = np.where(dd["Qp"] >= 1 / 6, 1, np.where(dd["Qp"] <= -1 / 6, -1, 0))
    c = dd[dd["call"] != 0].copy()
    c["agree"] = np.where(c["call"] == c["qcall"], "agree", np.where(c["qcall"] == 0, "neutral", "disagree"))
    c["hit"] = (np.sign(c["rel"]) == c["call"]).astype(float)
    c["signed_rel"] = c["rel"] * c["call"]
    rows = []
    for k, g in list(c.groupby("agree")) + [("all calls", c)]:
        rows.append({"quant": k, "n": len(g), "hit": g["hit"].mean(), "signed_rel_median": g["signed_rel"].median(),
                     "signed_rel_mean": g["signed_rel"].mean()})
    # quant-only calls where 06 is neutral by design (P3/P7/P8) or undecided
    q = dd[(dd["call"] == 0) & (dd["qcall"] != 0)].copy()
    q["hit"] = (np.sign(q["rel"]) == q["qcall"]).astype(float)
    q["signed_rel"] = q["rel"] * q["qcall"]
    rows.append({"quant": "06 neutral, quant calls", "n": len(q), "hit": q["hit"].mean(),
                 "signed_rel_median": q["signed_rel"].median(), "signed_rel_mean": q["signed_rel"].mean()})
    return pd.DataFrame(rows).set_index("quant")


def s02_06style(dd: pd.DataFrame, h="12m") -> dict:
    """The statistics doc 06 reports: IC across covered types per date (return relative to the date median), hit rate, spread."""
    dd = dd.dropna(subset=[f"ret_{h}"]).copy()
    dd["rel"] = dd[f"ret_{h}"] - dd.groupby("as_of")[f"ret_{h}"].transform("median")
    cov = dd[~dd["arch"].isin(NEUTRAL)].dropna(subset=["S02"])
    ics = [E._spearman(g["S02"].values, g["rel"].values) for _, g in cov.groupby("as_of") if len(g) >= 8]
    mu, t, n = E.nw(ics, 3)
    b, s = cov[cov["S02"] >= 0.5], cov[cov["S02"] <= -0.5]
    return {"IC": mu, "t": t, "dates": n, "hit": ((b["rel"] > 0).sum() + (s["rel"] < 0).sum()) / max(1, len(b) + len(s)),
            "median_spread": b["rel"].median() - s["rel"].median(), "call_rate_all_types": (len(b) + len(s)) / max(1, len(dd)), "n": len(cov)}


def main():
    from .run_dev2 import OOS_START, RES, eval_frame, scored
    from .run_holdout2 import USED, frozen, q_score
    pd.set_option("display.width", 250)
    d = scored()
    models = {k: (m if m in ("M0", "M1", "M2") else "M0") for k, m in frozen()["models"].items()}
    used = sorted(set(models.values()))
    groups = [("old", ("old",)), ("dev_new", ("dev_new",))] + ([("holdout", ("holdout",))] if USED.exists() else [])
    rows, frames = {}, {}
    for name, samples in groups:
        f = eval_frame(d, samples, used, oos=False)       # ranks, risk matching and S02 all inside this sample
        f["S02"] = s02(f)
        f["Q"] = q_score(f, models)
        qe = f[f["as_of"].str[5:7].isin(["03", "06", "09", "12"])]
        frames[name] = qe
        for per, start in (("2014-2025", "2014-03-31"), ("2017-2025", OOS_START)):
            rows[(name, per)] = s02_06style(qe[qe["as_of"] >= start])
    r = pd.DataFrame(rows).T
    r.to_csv(RES / "combine_s02_replication.csv")
    print("06 rule layer (S02), 12m, quarter-ends — 06-style statistics")
    print(r.round(3).to_string())
    for name, qe in frames.items():
        dd = qe[qe["as_of"] >= OOS_START]
        for h in ("12m", "12mN"):
            s = summary(dd, h=h)
            s.to_csv(RES / f"combine_ic_{name}_{h}.csv")
            print(f"\n{name}: within-type IC vs {'raw' if h == '12m' else 'risk-matched'} 12m return, quarter-ends 2017+")
            print(s.round(3).to_string())
        v = verdict_table(dd)
        v.to_csv(RES / f"combine_calls_{name}.csv")
        print(v.round(3).to_string())


if __name__ == "__main__":
    main()
