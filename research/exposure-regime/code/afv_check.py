"""(Decision record, 2026-12-01) Swap the valuation input for the AFV model from the valuation study (PR #1, research/valuation).

AFV z > 0 = cheap, < 0 = expensive. "Valuation high" here = z <= -threshold (default -0.75 = the
'expensive' band or worse). Usage: python afv_check.py [path/to/afv_monthly.csv]
Writes ../output/afv_variant.csv
"""
from __future__ import annotations

import sys

import pandas as pd

from bt import ROOT, load_panel, metrics, run, table
from model import Params, classify
from params import CAPE_V1

DEFAULT = "/mnt/project-files/research/valuation/afv_monthly.csv"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    p = load_panel()
    a = pd.read_csv(path)
    a.index = pd.to_datetime(a["month"]) + pd.offsets.MonthEnd(0)
    p["afv_neg_z"] = (-a["z"]).reindex(p.index)
    variants = {"CAPE 百分位 ≥90%（初版）": {}}
    for th in [0.5, 0.75, 1.0, 1.5]:
        variants[f"AFV z ≤ −{th}"] = {"val_col": "afv_neg_z", "val_hi": th}
    rows = {}
    for name, o in variants.items():
        f = classify(p, Params(**{**CAPE_V1.as_dict(), **o}))
        bt = run(p, f["exposure"])
        for a_, b_ in [("1950", "1989"), ("1990", "2026"), ("1950", "2026"), ("1935", "2026")]:
            m = metrics(bt, a_, b_)
            m["val_hi_share_1995+"] = float(f["val_hi"].loc["1995":].mean())
            rows[f"{name} | {a_}-{b_}"] = m
    t = table(rows)
    t["val_hi_share_1995+"] = (t["val_hi_share_1995+"].astype(float) * 100).round(0)
    t.to_csv(ROOT / "output" / "afv_variant.csv")
    pd.set_option("display.width", 250)
    print(t[["CAGR", "Sharpe", "MaxDD", "AvgExp", "Turnover/yr", "val_hi_share_1995+"]].to_string())


if __name__ == "__main__":
    main()
