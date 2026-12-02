"""Volatility-based position sizing on top of the R4 stop rule.

Random 8-stock portfolios (point-in-time universe, entries 2007-2025, 1-year holding) under:
  equal        1/8 each
  inv_vol      weight proportional to 1 / (ATR14 / price), capped at 30%
  inv_sqrt     weight proportional to 1 / sqrt(ATR14 / price), capped at 30%  (milder tilt)
  risk_B       weight = min(30%, B / stop distance), stop distance = 10 x ATR14 / price; the rest stays in T-bills
               (a stop hit costs the portfolio at most B)
"""
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from study import Config, entry_grid, port_stats, run

HERE = Path(__file__).parent
RULE = {"bull_calm": 10, "bull_vol": 10, "bear": 6, "crisis": 99}
CAP = 0.30


def capped_norm(w, cap=CAP):
    w = w / w.sum(axis=1, keepdims=True)
    for _ in range(10):  # redistribute anything above the cap
        over = w > cap
        if not over.any():
            break
        excess = (w - cap).clip(min=0).sum(axis=1, keepdims=True)
        w = np.where(over, cap, w)
        free = np.where(over, 0, w)
        w = w + free / np.maximum(free.sum(axis=1, keepdims=True), 1e-12) * excess
    return w


def main(size=8, draws=300, seed=11):
    p = pickle.load(open(HERE / "data" / "panel_pit.pkl", "rb"))
    E = entry_grid(p)
    atrp = p.atr[14][E] / p.C[E]
    cash1y = np.array([np.prod(1 + p.cash[e + 1:e + 253]) for e in E])
    res = {lab: run(p, c, E)["V"] for lab, c in
           (("no_stop", Config()), ("R4_stop", Config("trail_ratchet", RULE, 14, "close", 2)))}
    schemes = ["equal", "inv_sqrt", "inv_vol"] + [f"risk_{b}" for b in (0.04, 0.06, 0.08)]
    rng = np.random.default_rng(seed)
    out = {(s, k): [] for s in schemes for k in res}
    expo = {s: [] for s in schemes}
    for t in range(len(E)):
        ok = ~np.isnan(res["no_stop"][t]) & ~np.isnan(atrp[t]) & ~np.isnan(res["R4_stop"][t])
        idx_all = np.where(ok)[0]
        if len(idx_all) < size * 3:
            continue
        idx = idx_all[rng.integers(0, len(idx_all), size=(draws, size))]
        a = atrp[t][idx]
        for s in schemes:
            if s == "equal":
                w = np.full(a.shape, 1 / size)
            elif s == "inv_vol":
                w = capped_norm(1 / a)
            elif s == "inv_sqrt":
                w = capped_norm(1 / np.sqrt(a))
            else:
                b = float(s.split("_")[1])
                w = np.minimum(CAP, b / (10 * a))
                tot = w.sum(axis=1, keepdims=True)
                w = np.where(tot > 1, w / tot, w)
            expo[s].append(w.sum(axis=1).mean())
            for k, V in res.items():
                out[(s, k)].append((w * V[t][idx]).sum(axis=1) + (1 - w.sum(axis=1)) * cash1y[t])
    rows = []
    for (s, k), v in out.items():
        rows.append({"sizing": s, "stop": k, "avg_exposure": float(np.mean(expo[s])),
                     **port_stats(np.concatenate(v))})
    df = pd.DataFrame(rows)
    df.to_csv(HERE / "results" / "sizing_check.csv", index=False)
    pd.set_option("display.width", 200)
    print(df.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
