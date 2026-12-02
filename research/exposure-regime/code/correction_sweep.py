"""How much to hold in a CORRECTION when valuation is high (user asked whether 30% is too low).

Valuation input = AFV (R2). Two bands inside CORRECTION:
  expensive       (-1.5 < z <= -0.75)  -> A
  very expensive  (z <= -1.5)          -> B
Monthly and daily (200-day, 1% band, 3-day confirm) versions.
Periods start in 1948 because the BEAR test needs the unemployment rate (1948+); before that a
recession bear such as 1937-38 is mislabelled CORRECTION and would unfairly punish a higher A.
Writes ../output/correction_sweep.csv and ../output/correction_band_stats.csv
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from bt import ROOT, load_panel, metrics, run
from bt_daily import daily_panel, metrics_d, run_daily
from model import Params, classify
from params import DAILY_BANDS, FINAL

A_GRID = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0]
B_GRID = [0.0, 0.3, 0.5]
PERIODS = {"1948-1989": ("1948", "1989"), "1990-2026": ("1990", "2026"), "1948-2026": ("1948", "2026"), "1935-2026": ("1935", "2026")}


def main():
    p = load_panel()
    dp = daily_panel(**DAILY_BANDS)
    base = {**FINAL.as_dict(), "val_col": "afv_neg_z", "val_hi": 0.75, "val_very_hi": 1.5}
    rows = []
    for A in A_GRID:
        for B in B_GRID:
            if B > A:
                continue
            prm = Params(**{**base, "w_correction_hival": A, "w_correction_vhival": B})
            bt = run(p, classify(p, prm)["exposure"])
            btd = run_daily(dp, prm)
            r = {"A_expensive": A, "B_very_expensive": B}
            for k, (s, e) in PERIODS.items():
                m = metrics(bt, s, e)
                r[f"{k} CAGR"] = round(m["CAGR"] * 100, 2)
                r[f"{k} MaxDD"] = round(m["MaxDD"] * 100, 1)
                r[f"{k} Sharpe"] = round(m["Sharpe"], 3)
                r[f"{k} Worst12m"] = round(m["Worst12m"] * 100, 1)
            for k in ["1948-1989", "1990-2026"]:
                s, e = PERIODS[k]
                md = metrics_d(btd, s, e)
                r[f"daily {k} CAGR"] = round(md["CAGR"] * 100, 2)
                r[f"daily {k} MaxDD"] = round(md["MaxDD"] * 100, 1)
                r[f"daily {k} Sharpe"] = round(md["Sharpe"], 3)
            rows.append(r)
    d = pd.DataFrame(rows)
    d.to_csv(ROOT / "output" / "correction_sweep.csv", index=False)
    pd.set_option("display.width", 300)
    print(d.to_string())

    # forward returns of CORRECTION months by AFV band
    f = classify(p, Params(**base))
    z = p["afv_z"]
    px = p["px"]
    fmin = pd.concat([px.shift(-k) / px - 1 for k in range(1, 13)], axis=1).min(axis=1)
    x = pd.DataFrame({"ph": f["phase"], "z": z, "r": p["ret_eq"].shift(-1), "c": p["ret_cash"].shift(-1),
                      "fall15": fmin <= -0.15, "fwd12": px.shift(-12) / px - 1}).loc["1948":"2025-10"]
    x = x[x["ph"] == "CORRECTION"]
    x["band"] = pd.cut(x["z"], [-9, -1.5, -0.75, 0.75, 9], labels=["極貴", "偏貴", "合理", "便宜"])
    g = x.groupby("band", observed=True).agg(
        months=("r", "size"), ann_ret=("r", lambda s: s.mean() * 12), cash=("c", lambda s: s.mean() * 12),
        ann_vol=("r", lambda s: s.std() * np.sqrt(12)), p_fall15_12m=("fall15", "mean"), med_fwd12=("fwd12", "median"))
    # growth-optimal (Kelly / Merton) equity share for a moderately risk-averse investor (gamma = 2)
    g["merton_g2"] = ((g["ann_ret"] - g["cash"]) / (2 * g["ann_vol"] ** 2)).clip(0, 1)
    g.to_csv(ROOT / "output" / "correction_band_stats.csv", float_format="%.4f")
    print(g.round(3))


if __name__ == "__main__":
    main()
