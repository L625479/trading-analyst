"""q0.2 — what drives the scores (descriptive; nothing here was used for selection).

quant/run.sh -m quant.explain2     # writes results/q02_playbook_weights.csv, q02_signal_ic_<sample>.csv, q02_family_ic_<sample>.csv
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import evalq as E
from . import lab as L
from . import q2 as Q
from .run_dev2 import DEV, RES, eval_frame, scored
from .run_holdout2 import USED


def playbook_table() -> pd.DataFrame:
    W = Q.playbook_weights()
    t = pd.DataFrame(W).reindex(Q.SIGS).fillna(0.0)
    t = t / t.sum()
    t.columns = [L.SHORT[c] for c in t.columns]
    t.insert(0, "family", [L.FAM_OF[s] for s in t.index])
    return t


def ic_by_type(f: pd.DataFrame, cols, h="12mN") -> pd.DataFrame:
    rows = {}
    for c in cols:
        s = E.ic_summary(E.ic_table(f, c, h), h)
        rows[c] = {**{L.SHORT.get(k, k): s.loc[k, "IC"] for k in s.index}, **{L.SHORT.get(k, k) + "_t": s.loc[k, "t"] for k in s.index}}
    return pd.DataFrame(rows).T


def main():
    pd.set_option("display.width", 260)
    pd.set_option("display.max_rows", 100)
    pw = playbook_table()
    pw.to_csv(RES / "q02_playbook_weights.csv")
    print("M2 playbook weights (%):")
    print((pw.set_index("family", append=True) * 100).round(1).to_string())
    d = scored()
    groups = [("dev", DEV)] + ([("holdout", ("holdout",))] if USED.exists() else [])
    cols = [L.SHORT[t] for t in L.TYPES] + ["ALL"]
    for name, samples in groups:
        f = eval_frame(d, samples, [], oos=False)
        sig = ic_by_type(f, ["z_" + s for s in Q.SIGS])
        sig.index = [i[2:] for i in sig.index]
        sig.insert(0, "family", [L.FAM_OF[s] for s in sig.index])
        sig.to_csv(RES / f"q02_signal_ic_{name}.csv")
        fam = ic_by_type(f, ["fz_" + x for x in Q.FAMS])
        fam.to_csv(RES / f"q02_family_ic_{name}.csv")
        print(f"\n{name}: family IC x100 vs risk-matched 12m return, 2014-2025 (descriptive)")
        print((fam[cols] * 100).round(1).to_string())
        print("t:")
        print(fam[[c + "_t" for c in cols]].round(1).to_string())
        print(f"\n{name}: single-signal IC x100 (descriptive)")
        print((sig[cols] * 100).round(1).assign(family=sig["family"]).to_string())


if __name__ == "__main__":
    main()
