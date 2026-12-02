"""q0.2 holdout evaluation — run ONCE, after the selection is frozen (quant/spec_q0_2.yaml, verdict C1–C5).

quant/run.sh -m quant.run_holdout2 freeze     # results/q02_selection_dev.yaml -> results/q02_selection_frozen.yaml (timestamped)
quant/run.sh -m quant.run_holdout2            # frozen per-type models on the holdout sample

Model parameters were estimated on the development sample only, walk-forward; risk matching and ranks of returns are computed
inside the holdout sample. Types that did not pass the development gate are reported descriptively and are outside the
multiple-testing family.
"""
from __future__ import annotations

import sys
from datetime import datetime

import numpy as np
import pandas as pd
import yaml

from . import evalq as E
from . import lab as L
from . import q2 as Q
from .run_dev2 import DEV, LADDER, OOS_START, RES, alpha_beta, eval_frame, ladder_table, scored

FROZEN = RES / "q02_selection_frozen.yaml"
USED = RES / "HOLDOUT_USED"
HALVES = (("2017-01-31", "2020-12-31"), ("2021-01-31", "2025-12-31"))
K_HOLD = 12


def freeze():
    if FROZEN.exists():
        print("already frozen:\n" + FROZEN.read_text())
        return
    sel = yaml.safe_load((RES / "q02_selection_dev.yaml").read_text())
    out = {"spec": "q0.2", "frozen_at": datetime.now().isoformat(timespec="seconds"),
           "models": {k: v["chosen"] for k, v in sel.items()},
           "tested_on_holdout": [k for k, v in sel.items() if v["tested_on_holdout"]], "detail": sel}
    FROZEN.write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False))
    print(FROZEN.read_text())


def frozen() -> dict:
    return yaml.safe_load(FROZEN.read_text())


def q_score(d: pd.DataFrame, models: dict, suffix="n") -> pd.Series:
    """Composite: for every stock, the (neutralised) score of the model frozen for its type."""
    q = pd.Series(np.nan, index=d.index)
    for k, m in models.items():
        mask = d["arch"] == k
        q[mask] = d.loc[mask, m + suffix]
    return q


def verdict(hh: pd.DataFrame, tested: list, n_all: pd.Series, col="Q") -> pd.DataFrame:
    h = "12mN"
    ict = E.ic_table(hh, col, h)
    summ = E.ic_summary(ict, h)
    reg = E.regimes(sorted(hh["as_of"].unique()))
    G, Nt, Tv = E.tranche_ls(hh, col, K=K_HOLD)
    _, Ntl, _ = E.tranche_ls(hh, col, K=K_HOLD, long_only=True)
    rows = {}
    for k in L.TYPES:
        if k not in summ.index:
            continue
        s = ict[ict["arch"] == k].set_index("as_of")["ic"]
        r = {"IC_12mN": summ.loc[k, "IC"], "t": summ.loc[k, "t"], "months": summ.loc[k, "months"], "n_med": summ.loc[k, "n_med"]}
        r["p"] = E.p_one_sided(r["t"], r["months"])
        for i, (a, b) in enumerate(HALVES, 1):
            r[f"IC_h{i}"] = s[(s.index >= a) & (s.index <= b)].mean()
        up = reg["rate_up"].reindex(s.index).astype(bool)
        r["IC_rate_up"], r["IC_rate_dn"] = s[up].mean(), s[~up].mean()
        hv = reg["high_vix"].reindex(s.index).astype(bool)
        r["IC_vix_hi"], r["IC_vix_lo"] = s[hv].mean(), s[~hv].mean()
        yrs = s.groupby(s.index.str[:4]).mean()
        r["pos_years"], r["years"] = int((yrs > 0).sum()), len(yrs)
        pn, pg, pl = E.perf(Nt[k]), E.perf(G[k]), E.perf(Ntl[k])
        r.update({"ls_gross_ann": pg["ann"], "ls_net_ann": pn["ann"], "ls_net_sharpe": pn["sharpe"], "ls_net_t": pn["t"],
                  "long_only_excess_net_ann": pl["ann"], "long_only_t": pl["t"], "turnover_m": Tv[k].mean(),
                  "ls_beta_spy": alpha_beta(Nt[k])["beta"]})
        rows[k] = r
    v = pd.DataFrame(rows).T.astype(float)
    v["tested"] = [k in tested for k in v.index]
    ok = E.bh({k: v.loc[k, "p"] for k in v.index if v.loc[k, "tested"]}, 0.10)
    v["BH"] = pd.Series(ok).reindex(v.index).fillna(False).astype(bool)
    v["C1"] = (v["IC_12mN"] > 0) & (v["t"] >= 2) & v["BH"]
    v["C2"] = v["ls_net_ann"] > 0
    v["C3"] = (v["IC_h1"] > 0) & (v["IC_h2"] > 0) & (v["IC_rate_up"] > 0) & (v["IC_rate_dn"] > 0)
    v["C4"] = v["pos_years"] >= np.ceil(v["years"] * 6 / 9)
    v["n_all_med"] = n_all.reindex(v.index)
    v["C5"] = v["n_all_med"] >= 30
    lvl = []
    for k in v.index:
        r = v.loc[k]
        if not r["tested"]:
            lvl.append("not tested (no model)")
        elif r["C1"] and r["C2"] and r["C3"] and r["C4"]:
            lvl.append("pass")
        elif r["IC_12mN"] > 0 and r["t"] >= 1.5:
            lvl.append("conditional")
        else:
            lvl.append("fail")
    v["level"] = lvl
    return v


