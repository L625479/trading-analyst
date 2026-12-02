"""How long should 'normal' be?  Compare anchor definitions for AFV (2026-12-02 follow-up).

The user asked whether a 30-year "normal" is too long: a fixed 5-10 years, or a
window tied to the business cycle, might be better.  Everything else in AFV is
held at the first version (20y trend EPS, half weight on real rates, Buffett lens).

Run:  python anchor_study.py      -> ../output/anchor_*.csv, ../figs/fig4_anchor_compare.png
"""
from __future__ import annotations

import itertools
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from model import FINAL, FINAL_MAPPING, Params, base_features, compute, load_panel
from backtest import K, LAM, WMIN, drawdown_events, market, perf, predictive, weights

ROOT = Path(__file__).resolve().parent.parent
OUT, FIGS = ROOT / "output", ROOT / "figs"
P = lambda s: pd.Period(s, "M")  # noqa: E731
V1 = replace(FINAL, anchor="rolling", anchor_years=30)   # the first published version

VARIANTS: dict[str, Params] = {"V1 固定 30 年（原版）": V1}
for y in (5, 7, 10, 15, 20):
    VARIANTS[f"固定 {y} 年"] = replace(V1, anchor_years=y)
for y in (5, 7, 10, 15):
    VARIANTS[f"固定 {y} 年（離散度用 30 年）"] = replace(V1, anchor_years=y, scale_years=30)
for kind, kname in (("ecycle", "盈餘循環"), ("mcycle", "股市循環")):
    for back in (1, 2):
        for lo, hi in ((5, 10), (3, 15)):
            nm = f"{kname}：{'本輪' if back == 1 else '上一輪起'}（{lo}–{hi} 年）"
            VARIANTS[nm] = replace(V1, anchor=kind, cycles_back=back, cyc_min=lo, cyc_max=hi, scale_years=30)
# "normal" = the last N full cycles (N = 3..5), allowed to stretch 15-40 years
for kind, kname in (("ecycle", "盈餘循環"), ("mcycle", "股市循環")):
    for back in (3, 4, 5):
        VARIANTS[f"{kname}：最近 {back} 輪（15–40 年）"] = replace(V1, anchor=kind, cycles_back=back, cyc_min=15, cyc_max=40)
for y in (40, 50):
    VARIANTS[f"固定 {y} 年"] = replace(V1, anchor_years=y)


def band_weights(z, trend_up):
    """Mapping used by the exposure study (R3) in its correction phase."""
    w = np.where(trend_up, 1.0, np.where(z <= -1.5, 0.3, np.where(z <= -0.75, 0.6, 1.0)))
    return pd.Series(w, index=z.index).where(z.notna(), 1.0)


