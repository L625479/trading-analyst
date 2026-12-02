"""Evaluate the panel: v0.1 type-weighted (TW) vs type-specific reading with equal weights (EW) vs a generic checklist (GEN).

The target is relative 12-month return = the stock's 12-month return minus the same-date universe median (strips out market moves and survivorship drift).
Metrics:
- IC: Spearman correlation between the composite score and relative return, computed per date then averaged; t-stat uses Newey-West (lag 3, since 12-month windows overlap).
- Directional hit rate: bullish (S>=0.5) calls with relative return >0, bearish (S<=-0.5) calls with relative return <0.
- Long-short spread: mean relative return of bullish calls minus bearish calls.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from . import factors as F
from . import pit

ARCHS = ["P1_early", "P2_distress_turn", "P3_deep_cyclical", "P4_growth", "P5_cyclical", "P6_quality", "P7_defensive_income", "P8_mature_value"]
ZH = {"P1_early": "早期", "P2_distress_turn": "困境轉機", "P3_deep_cyclical": "深度循環", "P4_growth": "高成長", "P5_cyclical": "景氣循環",
      "P6_quality": "品質複利", "P7_defensive_income": "防禦收益", "P8_mature_value": "成熟價值"}


def load(h="12m"):
    df = pd.read_pickle(pit.CACHE / "panel.pkl")
    df = df[df[f"xret_{h}"].notna()].copy()
    df["rel"] = df[f"xret_{h}"] - df.groupby("as_of")[f"xret_{h}"].transform("median")
    df["rel_arch"] = df[f"xret_{h}"] - df.groupby(["as_of", "arch"])[f"xret_{h}"].transform("median")
    return df


def apply_models(df, spec_weights=None, factor_fn=None):
    W = spec_weights or F.SPEC["weights"]
    fn = factor_fn or F.factor_scores
    out = {"TW": [], "EW": [], "GEN": [], "cov": []}
    fac = []
    for m in df.to_dict("records"):
        a = m["arch"]
        fs = fn(m, a)
        fac.append(fs)
        s, cov = F.composite(fs, W[a], a)
        out["TW"].append(s if cov >= F.SPEC["min_coverage"] else None)
        out["cov"].append(cov)
        s2, _ = F.composite(fs, F.EQUAL, a)
        out["EW"].append(s2)
        out["GEN"].append(F.score_generic(m)["S"])
    for k, v in out.items():
        df[k] = v
    fdf = pd.DataFrame(fac, index=df.index)
    for c in fdf.columns:
        df["f_" + c] = fdf[c]
    return df


def nw_t(x, lag=3):
    x = np.asarray([v for v in x if v is not None and not np.isnan(v)])
    n = len(x)
    if n < 5:
        return np.nan
    e = x - x.mean()
    g0 = (e @ e) / n
    s = g0
    for l in range(1, lag + 1):
        s += 2 * (1 - l / (lag + 1)) * (e[l:] @ e[:-l]) / n
    return x.mean() / np.sqrt(s / n) if s > 0 else np.nan


def ic_by_date(df, col, y="rel", min_n=8):
    ics = []
    for d, g in df.groupby("as_of"):
        g = g[[col, y]].dropna()
        if len(g) >= min_n and g[col].nunique() > 1:
            ics.append(g[col].rank().corr(g[y].rank()))
    return ics


def pooled_ic(df, col, y="rel_arch"):
    g = df[[col, y]].dropna()
    if len(g) < 30 or g[col].nunique() < 2:
        return np.nan, len(g)
    return g[col].rank().corr(g[y].rank()), len(g)


def calls(df, col, y="rel"):
    g = df[[col, y]].dropna()
    bull, bear = g[g[col] >= 0.5], g[g[col] <= -0.5]
    nb, ns = len(bull), len(bear)
    hit_b = (bull[y] > 0).mean() if nb else np.nan
    hit_s = (bear[y] < 0).mean() if ns else np.nan
    hit = ((bull[y] > 0).sum() + (bear[y] < 0).sum()) / (nb + ns) if nb + ns else np.nan
    spread = (bull[y].mean() - bear[y].mean()) if nb and ns else np.nan
    return {"n_bull": nb, "n_bear": ns, "hit_bull": hit_b, "hit_bear": hit_s, "hit": hit, "spread": spread, "n": len(g)}


def summary(df, cols=("TW", "EW", "GEN")):
    res = {}
    for c in cols:
        ics = ic_by_date(df, c)
        r = {"IC": float(np.mean(ics)), "IC_t": float(nw_t(ics)), "IC_pos": float(np.mean(np.array(ics) > 0)), **calls(df, c)}
        for lab, sub in (("2014-19", df[df["as_of"] < "2020-01-01"]), ("2020-25", df[df["as_of"] >= "2020-01-01"])):
            ii = ic_by_date(sub, c)
            r[f"IC_{lab}"] = float(np.mean(ii)) if ii else np.nan
        res[c] = r
    return res


def by_arch(df, cols=("TW", "EW", "GEN")):
    rows = []
    for a in ARCHS:
        sub = df[df["arch"] == a]
        if len(sub) < 30:
            continue
        row = {"arch": a, "n": len(sub), "n_stocks": sub["ticker"].nunique()}
        for c in cols:
            ic, _ = pooled_ic(sub, c)
            k = calls(sub, c, "rel_arch")
            row[f"{c}_IC"] = ic
            row[f"{c}_hit"] = k["hit"]
            row[f"{c}_spread"] = k["spread"]
            row[f"{c}_ncalls"] = k["n_bull"] + k["n_bear"]
        rows.append(row)
    return pd.DataFrame(rows)


def factor_ic(df):
    rows = []
    for a in ARCHS:
        sub = df[df["arch"] == a]
        if len(sub) < 30:
            continue
        row = {"arch": a, "n": len(sub)}
        for q in F.FACTORS:
            col = "f_" + q
            if col in sub and sub[col].notna().sum() >= 30:
                ic, n = pooled_ic(sub, col)
                row[q] = ic
            else:
                row[q] = np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    h = sys.argv[1] if len(sys.argv) > 1 else "12m"
    df = apply_models(load(h))
    print("rows", len(df), "stocks", df["ticker"].nunique(), "dates", df["as_of"].nunique())
    print(df["arch"].value_counts().to_string())
    s = summary(df)
    print(pd.DataFrame(s).T.round(3).to_string())
    print(by_arch(df).round(3).to_string())
    print(factor_ic(df).round(3).to_string())
    df.to_pickle(pit.CACHE / f"scored_v01_{h}.pkl")


if __name__ == "__main__":
    main()