def overall(hh: pd.DataFrame, tested: list, col="Q") -> dict:
    """Pooled over the tested types: IC and the type-neutral long-short portfolio."""
    sub = hh[hh["arch"].isin(tested)]
    out = {}
    for h in ("12mN", "6mN", "3mN", "12m"):
        ict = E.ic_table(sub, col, h)
        s = E.overall_series(ict)
        mu, t, n = E.nw(s.values, E.NW_LAG[h])
        yrs = s.groupby(s.index.str[:4]).mean()
        out[f"IC_{h}"], out[f"t_{h}"] = mu, t
        if h == "12mN":
            out["months"], out["pos_years"], out["years"] = n, int((yrs > 0).sum()), len(yrs)
            for i, (a, b) in enumerate(HALVES, 1):
                out[f"IC_h{i}"] = s[(s.index >= a) & (s.index <= b)].mean()
    # portfolios are formed on the full frame (a stock keeps earning its return after it changes type), then the tested
    # types are combined with stock-count weights  [DEVIATIONS #9: the first version subset the rows first, which zeroed
    # the return of a held stock once it left the type]
    G, Nt, Tv = E.tranche_ls(hh, col, K=K_HOLD)
    _, Ntl, _ = E.tranche_ls(hh, col, K=K_HOLD, long_only=True)
    cnt = hh[hh[col].notna()].groupby(["as_of", "arch"]).size().unstack().reindex(index=Nt.index, columns=tested)

    def comb(X):
        w = cnt.where(X[tested].notna())
        return (X[tested] * w).sum(axis=1) / w.sum(axis=1)

    g_all, n_all_, l_all = comb(G), comb(Nt), comb(Ntl)
    Nt, G = Nt.assign(TESTED=n_all_), G.assign(TESTED=g_all)
    pg, pn, pl = E.perf(g_all), E.perf(n_all_), E.perf(l_all)
    ab = alpha_beta(n_all_)
    out.update({"ls_gross_ann": pg["ann"], "ls_net_ann": pn["ann"], "ls_net_sharpe": pn["sharpe"], "ls_net_t": pn["t"], "ls_maxdd": pn["maxdd"],
                "ls_beta_spy": ab["beta"], "ls_alpha_ann": ab["alpha_ann"], "ls_alpha_t": ab["alpha_t"],
                "long_only_excess_net_ann": pl["ann"], "long_only_t": pl["t"], "turnover_m": float(Tv[tested].mean().mean()),
                "deflated_sharpe_prob": E.deflated_sharpe(n_all_, n_trials=len(LADDER))})
    return out, Nt, G


def main():
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 60)
    fz = frozen()
    models, tested = fz["models"], fz["tested_on_holdout"]
    if USED.exists():
        print("NOTE: the holdout was already evaluated on", USED.read_text().strip(), "— this is a re-run of the same frozen spec.")
    else:
        USED.write_text(datetime.now().isoformat(timespec="seconds") + " q0.2\n")
    d = scored()
    n_all = d[d["as_of"] >= OOS_START].groupby(["as_of", "arch"]).size().groupby("arch").median()
    cols = ["IC_12mN", "t", "p", "tested", "BH", "n_med", "IC_h1", "IC_h2", "IC_rate_up", "IC_rate_dn", "pos_years", "ls_net_ann",
            "ls_net_sharpe", "ls_beta_spy", "long_only_excess_net_ann", "C1", "C2", "C3", "C4", "C5", "level"]
    frames = {}
    for name, samples in (("holdout", ("holdout",)), ("dev", DEV), ("old", ("old",)), ("dev_new", ("dev_new",))):
        hh = eval_frame(d, samples)
        hh["Q"] = q_score(hh, models)
        frames[name] = hh
        v = verdict(hh, tested, n_all)
        v.to_csv(RES / f"q02_verdict_{name}.csv")
        print(f"\n===== {name}: frozen per-type models (q0.2), OOS 2017+ =====")
        print(v[cols].to_string(float_format=lambda x: f"{x:.3f}"))
        if tested:
            o, Nt, G = overall(hh, tested)
            pd.Series(o).to_csv(RES / f"q02_overall_{name}.csv")
            print("  tested types pooled:", {k: round(float(x), 3) for k, x in o.items()})
            if name == "holdout":
                Nt.to_csv(RES / "q02_holdout_ls_net_monthly.csv")
                G.to_csv(RES / "q02_holdout_ls_gross_monthly.csv")
        for h in ("6mN", "3mN", "12m"):
            s = E.ic_summary(E.ic_table(hh, "Q", h), h)[["IC", "t"]]
            s.to_csv(RES / f"q02_verdict_{name}_ic_{h}.csv")
            print(f"  IC {h}:", "  ".join(f"{L.SHORT.get(k, k)} {s.loc[k, 'IC']:.3f}({s.loc[k, 't']:.1f})" for k in s.index))
    # whole ladder on the holdout — transparency only (not used for selection)
    hh = frames["holdout"]
    ncols = [m + "n" for m in LADDER]
    ics, summ, IC, T = ladder_table(hh, "12mN", ncols)
    IC.to_csv(RES / "q02_holdout_ladder_ic_12mN.csv")
    T.to_csv(RES / "q02_holdout_ladder_t_12mN.csv")
    print("\nholdout, whole ladder (12m risk-matched IC) — transparency only")
    print(IC.round(3).to_string())
    print(T.round(1).to_string())


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "freeze":
        freeze()
    else:
        main()
