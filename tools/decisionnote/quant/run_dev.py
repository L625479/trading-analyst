"""Development-sample experiments (walk-forward, out-of-sample from 2017-01). Never evaluates holdout returns.

python3 -m quant.run_dev            # full ladder on old + dev_new, writes quant/results/dev_*.csv and selection.yaml
python3 -m quant.run_dev old        # code check on the old sample only (no selection file written)
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import yaml

from . import evalq as E
from . import lab as L
from . import models as M
from . import universe as U

RES = U.HERE / "results"
RES.mkdir(exist_ok=True)
LADDER = ["L0", "L1", "L2", "L3p", "L3t", "L4p", "L4t", "L5"]
OOS_START = "2017-01-31"
DEV = ("old", "dev_new")


def scored(samples=("old", "dev_new", "holdout"), refresh=False) -> pd.DataFrame:
    """Prepared panel + all ladder scores. Training target comes from development rows only."""
    p = U.DATA / ("scores_" + "_".join(samples) + ".pkl")
    if p.exists() and not refresh:
        return pd.read_pickle(p)
    d = L.prepared(samples)
    dev = d["sample"].isin(DEV)
    t = L.targets(d[dev])
    d["y3z_dev"] = t["y3mz"].reindex(d.index)
    d = M.all_scores(d, dev)
    d.to_pickle(p)
    return d


def ladder_table(dd: pd.DataFrame, h="3m", models=LADDER):
    """dd = rows to evaluate (already restricted to a sample and the OOS window)."""
    ics, summ = {}, {}
    for m in models:
        ics[m] = E.ic_table(dd, m, h)
        summ[m] = E.ic_summary(ics[m], h)
    IC = pd.DataFrame({m: summ[m]["IC"] for m in models})
    T = pd.DataFrame({m: summ[m]["t"] for m in models})
    return ics, summ, IC, T


def interaction(ics, a, b, h="3m"):
    """Monthly IC difference a − b by type (and overall), Newey-West t. I(m, d) of doc 03 §4.3."""
    rows = []
    A, B = ics[a].set_index(["as_of", "arch"]), ics[b].set_index(["as_of", "arch"])
    j = A.join(B, lsuffix="_a", rsuffix="_b", how="inner").reset_index()
    j["d"] = j["ic_a"] - j["ic_b"]
    for k, g in list(j.groupby("arch")) + [("ALL", j)]:
        s = g.groupby("as_of").apply(lambda x: np.average(x["d"], weights=x["n_a"])) if k == "ALL" else g.set_index("as_of")["d"]
        mu, t, n = E.nw(s.values, E.NW_LAG[h])
        yrs = s.groupby(s.index.str[:4]).mean()
        rows.append({"arch": k, "I": mu, "t": t, "pos_m": (s > 0).mean(), "pos_y": int((yrs > 0).sum()), "years": len(yrs)})
    return pd.DataFrame(rows).set_index("arch")


def select(summ) -> dict:
    """Per type: best = highest OOS IC; choose the lowest rung whose IC >= best − 1 s.e.(best)."""
    out = {}
    for k in L.TYPES:
        cand = {m: (summ[m].loc[k, "IC"], summ[m].loc[k, "t"]) for m in LADDER if k in summ[m].index and not np.isnan(summ[m].loc[k, "IC"])}
        if not cand:
            continue
        best = max(cand, key=lambda m: cand[m][0])
        ic, t = cand[best]
        se = abs(ic / t) if t and not np.isnan(t) and t != 0 else 0.0
        chosen = next(m for m in LADDER if m in cand and cand[m][0] >= ic - se)
        out[k] = {"best": best, "best_ic": round(float(ic), 4), "se": round(float(se), 4), "chosen": chosen,
                  "chosen_ic": round(float(cand[chosen][0]), 4), "chosen_t": round(float(cand[chosen][1]), 2)}
    return out


def main(samples):
    pd.set_option("display.width", 250)
    d = scored(samples)
    dd = d[d["sample"].isin(DEV) & (d["as_of"] >= OOS_START)]
    print("dev OOS rows", len(dd), "months", dd["as_of"].nunique(), "stocks", dd["ticker"].nunique())
    print("stocks per month by type (median):")
    print(dd.groupby(["as_of", "arch"]).size().groupby("arch").median().to_string())
    out = {}
    for h in ("3m", "1m", "12m"):
        ics, summ, IC, T = ladder_table(dd, h)
        print(f"\n=== IC {h} (dev sample, OOS 2017+) ===")
        print(IC.round(3).to_string())
        print("t:")
        print(T.round(1).to_string())
        IC.to_csv(RES / f"dev_ic_{h}.csv")
        T.to_csv(RES / f"dev_t_{h}.csv")
        out[h] = (ics, summ)
    ics, summ = out["3m"]
    for a, b in (("L1", "L0"), ("L2", "L1"), ("L3t", "L3p"), ("L4t", "L4p"), ("L5", "L1")):
        it = interaction(ics, a, b)
        print(f"\n--- interaction {a} − {b} (3m IC) ---")
        print(it.round(3).to_string())
        it.to_csv(RES / f"dev_interaction_{a}_vs_{b}.csv")
    sel = select(summ)
    print("\nselection:")
    print(pd.DataFrame(sel).T.to_string())
    if set(samples) >= {"old", "dev_new"}:
        (RES / "selection_dev.yaml").write_text(yaml.safe_dump(sel, allow_unicode=True, sort_keys=False))
    # portfolios for each model (dev OOS)
    rows = []
    for m in LADDER:
        G, Nt, Tv = E.tranche_ls(dd, m)
        for k in L.TYPES + ["ALL"]:
            pg, pn = E.perf(G[k]), E.perf(Nt[k])
            rows.append({"model": m, "arch": k, "gross_ann": pg["ann"], "net_ann": pn["ann"], "net_sharpe": pn["sharpe"], "net_t": pn["t"],
                         "turnover": Tv[k].mean() if k != "ALL" else Tv.mean().mean()})
    pf = pd.DataFrame(rows)
    pf.to_csv(RES / "dev_portfolios.csv", index=False)
    print("\nnet annualised L/S return (tercile, 3m tranches):")
    print(pf.pivot(index="arch", columns="model", values="net_ann")[LADDER].round(3).to_string())
    print("net Sharpe:")
    print(pf.pivot(index="arch", columns="model", values="net_sharpe")[LADDER].round(2).to_string())


if __name__ == "__main__":
    main(tuple(sys.argv[1:]) or ("old", "dev_new", "holdout"))