def main():
    p = load_panel()
    f = base_features(p)
    m = market(f, p, FINAL_MAPPING["trend_months"])
    last = m["r_eq"].last_valid_index()
    k, wmin, lam = FINAL_MAPPING["k"], FINAL_MAPPING["wmin"], FINAL_MAPPING["lam"]
    train, test, full = (P("1934-01"), P("1979-12")), (P("1980-01"), last), (P("1934-01"), last)
    one = pd.Series(1.0, index=m.index)
    ev = [e for e in drawdown_events(f["price"].loc["1927-12":]) if e[0] >= P("1934-01")]

    price, div = f["price"], p["div"].ffill()
    lg = np.log((price.shift(-1) + div / 12) / price)
    fwd12 = np.expm1(lg.rolling(12).sum().shift(-11))
    fmin = pd.concat([price.shift(-i) for i in range(1, 13)], axis=1).min(axis=1) / price - 1

    rows, zs = [], {}
    for name, prm in VARIANTS.items():
        o = compute(f, prm)
        z = o["z"]
        zs[name] = z
        r = {"variant": name, "label": prm.label()}
        w = weights(z, m["trend_up"], k, wmin, lam)
        wb = band_weights(z, m["trend_up"])
        for tag, (lo, hi) in (("full", full), ("train", train), ("test", test)):
            s = perf(w, m, lo, hi)
            r[f"{tag}_cagr"], r[f"{tag}_mdd"], r[f"{tag}_sharpe"] = s["cagr"], s["mdd"], s["sharpe"]
            sb = perf(wb, m, lo, hi)
            r[f"{tag}_band_cagr"], r[f"{tag}_band_mdd"] = sb["cagr"], sb["mdd"]
        # mapping re-picked on train only, then applied to test
        best, bc = None, -9
        for kk, ww, ll in itertools.product(K, WMIN, LAM):
            c = perf(weights(z, m["trend_up"], kk, ww, ll), m, *train)["cagr"]
            if c > bc:
                best, bc = (kk, ww, ll), c
        st = perf(weights(z, m["trend_up"], *best), m, *test)
        r["opt_map"], r["opt_test_cagr"], r["opt_test_mdd"] = str(best), st["cagr"], st["mdd"]
        # walk-forward 1960+: mapping re-picked each decade on data up to then
        wf = pd.Series(np.nan, index=m.index)
        for y0 in range(1960, 2030, 10):
            a, b = P(f"{y0}-01"), min(P(f"{y0 + 9}-12"), last)
            bb, cc = None, -9
            for kk, ww, ll in itertools.product(K, WMIN, LAM):
                c = perf(weights(z, m["trend_up"], kk, ww, ll), m, P("1934-01"), a - 1)["cagr"]
                if c > cc:
                    bb, cc = (kk, ww, ll), c
            wf.loc[a:b] = weights(z, m["trend_up"], *bb).loc[a:b]
        s = perf(wf.fillna(1.0), m, P("1960-01"), last)
        r["wf1960_cagr"], r["wf1960_mdd"], r["wf1960_sharpe"] = s["cagr"], s["mdd"], s["sharpe"]
        # how often expensive, by period
        zz = z.loc["1934":]
        r["share_rich_all"] = (zz <= -0.75).mean()
        for a, b in (("1990", "1999"), ("2010", "2019"), ("2020", "2026")):
            r[f"share_rich_{a[:3]}0s"] = (z.loc[a:b] <= -0.75).mean()
        r["share_cheap_all"] = (zz >= 0.75).mean()
        # separation inside down-trends
        d = pd.DataFrame({"z": z, "up": m["trend_up"], "r": fwd12, "dd": fmin}).loc["1934":].dropna()
        dn = d[~d["up"]]
        rich, ok = dn[dn["z"] <= -0.75], dn[dn["z"] > -0.75]
        r["down_rich_months"] = len(rich)
        r["down_rich_fwd12"], r["down_ok_fwd12"] = rich["r"].mean(), ok["r"].mean()
        r["down_rich_p20"], r["down_ok_p20"] = (rich["dd"] <= -0.2).mean(), (ok["dd"] <= -0.2).mean()
        up = d[d["up"]]
        r["up_rich_fwd12"] = up[up["z"] <= -0.75]["r"].mean()
        # bear-market troughs
        tz = [z.get(t, np.nan) for _, t, _ in ev]
        r["troughs_fair_or_cheap"] = f"{sum(x >= 0 for x in tz)}/{len(tz)}"
        post = [z.get(t, np.nan) for pk, t, _ in ev if pk >= P("1990-01")]
        r["troughs_fair_post1990"] = f"{sum(x >= 0 for x in post)}/{len(post)}"
        pk_z = [z.get(pk, np.nan) for pk, _, _ in ev]
        r["peaks_rich"] = f"{sum(x <= -0.75 for x in pk_z)}/{len(pk_z)}"
        # current
        t = z.last_valid_index()
        r["now_z"], r["now_z_earn"], r["now_z_buffett"] = z[t], o["z_earn"][t], o["z_buffett"][t]
        r["now_anchor_months"] = int(o["anchor_months"][t])
        r["z_monthly_change_sd"] = z.loc["1934":].diff().std()
        rows.append(r)
        print(name, f"full {r['full_cagr']:.3f}/{r['full_mdd']:.2f} test {r['test_cagr']:.3f} wf {r['wf1960_cagr']:.3f} now {r['now_z']:.2f}")

    res = pd.DataFrame(rows)
    res.to_csv(OUT / "anchor_compare.csv", index=False)

    pr = predictive(zs, p, f)
    pr.to_csv(OUT / "anchor_predictive.csv", index=False)
    piv = pr[pr.period.isin(["1934-2026", "1990-2026"])].pivot_table(
        index="signal", columns=["period", "horizon_m"], values="spearman", sort=False)
    piv.to_csv(OUT / "anchor_predictive_pivot.csv")

    bh = {tag: perf(one, m, *rng) for tag, rng in (("full", full), ("train", train), ("test", test))}
    pd.DataFrame(bh).T.to_csv(OUT / "anchor_buyhold.csv")

    fig, ax = plt.subplots(figsize=(12, 4.5))
    for name, col in (("V1 固定 30 年（原版）", "#333"), ("固定 10 年（離散度用 30 年）", "#c55"),
                      ("盈餘循環：上一輪起（3–15 年）", "#d90"), ("盈餘循環：最近 5 輪（15–40 年）", "#2a7")):
        s = zs[name].loc["1950":]
        en = {"V1 固定 30 年（原版）": "30y rolling (v1)", "固定 10 年（離散度用 30 年）": "10y rolling",
              "盈餘循環：上一輪起（3–15 年）": "last full earnings cycle (3-15y)",
              "盈餘循環：最近 5 輪（15–40 年）": "last 5 earnings cycles (15-40y)"}[name]
        ax.plot(s.index.to_timestamp(), s.values, color=col, lw=1.1, label=en)
    for y in (-1.5, -0.75, 0.75, 1.5):
        ax.axhline(y, color="#bbb", lw=0.5, ls="--")
    ax.legend(fontsize=8, loc="lower left")
    ax.set_title("AFV z under different definitions of 'normal' (cheap > 0)")
    fig.tight_layout()
    fig.savefig(FIGS / "fig4_anchor_compare.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    main()
