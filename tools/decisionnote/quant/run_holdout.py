"""Holdout evaluation — run ONCE, after the selection is frozen.

python3 -m quant.run_holdout freeze     # copy results/selection_dev.yaml -> results/selection_frozen.yaml (timestamped)
python3 -m quant.run_holdout            # evaluate the frozen per-type models on the holdout sample (C1–C5, BH, portfolios)

The frozen composite score Q uses, for every stock, the model chosen for its type. Model parameters were estimated on the
development sample only, walk-forward, so holdout predictions are out-of-sample in stock and in time.
"""
from __future__ import annotations

import sys
from datetime import datetime

import numpy as np
import pandas as pd
import yaml

from . import evalq as E
from . import lab as L
from . import universe as U
from .run_dev import LADDER, OOS_START, RES, ladder_table, scored

FROZEN = RES / "selection_frozen.yaml"
USED = RES / "HOLDOUT_USED"
HALVES = (("2017-01-31", "2020-12-31"), ("2021-01-31", "2025-12-31"))


def freeze():
    if FROZEN.exists():
        print("already frozen:", FROZEN.read_text()[:200])
        return
    sel = yaml.safe_load((RES / "selection_dev.yaml").read_text())
    out = {"frozen_at": datetime.now().isoformat(timespec="seconds"), "models": {k: v["chosen"] for k, v in sel.items()}, "detail": sel}
    FROZEN.write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False))
    print(FROZEN.read_text())


def q_score(d: pd.DataFrame, models: dict) -> pd.Series:
    q = pd.Series(np.nan, index=d.index)
    for k, m in models.items():
        mask = d["arch"] == k
        q[mask] = d.loc[mask, m]
    return q


def verdict(hh: pd.DataFrame, col="Q", n_all: pd.Series | None = None) -> pd.DataFrame:
    """C1–C5 per type on the rows given."""
    ict = E.ic_table(hh, col, "3m")
    summ = E.ic_summary(ict, "3m")
    reg = E.regimes(sorted(hh["as_of"].unique()))
    G, Nt, Tv = E.tranche_ls(hh, col)
    Gl, Ntl, _ = E.tranche_ls(hh, col, long_only=True)
    rows = {}
    for k in L.TYPES + ["ALL"]:
        if k not in summ.index:
            continue
        s = E.overall_series(ict) if k == "ALL" else ict[ict["arch"] == k].set_index("as_of")["ic"]
        r = {"IC_3m": summ.loc[k, "IC"], "t": summ.loc[k, "t"], "months": summ.loc[k, "months"], "n_med": summ.loc[k, "n_med"]}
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
                  "long_only_excess_net_ann": pl["ann"], "long_only_t": pl["t"],
                  "turnover_m": Tv[k].mean() if k != "ALL" else Tv.mean().mean()})
        rows[k] = r
    v = pd.DataFrame(rows).T.astype(float)
    ok = E.bh({k: v.loc[k, "p"] for k in v.index if k != "ALL"}, 0.10)
    v["BH"] = pd.Series(ok).reindex(v.index).fillna(False).astype(bool)
    v["C1"] = (v["IC_3m"] > 0) & (v["t"] >= 2) & v["BH"]
    v["C2"] = v["ls_net_ann"] > 0
    v["C3"] = (v["IC_h1"] > 0) & (v["IC_h2"] > 0) & (v["IC_rate_up"] > 0) & (v["IC_rate_dn"] > 0)
    v["C4"] = v["pos_years"] >= np.ceil(v["years"].astype(float) * 6 / 9)
    if n_all is not None:
        v["n_all_med"] = n_all
        v["C5"] = v["n_all_med"] >= 30
    lvl = []
    for k in v.index:
        r = v.loc[k]
        if k == "ALL":
            lvl.append("")
        elif r["C1"] and r["C2"] and r["C3"] and r["C4"]:
            lvl.append("pass")
        elif r["IC_3m"] > 0 and r["t"] >= 1.5:
            lvl.append("conditional")
        else:
            lvl.append("fail")
    v["level"] = lvl
    return v


def main():
    pd.set_option("display.width", 280)
    pd.set_option("display.max_columns", 60)
    fz = yaml.safe_load(FROZEN.read_text())
    models = fz["models"]
    if USED.exists():
        print("NOTE: the holdout was already evaluated on", USED.read_text().strip(), "— this is a re-run of the same frozen spec.")
    else:
        USED.write_text(datetime.now().isoformat(timespec="seconds"))
    d = scored()
    d["Q"] = q_score(d, models)
    n_all = d[d["as_of"] >= OOS_START].groupby(["as_of", "arch"]).size().groupby("arch").median()
    for name, mask in (("holdout", d["sample"] == "holdout"), ("dev", d["sample"].isin(("old", "dev_new"))),
                       ("old", d["sample"] == "old"), ("dev_new", d["sample"] == "dev_new")):
        hh = d[mask & (d["as_of"] >= OOS_START)]
        v = verdict(hh, "Q", n_all)
        v.to_csv(RES / f"verdict_{name}.csv")
        print(f"\n===== {name}: frozen per-type models, OOS 2017+ =====")
        cols = ["IC_3m", "t", "p", "BH", "n_med", "IC_h1", "IC_h2", "IC_rate_up", "IC_rate_dn", "pos_years", "ls_net_ann", "ls_net_sharpe",
                "long_only_excess_net_ann", "C1", "C2", "C3", "C4", "level"]
        print(v[cols].to_string(float_format=lambda x: f"{x:.3f}"))
        for h in ("1m", "12m"):
            s = E.ic_summary(E.ic_table(hh, "Q", h), h)[["IC", "t"]]
            s.to_csv(RES / f"verdict_{name}_ic_{h}.csv")
            print(f"  IC {h}:", "  ".join(f"{L.SHORT.get(k, k)} {s.loc[k, 'IC']:.3f}({s.loc[k, 't']:.1f})" for k in s.index))
    # full ladder on the holdout — reported for transparency only (not used for selection)
    hh = d[(d["sample"] == "holdout") & (d["as_of"] >= OOS_START)]
    ics, summ, IC, T = ladder_table(hh, "3m")
    IC.to_csv(RES / "holdout_ladder_ic_3m.csv")
    T.to_csv(RES / "holdout_ladder_t_3m.csv")
    print("\nholdout, whole ladder (IC 3m) — transparency only")
    print(IC.round(3).to_string())
    print(T.round(1).to_string())
    # overall strategy and deflated Sharpe
    G, Nt, _ = E.tranche_ls(hh, "Q")
    p = E.perf(Nt["ALL"])
    dsr = E.deflated_sharpe(Nt["ALL"], n_trials=len(LADDER))
    print("\noverall type-neutral L/S net:", {k: round(v, 3) for k, v in p.items()}, "DSR", round(dsr, 3))
    Nt.to_csv(RES / "holdout_ls_net_monthly.csv")
    G.to_csv(RES / "holdout_ls_gross_monthly.csv")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "freeze":
        freeze()
    else:
        main()
