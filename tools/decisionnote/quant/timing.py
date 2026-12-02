"""Type-timing hypotheses H1–H4 (spec: type_timing). Next-month return of a type minus the whole sample, on macro signals known at
the formation date. Time-series slope with Newey-West t; Benjamini-Hochberg over the 4 hypotheses.

python3 -m quant.timing            # development sample
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from . import evalq as E
from . import lab as L
from . import universe as U

HYP = {
    "H1": (["P7_defensive_income"], "tips_6m", -1),
    "H2": (["P3_deep_cyclical", "P5_cyclical"], "ip_accel", +1),
    "H3": (["P2_distress_turn"], "spread_6m", -1),
    "H4": (["P4_growth"], "tips_6m", -1),
}


def run(d: pd.DataFrame) -> pd.DataFrame:
    mkt = d.groupby("as_of")["ret_1m"].mean()
    mac = d.groupby("as_of")[["tips_6m", "ip_accel", "spread_6m"]].first()
    rows, pv = [], {}
    for h, (types, sig, sgn) in HYP.items():
        r = d[d["arch"].isin(types)].groupby("as_of")["ret_1m"].mean() - mkt
        x = mac[sig].reindex(r.index)
        ok = r.notna() & x.notna()
        r, x = r[ok], x[ok]
        xs = (x - x.mean()) / x.std()
        b = (xs * (r - r.mean())).sum() / (xs ** 2).sum()
        e = r - r.mean() - b * xs
        # Newey-West (lag 3) standard error of the slope
        u = (xs * e).values
        n = len(u)
        s = (u @ u) / n
        for l in range(1, 4):
            s += 2 * (1 - l / 4) * (u[l:] @ u[:-l]) / n
        se = np.sqrt(s / n) / (xs ** 2).mean()
        t = b / se
        up, dn = r[x > x.median()].mean() * 12, r[x <= x.median()].mean() * 12
        rows.append({"hyp": h, "types": "+".join(L.SHORT[k] for k in types), "signal": sig, "expected": sgn, "slope_per_sd_monthly": b,
                     "t": t, "t_signed": t * sgn, "ann_rel_ret_signal_high": up, "ann_rel_ret_signal_low": dn, "months": n})
        pv[h] = E.p_one_sided(t * sgn, n)
    res = pd.DataFrame(rows).set_index("hyp")
    res["p_one_sided"] = pd.Series(pv)
    res["BH_10pct"] = pd.Series(E.bh(pv, 0.10))
    return res


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    samples = tuple(sys.argv[1:]) or ("old", "dev_new")
    d = L.load(samples)
    res = run(d)
    print(res.round(3).to_string())
    (U.HERE / "results").mkdir(exist_ok=True)
    res.to_csv(U.HERE / "results" / ("timing_" + "_".join(samples) + ".csv"))
