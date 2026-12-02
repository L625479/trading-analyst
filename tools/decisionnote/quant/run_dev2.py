"""q0.2 development-sample experiments (quant/spec_q0_2.yaml). Never evaluates holdout returns.

quant/run.sh -m quant.run_dev2        # ladder M0–M6 on old + dev_new; writes results/q02_dev_*.csv and q02_selection_dev.yaml
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import yaml

from qmodel import pit
from . import evalq as E
from . import lab as L
from . import q2 as Q
from . import universe as U
from .run_dev import interaction

RES = U.HERE / "results"
RES.mkdir(exist_ok=True)
OOS_START = "2017-01-31"
DEV = ("old", "dev_new")
LADDER = Q.LADDER
SMALL = ["P1_early", "P8_mature_value"]


def scored(refresh=False) -> pd.DataFrame:
    """Prepared panel (all samples; features only) + raw M0..M6 scores. Training target = development rows only."""
    p, pl = U.DATA / "scores2.pkl", U.DATA / "scores2_icw_log.pkl"
    if p.exists() and pl.exists() and not refresh:
        return pd.read_pickle(p)
    d = L.prepared()
    dev = d["sample"].isin(DEV)
    dv = Q.add_controls(d[dev])
    d["yN12_dev"] = Q.neutral(dv, "ret_12m", scale=L.SQ12).reindex(d.index)
    d, log = Q.all_scores(d, dev)
    d.to_pickle(p)
    log.to_pickle(pl)
    return d


def eval_frame(d: pd.DataFrame, samples, models=LADDER, oos=True) -> pd.DataFrame:
    """Rows of `samples`, with controls, risk-matched targets and neutralised scores all computed inside that sample.
    oos=True keeps the out-of-sample window only (2017-01 onwards)."""
    sub = Q.add_controls(d[d["sample"].isin(samples)])
    sub = Q.add_targets(sub)
    sub = Q.neutral_scores(sub, models)
    return sub[sub["as_of"] >= OOS_START].copy() if oos else sub.copy()


def ladder_table(dd, h, models):
    ics = {m: E.ic_table(dd, m, h) for m in models}
    summ = {m: E.ic_summary(ics[m], h) for m in models}
    return ics, summ, pd.DataFrame({m: summ[m]["IC"] for m in models}), pd.DataFrame({m: summ[m]["t"] for m in models})


def select(summ, n_all: pd.Series) -> dict:
    """Spec selection: lowest rung within 1 s.e. of the best; gate IC > 0 and t >= 1.5; small types never enter the test."""
    out = {}
    for k in L.TYPES:
        cand = {m: (summ[m + "n"].loc[k, "IC"], summ[m + "n"].loc[k, "t"]) for m in LADDER
                if k in summ[m + "n"].index and not np.isnan(summ[m + "n"].loc[k, "IC"])}
        if not cand:
            continue
        best = max(cand, key=lambda m: cand[m][0])
        ic, t = cand[best]
        se = abs(ic / t) if t and not np.isnan(t) and t != 0 else 0.0
        chosen = next(m for m in LADDER if m in cand and cand[m][0] >= ic - se)
        cic, ct = cand[chosen]
        small = float(n_all.get(k, 0)) < 30
        gate = bool(cic > 0 and ct >= 1.5)
        out[k] = {"best": best, "best_ic": round(float(ic), 4), "se": round(float(se), 4), "chosen": chosen,
                  "chosen_ic": round(float(cic), 4), "chosen_t": round(float(ct), 2), "n_all_median": float(n_all.get(k, 0)),
                  "gate_passed": gate, "tested_on_holdout": bool(gate and not small)}
    return out


def market_fwd() -> pd.Series:
    """SPY return over the month after each month-end (same convention as ret_1m)."""
    px = pit.prices("SPY")["Close"].resample("ME").last()
    r = px.shift(-1) / px - 1
    r.index = r.index.strftime("%Y-%m-%d")
    return r


def alpha_beta(r: pd.Series) -> dict:
    r = r.dropna()
    m = market_fwd().reindex(r.index)
    ok = m.notna()
    r, m = r[ok], m[ok]
    if len(r) < 24:
        return {"beta": np.nan, "alpha_ann": np.nan, "alpha_t": np.nan}
    X = np.column_stack([np.ones(len(r)), m.values])
    b, *_ = np.linalg.lstsq(X, r.values, rcond=None)
    e = r.values - X @ b
    _, t, _ = E.nw(e + b[0], 1)
    return {"beta": float(b[1]), "alpha_ann": float(b[0] * 12), "alpha_t": float(t)}


def portfolios(dd, cols, K=12) -> pd.DataFrame:
    rows = []
    for c in cols:
        G, Nt, Tv = E.tranche_ls(dd, c, K=K)
        for k in L.TYPES + ["ALL"]:
            pg, pn = E.perf(G[k]), E.perf(Nt[k])
            ab = alpha_beta(Nt[k])
            rows.append({"model": c, "arch": k, "gross_ann": pg["ann"], "net_ann": pn["ann"], "net_sharpe": pn["sharpe"], "net_t": pn["t"],
                         "maxdd": pn.get("maxdd"), "beta_spy": ab["beta"], "alpha_ann": ab["alpha_ann"], "alpha_t": ab["alpha_t"],
                         "turnover_m": Tv[k].mean() if k != "ALL" else Tv.mean().mean()})
    return pd.DataFrame(rows)


def main():
    pd.set_option("display.width", 260)
    d = scored()
    dd = eval_frame(d, DEV)
    n_all = d[d["as_of"] >= OOS_START].groupby(["as_of", "arch"]).size().groupby("arch").median()
    print("dev OOS rows", len(dd), "months", dd["as_of"].nunique(), "stocks", dd["ticker"].nunique())
    cols = [m + "n" for m in LADDER]
    out = {}
    for h in ("12mN", "6mN", "3mN", "12m"):
        ics, summ, IC, T = ladder_table(dd, h, cols)
        tag = "risk-matched" if h.endswith("N") else "RAW return (transparency)"
        print(f"\n=== IC {h} — neutral scores vs {tag} (dev, OOS 2017+) ===")
        print(IC.round(3).to_string())
        print("t:")
        print(T.round(1).to_string())
        IC.to_csv(RES / f"q02_dev_ic_{h}.csv")
        T.to_csv(RES / f"q02_dev_t_{h}.csv")
        out[h] = (ics, summ)
    ics, summ = out["12mN"]
    py = pd.DataFrame({m: summ[m]["pos_y"] for m in cols})
    print("\npositive calendar years (of", int(summ[cols[0]]["years"].max()), "):")
    print(py.to_string())
    py.to_csv(RES / "q02_dev_pos_years_12mN.csv")
    yr = pd.DataFrame({m: E.overall_series(ics[m]).groupby(lambda x: x[:4]).mean() for m in cols})
    print("\nALL: yearly IC x100")
    print((yr * 100).round(1).T.to_string())
    yr.to_csv(RES / "q02_dev_yearly_ic_ALL.csv")
    for a, b in (("M1", "M0"), ("M2", "M1"), ("M3t", "M3p"), ("M4t", "M4p"), ("M5t", "M5p")):
        it = interaction(ics, a + "n", b + "n", "12mN")
        print(f"\n--- interaction {a} − {b} (12m risk-matched IC) ---")
        print(it.round(3).to_string())
        it.to_csv(RES / f"q02_dev_interaction_{a}_vs_{b}.csv")
    sel = select(summ, n_all)
    print("\nselection:")
    print(pd.DataFrame(sel).T.to_string())
    (RES / "q02_selection_dev.yaml").write_text(yaml.safe_dump(sel, allow_unicode=True, sort_keys=False))
    pf = portfolios(dd, cols)
    pf.to_csv(RES / "q02_dev_portfolios.csv", index=False)
    for v, nd in (("net_ann", 3), ("net_sharpe", 2), ("beta_spy", 2), ("alpha_ann", 3)):
        print(f"\nL/S tercile within type, 12 monthly tranches — {v}:")
        print(pf.pivot(index="arch", columns="model", values=v)[cols].round(nd).to_string())
    log = pd.read_pickle(U.DATA / "scores2_icw_log.pkl")
    log.to_csv(RES / "q02_icw_weights.csv", index=False)
    fin = log[log["refit"] == "final"]
    w = fin.pivot(index="signal", columns="type", values="weight").reindex(Q.SIGS)[["POOLED"] + L.TYPES]
    w.columns = ["POOLED"] + [L.SHORT[t] for t in L.TYPES]
    w.insert(0, "family", [L.FAM_OF[s] for s in w.index])
    print("\nICW weights (%), fitted on all development data (for description; not used in any OOS score):")
    print((w.set_index("family", append=True) * 100).round(1).to_string())


if __name__ == "__main__":
    main()
