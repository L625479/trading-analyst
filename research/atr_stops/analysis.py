"""Diagnostic tables for the report (point-in-time universe, entries 2007-2025)."""
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from study import REGIMES, Config, bootstrap_portfolios, entry_grid, port_stats, run

HERE = Path(__file__).parent
OUT = HERE / "results"


def main():
    p = pickle.load(open(HERE / "data" / "panel_pit.pkl", "rb"))
    E = entry_grid(p)
    dates = p.calendar[E]

    # (a) when the first stop fires, does it help? split by the market regime on the exit day
    rows = []
    for k in (6, 10):
        c = Config("trail_ratchet", k, 14, "close", 0)
        r = run(p, c, E)
        fex, fpx, endpx = r["fex"], r["fpx"], r["endpx"]
        stopped = (fex >= 0) & ~np.isnan(fpx)
        ex_t = np.where(stopped, E[:, None] + np.maximum(fex, 0), 0)
        reg = p.regime[ex_t]
        for i, name in enumerate(REGIMES):
            m = stopped & (reg == i)
            saved = fpx[m] / endpx[m] - 1  # >0: selling at the stop beat holding to the 1-year mark
            rows.append({"config": c.label(), "exit_regime": name, "stops": int(m.sum()),
                         "share_of_stops": float(m.sum() / stopped.sum()),
                         "whipsaw_rate": float((endpx[m] > fpx[m]).mean()),
                         "avg_saved_vs_hold": float(saved.mean()), "median_saved": float(np.median(saved))})
    a = pd.DataFrame(rows)
    a.to_csv(OUT / "exit_regime.csv", index=False)
    print(a.round(3).to_string(index=False))

    # (b) by entry year: random 8-stock portfolios, geometric return
    yrs = []
    rule = {"bull_calm": 10, "bull_vol": 10, "bear": 6, "crisis": 99}
    cfgs = [Config(), Config("trail_ratchet", 10, 14, "close", 2), Config("trail_ratchet", 6, 14, "close", 2),
            Config("trail_ratchet", rule, 14, "close", 2)]
    res = {c.label(): run(p, c, E)["V"] for c in cfgs}
    for y in sorted(set(dates.year)):
        m = np.where(dates.year == y)[0]
        rec = {"entry_year": y}
        for lab, V in res.items():
            vp = bootstrap_portfolios(V, rows=m)
            rec[lab] = port_stats(vp).get("geo_ret", np.nan)
        rec["regime_mix"] = "/".join(f"{(p.regime[E[m]] == i).mean():.0%}" for i in range(4))
        yrs.append(rec)
    b = pd.DataFrame(yrs)
    b.to_csv(OUT / "by_entry_year.csv", index=False)
    print(b.round(3).to_string(index=False))

    # (c) gap risk: resting intraday stop orders that fill below the stop
    r = run(p, Config("trail_ratchet", 10, 14, "intraday", 0), E)
    g = r["gap"][~np.isnan(r["gap"])]
    gap = {"fills": len(g), "share_below_stop": float((g < -1e-9).mean()), "mean_gap": float(g.mean()),
           "p5_gap": float(np.percentile(g, 5)), "p1_gap": float(np.percentile(g, 1))}
    print("gap", gap)

    # (d) ATR14 as % of price across current members (latest day) -> stop distances for sizing
    last = p.member[-1]
    atrp = p.atr[14][-1, last] / p.C[-1, last]
    q = np.nanpercentile(atrp, [10, 25, 50, 75, 90])
    print("ATR14% percentiles 10/25/50/75/90:", np.round(q * 100, 2))
    pd.DataFrame([{**gap, **{f"atr14_pct_p{x}": v for x, v in zip((10, 25, 50, 75, 90), q)}}]).to_csv(
        OUT / "gap_and_atr.csv", index=False)


if __name__ == "__main__":
    main()
