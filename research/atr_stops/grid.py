"""Stage 1: one fixed ATR multiple for all regimes. Sweeps stop type x trigger x ATR period x multiple x re-entry.

Writes results/grid_<universe>.csv (one row per config) and results/rows_<universe>.npz (per-entry-date
scores used by the walk-forward test).
"""
from __future__ import annotations

import argparse
import itertools
import pickle
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from study import (REGIMES, Config, bootstrap_portfolios, curve_stats, entry_grid, port_stats, run,
                   staggered_curve, trade_stats)

HERE = Path(__file__).parent
KS = [1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 15]
PCTS = [0.05, 0.08, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40]
P = None


def configs():
    out = [Config()]
    for st, tr, n, k, re in itertools.product(["fixed_atr", "chandelier", "trail_ratchet"], ["intraday", "close"],
                                              [10, 14, 22, 50], KS, [0, 1, 2]):
        out.append(Config(st, k, n, tr, re))
    for st, tr, p, re in itertools.product(["fixed_pct", "trail_pct"], ["intraday", "close"], PCTS, [0, 1, 2]):
        out.append(Config(st, p, 22, tr, re))
    return out


def _init(path):
    global P, E, HALF
    P = pickle.load(open(path, "rb"))
    E = entry_grid(P)
    rng = np.random.default_rng(42)
    HALF = rng.random(len(P.syms)) < 0.5  # fixed random split of symbols for the cross-sectional check


def score(cfg: Config) -> tuple:
    r = run(P, cfg, E, keep_paths=True)
    row = {"label": cfg.label(), "stype": cfg.stype, "k": cfg.k, "n": cfg.n, "trigger": cfg.trigger,
           "reentry": cfg.reentry}
    row.update({f"t_{k}": v for k, v in trade_stats(r).items()})
    V = r["V"]
    big = V.shape[1] >= 40
    if big:
        row.update({f"p8_{k}": v for k, v in port_stats(bootstrap_portfolios(V)).items()})
    T0, d, _ = staggered_curve(r["path_mean"], P.cash, E)
    row.update({f"c_{k}": v for k, v in curve_stats(d, P.cash[T0:]).items()})
    # by market regime on the entry day
    reg = P.regime[E]
    for i, name in enumerate(REGIMES):
        m = reg == i
        if m.any():
            v = V[m][~np.isnan(V[m])]
            vb = r["Vbh"][m][~np.isnan(V[m])]
            row[f"geo_{name}"] = float(np.exp(np.log(v).mean()) - 1)
            row[f"edge_{name}"] = float((v - vb).mean())
    # per-entry-date scores for walk-forward: mean log growth of random 8-name portfolios, per half
    rows = np.full((len(E), 4), np.nan)  # cols: log growth (all, half A, half B), mean V^-3 (all)
    if big:
        for h, mask in enumerate([np.ones(len(P.syms), bool), HALF, ~HALF]):
            Vh = V[:, mask]
            for t in range(len(E)):
                vp = bootstrap_portfolios(Vh, rows=[t], draws=100, seed=t)
                if len(vp):
                    rows[t, h] = np.log(vp).mean()
                    if h == 0:
                        rows[t, 3] = (vp ** -3.0).mean()
    else:
        with np.errstate(invalid="ignore"):
            rows[:, 0] = np.nanmean(np.log(V), axis=1)
    return row, rows


def main():
    import pandas as pd
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", default="stocks")
    a = ap.parse_args()
    cfgs = configs()
    with Pool(4, initializer=_init, initargs=(str(HERE / "data" / f"panel_{a.universe}.pkl"),)) as pool:
        res = pool.map(score, cfgs, chunksize=4)
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    df = pd.DataFrame([r for r, _ in res])
    df.to_csv(out / f"grid_{a.universe}.csv", index=False)
    np.savez_compressed(out / f"rows_{a.universe}.npz", rows=np.stack([x for _, x in res]),
                        labels=np.array(df["label"]))
    print(df.shape)


if __name__ == "__main__":
    main()
