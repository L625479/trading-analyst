"""Stage 2: a different ATR multiple per market regime (bull_calm / bull_vol / bear / crisis).

Usage: python regime_grid.py <stype> <n> <trigger> <reentry 0|1|2>
k = 99 (or 99% for pct stops) means "effectively no stop in that regime".
Writes results/regime_grid.csv and appends per-entry rows to results/rows_regime.npz for walk-forward.
"""
from __future__ import annotations

import itertools
import pickle
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

import grid
from study import REGIMES, Config

HERE = Path(__file__).parent
KR = {"atr": [4, 6, 8, 10, 12, 99], "pct": [0.10, 0.15, 0.20, 0.25, 0.30, 0.99]}


def main():
    stype, n, trigger, reentry = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
    cfgs = [Config()]
    grid_k = KR["pct" if stype.endswith("pct") else "atr"]
    for ks in itertools.product(grid_k, repeat=4):
        cfgs.append(Config(stype, dict(zip(REGIMES, map(float, ks))), n, trigger, reentry))
    with Pool(4, initializer=grid._init, initargs=(str(HERE / "data" / "panel_pit.pkl"),)) as pool:
        res = pool.map(grid.score, cfgs, chunksize=8)
    df = pd.DataFrame([r for r, _ in res])
    df["k"] = df["k"].astype(str)
    df.to_csv(HERE / "results" / f"regime_grid_{stype}.csv", index=False)
    np.savez_compressed(HERE / "results" / f"rows_regime_{stype}.npz", rows=np.stack([x for _, x in res]),
                        labels=np.array(df["label"]))
    print(df.sort_values("p8_geo_ret", ascending=False).head(20)[
        ["label", "p8_geo_ret", "p8_ce_g4", "p8_cvar5", "c_sharpe", "c_mdd"]].to_string())


if __name__ == "__main__":
    main()
