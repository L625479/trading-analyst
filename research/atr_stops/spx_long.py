"""S&P 500 index 1963-2026 as one continuous holding: stop -> T-bills -> buy back on recovery (re-entry rule).

Shows what an ATR stop does across many bear markets (1966, 1969-70, 1973-74, 1980-82, 1987, 1990, 2000-02,
2007-09, 2020, 2022), not just the 1999-2026 stock sample. No dividends in ^GSPC, so both sides are price-only.
"""
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from study import Config, run

HERE = Path(__file__).parent


def stats(path, cash):
    d = path[1:] / path[:-1] - 1
    yrs = len(d) / 252
    eq = path / path[0]
    mdd = (eq / np.maximum.accumulate(eq) - 1).min()
    return {"cagr": eq[-1] ** (1 / yrs) - 1, "vol": d.std() * np.sqrt(252),
            "sharpe": (d - cash[1:len(d) + 1]).mean() / d.std() * np.sqrt(252), "mdd": mdd}


def main():
    p = pickle.load(open(HERE / "data" / "panel_spx.pkl", "rb"))
    e0 = int(np.searchsorted(p.calendar, pd.Timestamp("1963-01-02")))
    H = len(p.calendar) - 1 - e0
    E = np.array([e0])
    rows = []
    cfgs = [Config()]
    for st in ("fixed_atr", "chandelier", "trail_ratchet"):
        for k in (2, 3, 4, 5, 6, 8, 10):
            for tr in ("intraday", "close"):
                cfgs.append(Config(st, k, 22, tr, True))
    for cfg in cfgs:
        r = run(p, cfg, E, H=H, keep_paths=True)
        path = r["path_mean"][0]
        s = stats(path, p.cash[e0:])
        s.update(label=cfg.label(), stops=int(r["nst"][0, 0]), in_mkt=float(r["din"][0, 0]))
        rows.append(s)
    df = pd.DataFrame(rows)
    (HERE / "results").mkdir(exist_ok=True)
    df.to_csv(HERE / "results" / "spx_long.csv", index=False)
    print(df.round(3).to_string())


if __name__ == "__main__":
    main()
