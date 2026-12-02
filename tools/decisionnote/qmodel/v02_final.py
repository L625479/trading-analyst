"""v0.2 rule-layer final version: P1/P4/P5/P6 use the 8-signal core; P2 uses accruals + earnings reaction; P3/P7/P8 output neutral. Overall performance, per type, per year."""
from __future__ import annotations
import numpy as np, pandas as pd
from . import evaluate as E
from . import pit
from .v02 import DEV_END
from .v02c import core_score, stats

RELIABLE = ["P1_early", "P4_growth", "P5_cyclical", "P6_quality"]


def main():
    d = pd.read_pickle(pit.CACHE / "v02_final_12m.pkl")
    p2 = (d[["z_acc", "z_ear"]].mean(axis=1) * 4)
    d["S02"] = np.where(d.arch.isin(RELIABLE), d.S_type, np.where(d.arch == "P2_distress_turn", p2, 0.0))
    d.loc[d.arch.isin(RELIABLE) & d.S_type.isna(), "S02"] = np.nan
    d["S01"] = pd.read_pickle(pit.CACHE / "scored_v01_12m.pkl").set_index(["ticker", "as_of"])["TW"].reindex(pd.MultiIndex.from_frame(d[["ticker", "as_of"]])).values
    pd.set_option("display.width", 250)
    rows = []
    for col in ("S01", "S02"):
        for per, r in stats(d, col, "rel", 0.5).items():
            rows.append({"model": col, "period": per, **r})
        mask = d.arch.isin(RELIABLE + ["P2_distress_turn"])
        for per, r in stats(d, col, "rel", 0.5, mask).items():
            rows.append({"model": col + " (covered types)", "period": per, **r})
    print(pd.DataFrame(rows).round(3).to_string())
    # per type
    rr = []
    for a, sub in d.groupby("arch"):
        for per, ss in (("dev", sub[sub.as_of < DEV_END]), ("val", sub[sub.as_of >= DEV_END])):
            for col in ("S01", "S02"):
                g = ss[[col, "rel_arch"]].dropna()
                b, s = g[g[col] >= 0.5], g[g[col] <= -0.5]
                rr.append({"arch": a, "per": per, "model": col, "n": len(g), "IC": g[col].rank().corr(g.rel_arch.rank()) if g[col].nunique() > 1 else np.nan,
                           "hit": ((b.rel_arch > 0).sum() + (s.rel_arch < 0).sum()) / max(1, len(b) + len(s)) if len(b) + len(s) else np.nan,
                           "med_spread": (b.rel_arch.median() - s.rel_arch.median()) if len(b) and len(s) else np.nan})
    rr = pd.DataFrame(rr)
    print(rr.pivot_table(index="arch", columns=["model", "per"], values=["IC", "hit", "med_spread"]).round(3).to_string())
    # per year IC (S02, covered types)
    cov = d[d.arch.isin(RELIABLE + ["P2_distress_turn"])].copy()
    cov["yr"] = cov.as_of.str[:4]
    yr = cov.groupby("yr").apply(lambda g: np.mean([x[["S02", "rel"]].dropna().pipe(lambda h: h.S02.rank().corr(h.rel.rank())) for _, x in g.groupby("as_of")]))
    print((yr.round(3)).to_string())
    # quintile returns (covered types)
    cov["q"] = cov.groupby("as_of")["S02"].transform(lambda x: pd.qcut(x.rank(method="first"), 5, labels=False))
    qt = cov.groupby("q")["rel"].agg(["median", "mean", lambda x: (x > 0).mean(), "count"])
    print(qt.round(3).to_string())
    d.to_pickle(pit.CACHE / "v02_S02.pkl")
    pd.DataFrame(rows).to_csv(pit.CACHE / "v02_S02_summary.csv", index=False)
    rr.to_csv(pit.CACHE / "v02_S02_by_arch.csv", index=False)
    yr.to_csv(pit.CACHE / "v02_S02_by_year.csv")
    qt.to_csv(pit.CACHE / "v02_S02_quintiles.csv")


if __name__ == "__main__":
    main()
