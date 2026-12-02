"""Grid search over the phase model's parameters with in-sample / out-of-sample splits.

Split A: fit 1950-1989, test 1990-2026-11.   Split B (reverse): fit 1990-2026, test 1950-1989.
Selection rule (stated before looking at OOS): among parameter sets whose in-sample max drawdown is
no worse than 60% of buy-and-hold's, pick the highest in-sample CAGR. To reduce overfitting we also
report a "plateau" choice: the most common value of each parameter among the top 5% of sets.

Writes ../output/grid_results.csv
"""
from __future__ import annotations

import itertools
import sys

import numpy as np
import pandas as pd

from bt import ROOT, load_panel, metrics, run
from model import Params, classify

GRID = {
    "w_late": [0.6, 0.8, 1.0],
    "w_correction": [0.6, 0.8, 1.0],
    "w_correction_hival": [0.2, 0.4, 0.6],
    "w_bear": [0.0, 0.2, 0.4],
    "val_hi": [0.80, 0.90],
    "pressure_k": [2, 3],
    "trend_buffer": [0.0, 0.02],
    "val_col": ["cape_pct", "cape_pct_30y", "ecy_pct", "buffett_pct"],
    "capit_dd": [-1.0, -0.30],
}
# structural choices fixed from the ablation study (see report section 4)
BASE = dict(econ_unrate_th=0.1, econ_claims=False, econ_sahm=False, stress_nfci=False, stress_baa=True, baa_widen=1.5)
SPLITS = {"A_IS": ("1950", "1989"), "A_OOS": ("1990", "2026"), "FULL": ("1950", "2026")}


def main():
    p = load_panel()
    keys = list(GRID)
    rows = []
    combos = list(itertools.product(*GRID.values()))
    for i, vals in enumerate(combos):
        prm = Params(**{**BASE, **dict(zip(keys, vals))})
        f = classify(p, prm)
        bt = run(p, f["exposure"])
        row = dict(zip(keys, vals))
        for name, (a, b) in SPLITS.items():
            m = metrics(bt, a, b)
            for k in ["CAGR", "MaxDD", "Sharpe", "Turnover/yr", "AvgExp", "UpCapture"]:
                row[f"{name}_{k}"] = m[k]
        rows.append(row)
        if i % 500 == 0:
            print(i, len(combos), file=sys.stderr)
    df = pd.DataFrame(rows)
    bh = run(p, pd.Series(1.0, index=p.index))
    for name, (a, b) in SPLITS.items():
        m = metrics(bh, a, b)
        df.attrs[name] = m
        print(name, "BH", {k: round(v, 4) for k, v in m.items()})
    df.to_csv(ROOT / "output" / "grid_results.csv", index=False, float_format="%.5g")


if __name__ == "__main__":
    main()
