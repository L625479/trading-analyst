"""Ablation: add the model's pieces one at a time to see what each contributes.
Writes ../output/ablation.csv"""
from __future__ import annotations

import pandas as pd

from bt import ROOT, load_panel, metrics, run, table
from model import Params, classify
from params import FINAL

OFF = dict(w_late=1.0, w_correction=1.0, w_correction_hival=1.0, w_correction_vhival=1.0, w_bear=0.0, econ_unrate_th=0.0,
           econ_claims=False, econ_sahm=False, stress_nfci=False, stress_baa=False)


def main():
    p = load_panel()
    f0 = FINAL.as_dict()
    steps = {
        "A 只看趨勢（10 月線，破線全出）": "sma",
        "B 趨勢＋失業率（破線且失業率上升才出）": {**f0, **OFF},
        "C B＋失業率門檻 0.1pp": {**f0, **OFF, "econ_unrate_th": 0.1},
        "D C＋初領失業金、Sahm": {**f0, **OFF, "econ_unrate_th": 0.1, "econ_claims": True, "econ_sahm": True},
        "E C＋NFCI 金融情勢": {**f0, **OFF, "econ_unrate_th": 0.1, "stress_nfci": True},
        "F C＋Baa 利差 ≥1.5pp": {**f0, **OFF, "econ_unrate_th": 0.1, "stress_baa": True},
        "G F＋修正期 AFV 偏貴 60%／極貴 30%": {**f0, **OFF, "econ_unrate_th": 0.1, "stress_baa": True,
                                       "w_correction_hival": f0["w_correction_hival"], "w_correction_vhival": f0["w_correction_vhival"]},
        "H G＋過熱晚期 80%（定案）": f0,
        "I H＋熊市投降加碼": {**f0, "capit_dd": -0.30},
    }
    rows = {}
    for name, cfg in steps.items():
        if cfg == "sma":
            w = (p.px >= p.sma10m).astype(float).where(p.sma10m.notna(), 1)
        else:
            w = classify(p, Params(**cfg))["exposure"]
        bt = run(p, w)
        for a, b in [("1950", "1989"), ("1990", "2026"), ("1928", "2026")]:
            rows[(name, f"{a}-{b}")] = metrics(bt, a, b)
    t = table(rows)
    t.index = pd.MultiIndex.from_tuples(t.index)
    t.to_csv(ROOT / "output" / "ablation.csv")
    pd.set_option("display.width", 250)
    print(t[["CAGR", "Sharpe", "MaxDD", "AvgExp", "Turnover/yr"]].unstack(1).to_string())


if __name__ == "__main__":
    main()
