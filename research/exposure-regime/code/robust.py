"""Robustness sweeps around the chosen structure: is the result a plateau or a lucky peak?

For each sweep we report CAGR / MaxDD in 1950-1989 (fit) and 1990-2026 (out-of-sample).
Writes ../output/sweep_*.csv
"""
from __future__ import annotations

import itertools

import pandas as pd

from bt import ROOT, load_panel, metrics, run
from model import Params, classify

FINAL = dict(
    w_expansion=1.0, w_late=0.8, econ_unrate_th=0.1, w_correction=1.0, w_correction_hival=0.3, w_bear=0.0, w_recovery=1.0,
    val_col="cape_pct", val_hi=0.90, pressure_k=2,
    econ_unrate_ma=True, econ_claims=False, econ_sahm=False,
    stress_nfci=False, stress_baa=True, baa_widen=1.5,
)
PERIODS = {"IS": ("1950", "1989"), "OOS": ("1990", "2026"), "LONG": ("1928", "2026")}


def evaluate(p, **over):
    prm = Params(**{**FINAL, **over})
    bt = run(p, classify(p, prm)["exposure"])
    row = dict(over)
    for k, (a, b) in PERIODS.items():
        m = metrics(bt, a, b)
        row[f"{k}_CAGR"] = round(m["CAGR"] * 100, 2)
        row[f"{k}_MaxDD"] = round(m["MaxDD"] * 100, 1)
        row[f"{k}_Sharpe"] = round(m["Sharpe"], 3)
    return row


def sweep(p, name, grid):
    rows = [evaluate(p, **dict(zip(grid, v))) for v in itertools.product(*grid.values())]
    df = pd.DataFrame(rows)
    df.to_csv(ROOT / "output" / f"sweep_{name}.csv", index=False)
    return df


def main():
    p = load_panel()
    pd.set_option("display.width", 250)
    s1 = sweep(p, "valuation", {"val_col": ["cape_pct", "cape_pct_30y", "ecy_pct", "buffett_pct"],
                                "val_hi": [0.75, 0.80, 0.85, 0.90, 0.95],
                                "w_correction_hival": [0.0, 0.3, 0.6, 1.0]})
    print(s1.to_string())
    s2 = sweep(p, "late", {"w_late": [0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "pressure_k": [1, 2, 3]})
    print(s2.to_string())
    s3 = sweep(p, "bear", {"w_bear": [0.0, 0.1, 0.2, 0.3, 0.5], "w_correction": [0.7, 0.85, 1.0]})
    print(s3.to_string())
    s4 = sweep(p, "trend", {"trend_buffer": [0.0, 0.01, 0.02, 0.03], "recovery_months": [6, 12, 18]})
    print(s4.to_string())
    s5 = sweep(p, "econ", {"econ_unrate_th": [0.0, 0.1, 0.2, 0.3, 0.5], "baa_widen": [0.75, 1.0, 1.5, 9.9]})
    print(s5.to_string())


if __name__ == "__main__":
    main()
