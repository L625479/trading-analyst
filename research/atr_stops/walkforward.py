"""Out-of-sample checks on a grid (stage 1 static multiples, or stage 2 regime multiples).

1. Walk-forward in time: for each test block, pick the config with the best score using ONLY trades that had
   fully finished before the block starts (expanding window); record its score on the block.
2. Cross-sectional: pick on a random half of the tickers, score on the other half (and vice versa).

Scores (per entry date, random 8-stock portfolios, 1-year holding):
  log  = mean log growth (gamma 1, maximises long-run compounded return)
  g4   = certainty-equivalent return for risk aversion gamma 4 (punishes big losses much more)

Usage: python walkforward.py <rows-name> <panel-name> [fixed labels to track ...]
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from study import entry_grid

HERE = Path(__file__).parent
BLOCKS = [("2004", "2006"), ("2007", "2009"), ("2010", "2012"), ("2013", "2015"), ("2016", "2018"),
          ("2019", "2021"), ("2022", "2025")]


def ce(rows_sel, obj):
    """Aggregate per-date scores into an annual % figure. rows_sel: (..., dates, 4)."""
    if obj == "log":
        return np.exp(np.nanmean(rows_sel[..., 0], axis=-1)) - 1
    return np.nanmean(rows_sel[..., 3], axis=-1) ** (-1 / 3) - 1


def walk_forward(rows, labels, dates, fixed, obj="log", pool=None, min_train=24):
    idx = np.arange(len(labels)) if pool is None else np.array([labels.index(x) for x in pool])
    out = []
    for a, b in BLOCKS:
        test = (dates >= pd.Timestamp(f"{a}-01-01")) & (dates <= pd.Timestamp(f"{b}-12-31"))
        if not test.any():
            continue
        start = dates[test][0]
        train = dates + pd.Timedelta(days=366) < start
        if train.sum() < min_train:
            continue
        tr = ce(rows[idx][:, train], obj)
        best = idx[int(np.nanargmax(tr))]
        rec = {"block": f"{a}-{b}", "chosen": labels[best], "oos_chosen": float(ce(rows[best, test], obj))}
        for f in fixed:
            rec[f"oos[{f}]"] = float(ce(rows[labels.index(f), test], obj))
        hind = ce(rows[idx][:, test], obj)
        rec["hindsight_best"] = labels[idx[int(np.nanargmax(hind))]]
        rec["oos_hindsight"] = float(np.nanmax(hind))
        out.append(rec)
    return pd.DataFrame(out)


def cross_section(rows, labels, pool=None):
    idx = np.arange(len(labels)) if pool is None else np.array([labels.index(x) for x in pool])
    lab = [labels[i] for i in idx]
    res = []
    for pick, test in ((1, 2), (2, 1)):
        s = np.exp(np.nanmean(rows[idx][:, :, pick], axis=1)) - 1
        o = np.exp(np.nanmean(rows[idx][:, :, test], axis=1)) - 1
        best = int(np.nanargmax(s))
        res.append({"picked_on": f"half{pick}", "chosen": lab[best], "in_sample": float(s[best]),
                    "out_sample": float(o[best]), "oos_rank": f"{int((o > o[best]).sum()) + 1}/{len(idx)}",
                    "oos_no_stop": float(o[lab.index("no_stop")]) if "no_stop" in lab else np.nan,
                    "oos_best": float(np.nanmax(o)), "oos_best_label": lab[int(np.nanargmax(o))]})
    return pd.DataFrame(res)


def main():
    rows_name, panel_name = sys.argv[1], sys.argv[2]
    fixed = ["no_stop"] + sys.argv[3:]
    p = pickle.load(open(HERE / "data" / f"panel_{panel_name}.pkl", "rb"))
    dates = p.calendar[entry_grid(p)]
    z = np.load(HERE / "results" / f"rows_{rows_name}.npz", allow_pickle=True)
    rows, labels = z["rows"], list(z["labels"])
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 20)
    pd.set_option("display.max_colwidth", 45)
    for obj in ("log", "g4"):
        wf = walk_forward(rows, labels, dates, [f for f in fixed if f in labels], obj=obj)
        wf.to_csv(HERE / "results" / f"wf_{rows_name}_{obj}.csv", index=False)
        print(f"== walk-forward, objective {obj} ==")
        print(wf.round(4).to_string(index=False))
        num = wf.select_dtypes("number").mean().round(4)
        print("block average:", num.to_dict())
    cs = cross_section(rows, labels)
    cs.to_csv(HERE / "results" / f"xs_{rows_name}.csv", index=False)
    print("== cross-section (log objective) ==")
    print(cs.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
