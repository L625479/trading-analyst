"""(1) dev-period signal selection for unreliable types → validation test; (2) event × type: relative return over the next 12 months following the same event."""
from __future__ import annotations
import numpy as np, pandas as pd
from . import evaluate as E
from . import pit
from .v02 import DEV_END
from .v02b import CORE, TYPE_EXTRA

UNREL = ["P2_distress_turn", "P3_deep_cyclical", "P7_defensive_income", "P8_mature_value"]


def type_specific_select(d):
    rows = []
    for a in UNREL:
        sub = d[d.arch == a]
        dev, val = sub[sub.as_of < DEV_END], sub[sub.as_of >= DEV_END]
        names = list(CORE) + list(TYPE_EXTRA[a])
        ic = lambda s, n: s[["z_" + n, "rel_arch"]].dropna().pipe(lambda g: g.iloc[:, 0].rank().corr(g.iloc[:, 1].rank()) if len(g) > 50 else np.nan)  # noqa
        sel = [n for n in names if (ic(dev, n) or 0) > 0.04]
        z = sub[["z_" + n for n in sel]].mean(axis=1) * 4 if sel else pd.Series(np.nan, index=sub.index)
        for per, ss in (("dev", dev), ("val", val)):
            g = pd.DataFrame({"S": z.loc[ss.index], "y": ss["rel_arch"]}).dropna()
            b, s = g[g.S >= 0.5], g[g.S <= -0.5]
            rows.append({"arch": a, "selected": ",".join(sel), "per": per, "n": len(g),
                         "IC": g.S.rank().corr(g.y.rank()) if len(g) > 30 else np.nan,
                         "hit": ((b.y > 0).sum() + (s.y < 0).sum()) / max(1, len(b) + len(s)),
                         "med_spread": b.y.median() - s.y.median()})
    return pd.DataFrame(rows)


EVENTS = {
    "財報後大跌（≤−5%）": lambda d: d.ear <= -0.05,
    "財報後大漲（≥+5%）": lambda d: d.ear >= 0.05,
    "營收衰退（≤−5%）": lambda d: d.g <= -0.05,
    "營收加速（≥+10pp）": lambda d: d.g_accel >= 0.10,
    "利潤率在 10 年高點（z≥1）": lambda d: d.mz >= 1,
    "利潤率在 10 年低點（z≤−1）": lambda d: d.mz <= -1,
    "存貨增速比營收快 15pp": lambda d: d.inv_gap >= 0.15,
    "高資本支出（capex/折舊≥2）": lambda d: d.capex_da >= 2,
    "股數稀釋 ≥5%": lambda d: d.sh_chg >= 0.05,
    "積極回購（股數 ≤−3%）": lambda d: d.sh_chg <= -0.03,
    "大型併購（商譽增 ≥ 總資產 15%）": lambda d: d.gw_jump >= 0.15,
    "重組公告（8-K 2.05，1 年內）": lambda d: d.restructuring_1y.fillna(False).astype(bool),
    "高槓桿（淨負債/EBITDA≥4）": lambda d: d.nd_ebitda >= 4,
    "接近 52 週高點（≥98%）": lambda d: d.hi52 >= 0.98,
    "12 個月跌幅前 10%": lambda d: d.mom_pctl <= 10,
    "實質利率半年升 ≥0.75pp": lambda d: d.tips_6m >= 0.75,
    "會計紅旗（重編或延遲申報）": lambda d: d.non_reliance_3y.fillna(False).astype(bool) | d.nt10k_3y.fillna(False).astype(bool),
}
TYPES = ["P1_early", "P2_distress_turn", "P3_deep_cyclical", "P4_growth", "P5_cyclical", "P6_quality", "P7_defensive_income", "P8_mature_value"]


def event_matrix(d):
    rows = []
    for ev, f in EVENTS.items():
        m = f(d).fillna(False).astype(bool)
        for a in ["ALL"] + TYPES:
            sub = d[m] if a == "ALL" else d[m & (d.arch == a)]
            sub = sub[sub.rel.notna()]
            if len(sub) < 20:
                rows.append({"event": ev, "arch": a, "n": len(sub)})
                continue
            dv, vl = sub[sub.as_of < DEV_END], sub[sub.as_of >= DEV_END]
            rows.append({"event": ev, "arch": a, "n": len(sub), "n_stocks": sub.ticker.nunique(),
                         "med": sub.rel.median(), "hit": (sub.rel > 0).mean(),
                         "med_dev": dv.rel.median() if len(dv) >= 10 else np.nan, "med_val": vl.rel.median() if len(vl) >= 10 else np.nan})
    return pd.DataFrame(rows)


def main():
    d = pd.read_pickle(pit.CACHE / "v02_final_12m.pkl")
    pd.set_option("display.width", 250)
    print(type_specific_select(d).round(3).to_string())
    em = event_matrix(d)
    em.to_csv(pit.CACHE / "event_matrix.csv", index=False)
    piv = em.pivot(index="event", columns="arch", values="med")
    print((piv * 100).round(1).to_string())
    print(em.pivot(index="event", columns="arch", values="n").to_string())
    # consistency check: same sign in dev and val
    em["consistent"] = np.sign(em.med_dev) == np.sign(em.med_val)
    print((em.pivot(index="event", columns="arch", values="consistent")).to_string())


if __name__ == "__main__":
    main()
