"""v0.2 final comparison: peer group (universe vs same type), reliability gate by type, threshold and horizon."""
from __future__ import annotations
import numpy as np, pandas as pd
from . import evaluate as E
from . import pit
from .v02 import DEV_END
from .v02b import CORE, prep

RELIABLE = ["P1_early", "P4_growth", "P5_cyclical", "P6_quality"]   # decided from the dev period (core IC > 0 in dev)


def core_score(d, peer):
    zs = []
    for n, (col, sgn) in CORE.items():
        v = sgn * d[col].replace([np.inf, -np.inf], np.nan)
        z = d.assign(_v=v).groupby(peer)["_v"].rank(pct=True) - 0.5
        zs.append(z)
    Z = pd.concat(zs, axis=1)
    return Z.mean(axis=1) * 4, Z.notna().sum(axis=1)


def stats(d, col, y="rel", thr=0.5, mask=None):
    dd = d if mask is None else d[mask]
    out = {}
    for per, sub in (("all", dd), ("dev", dd[dd.as_of < DEV_END]), ("val", dd[dd.as_of >= DEV_END])):
        ics = []
        for _, g in sub.groupby("as_of"):
            g = g[[col, y]].dropna()
            if len(g) >= 8:
                ics.append(g[col].rank().corr(g[y].rank()))
        g = sub[[col, y]].dropna()
        b, s = g[g[col] >= thr], g[g[col] <= -thr]
        out[per] = dict(IC=np.mean(ics), t=E.nw_t(ics), hit_bull=(b[y] > 0).mean(), hit_bear=(s[y] < 0).mean(),
                        hit=((b[y] > 0).sum() + (s[y] < 0).sum()) / max(1, len(b) + len(s)),
                        med_spread=b[y].median() - s[y].median(), mean_spread=b[y].mean() - s[y].mean(),
                        call_rate=(len(b) + len(s)) / max(1, len(g)), n=len(g))
    return out


def main():
    rows = []
    for h in ("12m", "6m"):
        d = prep(E.load(h))
        d["S_univ"], cov = core_score(d, ["as_of"])
        d["S_type"], _ = core_score(d, ["as_of", "_grp"])
        d.loc[cov < 5, ["S_univ", "S_type"]] = np.nan
        rel = d["arch"].isin(RELIABLE)
        for name, col, mask in (("A core, universe peers", "S_univ", None), ("B core, same-type peers", "S_type", None),
                                ("B, reliable types only", "S_type", rel), ("B, unreliable types only", "S_type", ~rel)):
            for thr in (0.5, 0.75, 1.0):
                for per, r in stats(d, col, "rel", thr, mask).items():
                    rows.append({"h": h, "model": name, "thr": thr, "period": per, **r})
        if h == "12m":
            d.to_pickle(pit.CACHE / "v02_final_12m.pkl")
    res = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    print(res[res.thr == 0.5].round(3).to_string())
    print(res[(res.thr != 0.5) & (res.h == "12m")].round(3).to_string())
    res.to_csv(pit.CACHE / "v02_final_results.csv", index=False)


if __name__ == "__main__":
    main()
