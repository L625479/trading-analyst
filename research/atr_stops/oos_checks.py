"""Out-of-sample checks for the regime rule chosen on the 2007-2025 point-in-time sample.

1. Earlier period: entries 1999-2006 (dot-com bust), today's members only (no point-in-time list that far back,
   so survivorship bias favours "no stop" here).
2. Index/sector ETFs 1999-2025 (no survivorship bias).
3. S&P 500 index 1963-2026 as one continuous holding (price only).
"""
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from spx_long import stats as long_stats
from study import (Config, bootstrap_portfolios, curve_stats, entry_grid, port_stats, run, staggered_curve,
                   trade_stats)

HERE = Path(__file__).parent
RULE = {"bull_calm": 10, "bull_vol": 10, "bear": 6, "crisis": 99}
CFGS = [Config(), Config("trail_ratchet", RULE, 14, "close", 2), Config("trail_ratchet", 10, 14, "close", 2),
        Config("trail_ratchet", 6, 14, "close", 2), Config("trail_pct", 0.2, 14, "close", 2)]


def main():
    out = []
    p = pickle.load(open(HERE / "data" / "panel_stocks.pkl", "rb"))
    E = entry_grid(p, first="1999-01-01")
    E = E[p.calendar[E] < pd.Timestamp("2007-01-01")]
    for c in CFGS:
        r = run(p, c, E)
        s = port_stats(bootstrap_portfolios(r["V"]))
        out.append({"test": "stocks 1999-2006 entries", "label": c.label(), **s})
    e = pickle.load(open(HERE / "data" / "panel_etfs.pkl", "rb"))
    E = entry_grid(e)
    for c in CFGS:
        r = run(e, c, E, keep_paths=True)
        t = trade_stats(r)
        T0, d, _ = staggered_curve(r["path_mean"], e.cash, E)
        cs = curve_stats(d, e.cash[T0:])
        out.append({"test": "14 ETFs 1999-2025", "label": c.label(), "geo_ret": t["geo"], "cvar5": t["cvar5"],
                    "cagr": cs["cagr"], "sharpe": cs["sharpe"], "mdd": cs["mdd"]})
    s = pickle.load(open(HERE / "data" / "panel_spx.pkl", "rb"))
    e0 = int(np.searchsorted(s.calendar, pd.Timestamp("1963-01-02")))
    H = len(s.calendar) - 1 - e0
    for c in CFGS:
        r = run(s, c, np.array([e0]), H=H, keep_paths=True)
        st = long_stats(r["path_mean"][0], s.cash[e0:])
        out.append({"test": "S&P 500 index 1963-2026", "label": c.label(), **st, "stops": int(r["nst"][0, 0]),
                    "in_mkt": float(r["din"][0, 0])})
    df = pd.DataFrame(out)
    df.to_csv(HERE / "results" / "oos_checks.csv", index=False)
    pd.set_option("display.width", 250)
    print(df.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
