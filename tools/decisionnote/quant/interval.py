"""Expected-return interval (spec: interval). 80% interval for the 12-month return relative to the type median.

location = historical mean relative return of the stock's (type, score quintile) cell, shrunk towards the all-type quintile mean
scale    = predicted 12-month volatility from the risk module (R2)
shape    = 10% / 90% quantiles of the standardised residual (rel − location) / predicted vol in the training window
All three are estimated walk-forward on the development sample (purge 12 months + 1), refit every January.

quant/run.sh -m quant.interval     # needs results/q02_selection_frozen.yaml; coverage on dev (OOS) and, once used, holdout
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import yaml

from . import lab as L
from . import models as M
from . import risk as R
from . import universe as U
from .run_dev2 import DEV, OOS_START, RES, eval_frame, scored
from .run_holdout2 import USED, frozen, q_score

H = 12
K_SHRINK = 300
N_TYPE_MIN = 1000


def build(d: pd.DataFrame, dev_mask) -> pd.DataFrame:
    d = d.copy()
    g = d.groupby(["as_of", "arch"])
    d["qn"] = np.ceil(g["Q"].rank(pct=True) * 5).clip(1, 5)
    d["rel12"] = d["ret_12m"] - d.groupby(["as_of", "arch", d["sample"] == "holdout"])["ret_12m"].transform("median")
    months = sorted(d["as_of"].unique())
    mi = d["as_of"].map({m: i for i, m in enumerate(months)}).values
    d["loc"], d["lo"], d["hi"] = np.nan, np.nan, np.nan
    vol = np.exp(d["R2"])
    for r, pred in M.refit_schedule(months):
        tr = d[dev_mask.values & (mi <= r - H - 1) & d["rel12"].notna() & d["qn"].notna() & vol.notna()]
        te = np.isin(mi, pred)
        pooled = tr.groupby("qn")["rel12"].mean()
        cell = tr.groupby(["arch", "qn"])["rel12"].agg(["mean", "count"])
        w = cell["count"] / (cell["count"] + K_SHRINK)
        loc_tab = (w * cell["mean"] + (1 - w) * pooled.reindex(cell.index.get_level_values("qn")).values)
        key = pd.MultiIndex.from_arrays([d.loc[te, "arch"], d.loc[te, "qn"]])
        loc = pd.Series(loc_tab.reindex(key).values, index=d.index[te])
        loc = loc.fillna(d.loc[te, "qn"].map(pooled))
        d.loc[te, "loc"] = loc
        tr_loc = pd.Series(loc_tab.reindex(pd.MultiIndex.from_arrays([tr["arch"], tr["qn"]])).values, index=tr.index)
        e = (tr["rel12"] - tr_loc) / vol.loc[tr.index]
        qp = e.quantile([0.10, 0.90])
        qt = e.groupby(tr["arch"]).quantile([0.10, 0.90]).unstack()
        nt = tr.groupby("arch").size()
        for k in L.TYPES:
            m = te & (d["arch"].values == k)
            lo, hi = (qt.loc[k, 0.10], qt.loc[k, 0.90]) if k in nt.index and nt[k] >= N_TYPE_MIN else (qp[0.10], qp[0.90])
            d.loc[m, "lo"] = d.loc[m, "loc"] + vol[m] * lo
            d.loc[m, "hi"] = d.loc[m, "loc"] + vol[m] * hi
    return d


def coverage(dd: pd.DataFrame) -> pd.DataFrame:
    z = dd.dropna(subset=["rel12", "lo", "hi"])
    rows = []
    for k, g in list(z.groupby("arch")) + [("ALL", z)]:
        rows.append({"arch": k, "n": len(g), "coverage": ((g["rel12"] >= g["lo"]) & (g["rel12"] <= g["hi"])).mean(),
                     "below": (g["rel12"] < g["lo"]).mean(), "above": (g["rel12"] > g["hi"]).mean(),
                     "width_median": (g["hi"] - g["lo"]).median(), "loc_top_minus_bottom": g[g.qn == 5]["loc"].mean() - g[g.qn == 1]["loc"].mean(),
                     "realised_top_minus_bottom": g[g.qn == 5]["rel12"].mean() - g[g.qn == 1]["rel12"].mean()})
    return pd.DataFrame(rows).set_index("arch")


def main():
    pd.set_option("display.width", 250)
    # q0.2 frozen models; a type whose frozen model is walk-forward (no score before 2017) uses M0 here (DEVIATIONS #8)
    models = {k: (m if m in ("M0", "M1", "M2") else "M0") for k, m in frozen()["models"].items()}
    d = scored()
    used = sorted(set(models.values()))
    parts = [eval_frame(d, DEV, used, oos=False)]
    if USED.exists():
        parts.append(eval_frame(d, ("holdout",), used, oos=False))
    d = pd.concat(parts)
    d["Q"] = q_score(d, models)
    dev = d["sample"].isin(DEV)
    rd, _ = R.scored(d, dev)
    d["R2"] = rd["R2"]
    d = build(d, dev)
    d[["ticker", "as_of", "arch", "sample", "Q", "qn", "loc", "lo", "hi", "rel12", "R2"]].to_pickle(U.DATA / "intervals.pkl")
    for name, mask in (("dev", dev), ("holdout", d["sample"] == "holdout")):
        if name == "holdout" and not USED.exists():
            print("holdout not evaluated yet — skipped")
            continue
        c = coverage(d[mask & (d["as_of"] >= OOS_START)])
        c.to_csv(RES / f"interval_coverage_{name}.csv")
        print(f"\n{name}: 80% interval coverage (OOS 2017+)")
        print(c.round(3).to_string())


if __name__ == "__main__":
    main()
