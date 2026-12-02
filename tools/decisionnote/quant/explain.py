"""What drives each type's score: ridge coefficients at the last refit, and score-vs-signal rank correlations by type.

python3 -m quant.explain            # writes results/explain_*.csv (development sample only)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import yaml

from . import evalq as E
from . import lab as L
from . import models as M
from . import universe as U
from .run_dev import DEV, OOS_START, RES, scored


def ridge_coefs(d: pd.DataFrame) -> pd.DataFrame:
    """Pooled coefficient and pooled + type deviation, last refit (trained on dev rows up to 2024-09)."""
    dev = d["sample"].isin(DEV)
    _, coefs = M.walk_forward(d, dev, which=("L3p", "L3t"), keep_coefs=True)
    last_t = [c for c in coefs if c[0] == "L3t"][-1]
    last_p = [c for c in coefs if c[0] == "L3p"][-1]
    J = len(M.SIGS)
    b = last_t[2]
    out = pd.DataFrame({"pooled_only": last_p[2], "base": b[:J]}, index=M.SIGS)
    for i, t in enumerate(L.TYPES):
        out[L.SHORT[t]] = b[:J] + b[J * (i + 1): J * (i + 2)]
    out.insert(0, "family", [L.FAM_OF[s] for s in M.SIGS])
    return out


def score_signal_corr(dd: pd.DataFrame, col: str) -> pd.DataFrame:
    """Average within-(month, type) Spearman correlation between the score and each signed signal rank."""
    rows = {}
    for t in L.TYPES:
        sub = dd[dd["arch"] == t]
        r = {}
        for s in M.SIGS:
            cs = []
            for _, g in sub.groupby("as_of"):
                g = g[[col, "z_" + s]].dropna()
                if len(g) >= 10:
                    cs.append(E._spearman(g[col].values, g["z_" + s].values))
            r[s] = np.mean(cs) if cs else np.nan
        rows[L.SHORT[t]] = r
    out = pd.DataFrame(rows)
    out.insert(0, "family", [L.FAM_OF[s] for s in out.index])
    return out


def signal_ic(dd: pd.DataFrame, h="3m") -> pd.DataFrame:
    """Single-signal within-type IC (descriptive; development sample)."""
    rows = {}
    for s in M.SIGS:
        summ = E.ic_summary(E.ic_table(dd, "z_" + s, h), h)
        rows[s] = {**{L.SHORT.get(k, k): summ.loc[k, "IC"] for k in summ.index}, **{L.SHORT.get(k, k) + "_t": summ.loc[k, "t"] for k in summ.index}}
    out = pd.DataFrame(rows).T
    out.insert(0, "family", [L.FAM_OF[s] for s in out.index])
    return out


def main():
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 100)
    d = scored()
    dd = d[d["sample"].isin(DEV) & (d["as_of"] >= OOS_START)]
    rc = ridge_coefs(d)
    rc.to_csv(RES / "explain_ridge_coefs.csv")
    print("ridge coefficients (x1000), last refit")
    print((rc.drop(columns="family") * 1000).round(1).assign(family=rc["family"]).to_string())
    sic = signal_ic(d[d["sample"].isin(DEV)])
    sic.to_csv(RES / "explain_signal_ic_dev_full.csv")
    cols = [L.SHORT[t] for t in L.TYPES] + ["ALL"]
    print("\nsingle-signal IC 3m x100 (dev sample, 2014-2025)")
    print((sic[cols] * 100).round(1).assign(family=sic["family"]).to_string())
    for col in ("L3t", "L4t", "L5"):
        sc = score_signal_corr(dd, col)
        sc.to_csv(RES / f"explain_corr_{col}.csv")
    sel = RES / "selection_dev.yaml"
    if sel.exists():
        print(yaml.safe_load(sel.read_text()))


if __name__ == "__main__":
    main()
