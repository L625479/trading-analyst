"""Risk budget B and single-position cap by market regime on the entry day.

Position limit = min(cap, B / (10 x ATR14 / price)); if the 8 limits add up to more than 100% they are scaled down,
otherwise the rest sits in T-bills. Stops follow R2 (10/10/6/freeze). Because each portfolio is sized on its
entry day and held one year, results split cleanly by the entry-day regime, so each regime is scored on its own.

Caveat: picks are random. A bigger cap only adds concentration (risk) when picks are random, so the backtest can
say how much exposure each regime deserves, not how much conviction a single idea deserves.
"""
import itertools
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from study import REGIMES, Config, entry_grid, port_stats, run

HERE = Path(__file__).parent
RULE = {"bull_calm": 10, "bull_vol": 10, "bear": 6, "crisis": 99}
BS = [0.02, 0.03, 0.04, 0.06, 0.08, 0.10, 0.15]
CAPS = [0.15, 0.20, 0.30, 0.40]


def main(size=8, draws=300, seed=5):
    p = pickle.load(open(HERE / "data" / "panel_pit.pkl", "rb"))
    E = entry_grid(p)
    atrp = p.atr[14][E] / p.C[E]
    cash1y = np.array([np.prod(1 + p.cash[e + 1:e + 253]) for e in E])
    V = run(p, Config("trail_ratchet", RULE, 14, "close", 2), E)["V"]
    reg = p.regime[E]
    rng = np.random.default_rng(seed)
    acc = {(r, b, c): [] for r in range(4) for b in BS for c in CAPS}
    expo = {k: [] for k in acc}
    for t in range(len(E)):
        ok = np.where(~np.isnan(V[t]) & ~np.isnan(atrp[t]))[0]
        if len(ok) < size * 3:
            continue
        idx = ok[rng.integers(0, len(ok), size=(draws, size))]
        a, v = atrp[t][idx], V[t][idx]
        for b, c in itertools.product(BS, CAPS):
            w = np.minimum(c, b / (10 * a))
            tot = w.sum(axis=1, keepdims=True)
            w = np.where(tot > 1, w / tot, w)
            acc[(reg[t], b, c)].append((w * v).sum(axis=1) + (1 - w.sum(axis=1)) * cash1y[t])
            expo[(reg[t], b, c)].append(w.sum(axis=1).mean())
    rows = []
    for (r, b, c), vals in acc.items():
        if not vals:
            continue
        s = port_stats(np.concatenate(vals))
        rows.append({"regime": REGIMES[r], "B": b, "cap": c, "exposure": float(np.mean(expo[(r, b, c)])),
                     "entry_dates": len(vals), **s})
    df = pd.DataFrame(rows)
    df.to_csv(HERE / "results" / "regime_sizing.csv", index=False)
    pd.set_option("display.width", 200)
    for name in REGIMES:
        d = df[df.regime == name]
        print(f"== {name} ({d.entry_dates.iloc[0]} entry dates) ==")
        print(d[d.cap == 0.30][["B", "exposure", "geo_ret", "ce_g2", "ce_g4", "cvar5", "p_loss20"]].round(4).to_string(index=False))
        print(d[d.B == 0.06][["cap", "exposure", "geo_ret", "ce_g4", "cvar5"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
