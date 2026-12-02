"""Does the single-stock valuation score (SVS) move around zero, and does it predict returns?

  1. distribution: per stock, share of months on the cheap side, sign changes per year
  2. cross-section: each month, rank correlation of the score with the next 1/3/12/36
     months' return (IC), and the top-minus-bottom quintile return
  3. own history: does a stock's own z predict its own next-12m return vs the universe
  4. trend x valuation per stock (the index rule, applied to single names): when a stock
     is below its 10-month average, does cheap vs rich change what happens next?

Universe = today's S&P 500 members (survivorship bias: firms that dropped out are missing).
Signals from 2012-01 (5y of filings since 2009 needed for own z with 36-60m windows).

Run:  python stock_backtest.py   -> ../output/stock_*.csv, ../figs/fig7_stock_scores.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from stock_model import SParams, load, panel, scores

ROOT = Path(__file__).resolve().parent.parent
OUT, FIGS = ROOT / "output", ROOT / "figs"
START = pd.Period("2012-01", "M")


def fwd_returns(adj: pd.DataFrame, h: int) -> pd.DataFrame:
    return adj.shift(-h) / adj - 1


def nw_t(x: pd.Series, lags: int) -> float:
    x = x.dropna()
    n, mu = len(x), x.mean()
    e = (x - mu).to_numpy()
    v = e @ e / n
    for l in range(1, lags + 1):
        v += 2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l]) / n
    return mu / np.sqrt(v / n)


def ic_series(z: pd.DataFrame, r: pd.DataFrame) -> pd.Series:
    out = {}
    for t in z.index:
        a, b = z.loc[t], r.loc[t]
        ok = a.notna() & b.notna()
        if ok.sum() >= 50:
            out[t] = a[ok].rank().corr(b[ok].rank())
    return pd.Series(out)


def main():
    uni, fund, px = load()
    adj, close = px["adj"], px["close"]
    last_full = adj.index[-2]                       # the current month is partial
    adj, close = adj.loc[:last_full], close.loc[:last_full]
    pan = panel(uni, fund, {k: v.loc[:last_full] for k, v in px.items()})
    variants = {
        "SVS（自身 5 年＋同業，各半）": SParams(),
        "SVS 自身 3 年＋同業": SParams(own_months=36, own_min=24),
        "SVS 自身 10 年＋同業": SParams(own_months=120, own_min=36),
    }
    sc = {name: scores(pan, uni, prm) for name, prm in variants.items()}
    base = sc["SVS（自身 5 年＋同業，各半）"]
    sigs = {"SVS（自身 5 年＋同業，各半）": base["z"],
            "只看自身歷史（5 年）": base["z_own"], "只看同業": base["z_sector"],
            "SVS 自身 3 年＋同業": sc["SVS 自身 3 年＋同業"]["z"],
            "SVS 自身 10 年＋同業": sc["SVS 自身 10 年＋同業"]["z"],
            "原始盈餘殖利率（E/P，對照）": pan["ey"], "原始營收殖利率（S/P，對照）": pan["sy"]}
    sigs = {k: v.loc[START:] for k, v in sigs.items()}

    # ---- 1. distribution (vs index AFV v1, which is > 0 in 7 % of months since 1990)
    dist = []
    for name in ("SVS（自身 5 年＋同業，各半）", "只看自身歷史（5 年）", "只看同業"):
        z = sigs[name]
        n = z.notna().sum()
        ok = n >= 60
        share = (z > 0).sum() / n
        flips = (np.sign(z).diff().abs() == 2).sum() / (n / 12)
        dist.append({"signal": name, "stocks": int(ok.sum()), "median_share_cheap_side": share[ok].median(),
                     "p10_share": share[ok].quantile(0.1), "p90_share": share[ok].quantile(0.9),
                     "stocks_cheap_side_lt_15pct": (share[ok] < 0.15).mean(),
                     "median_sign_changes_per_year": flips[ok].median(),
                     "median_months_cheap_ge_075_per_year": ((z >= 0.75).sum() / (n / 12))[ok].median(),
                     "median_sd": z.std()[ok].median()})
    dist = pd.DataFrame(dist)
    dist.to_csv(OUT / "stock_distribution.csv", index=False)
    print(dist.round(3).T.to_string())

    # ---- 2. cross-sectional IC and quintile spread
    rows = []
    fr = {h: fwd_returns(adj, h).loc[START:] for h in (1, 3, 12, 36)}
    for name, z in sigs.items():
        r = {"signal": name}
        for h, f in fr.items():
            ic = ic_series(z, f)
            r[f"ic_{h}m"], r[f"ic_{h}m_t"] = ic.mean(), nw_t(ic, max(h, 3))
            r[f"ic_{h}m_share_pos"] = (ic > 0).mean()
        # monthly top-minus-bottom quintile, equal weight, next-month return
        q = []
        for t in z.index:
            a, b = z.loc[t], fr[1].loc[t]
            ok = a.notna() & b.notna()
            if ok.sum() < 100:
                continue
            rk = a[ok].rank(pct=True)
            q.append({"t": t, "top": b[ok][rk > 0.8].mean(), "bot": b[ok][rk <= 0.2].mean(), "all": b[ok].mean()})
        q = pd.DataFrame(q).set_index("t")
        ls = q["top"] - q["bot"]
        r["q5_minus_q1_ann"] = (1 + ls).prod() ** (12 / len(ls)) - 1
        r["q5_minus_q1_t"] = nw_t(ls, 3)
        r["q5_ann"], r["q1_ann"], r["all_ann"] = [(1 + q[c]).prod() ** (12 / len(q)) - 1 for c in ("top", "bot", "all")]
        for a_, b_ in (("2012", "2016"), ("2017", "2021"), ("2022", "2026")):
            s = ls.loc[a_:b_]
            r[f"ls_{a_}_{b_[2:]}"] = (1 + s).prod() ** (12 / len(s)) - 1 if len(s) else np.nan
        rows.append(r)
    cs = pd.DataFrame(rows)
    cs.to_csv(OUT / "stock_cross_section.csv", index=False)
    pd.set_option("display.width", 250)
    print(cs.round(3).T.to_string())

    # ---- 3. own-history time-series predictive power (excess over the universe average)
    r12 = fr[12]
    ex12 = r12.sub(r12.mean(axis=1), axis=0)
    ts = []
    for name in ("只看自身歷史（5 年）", "SVS（自身 5 年＋同業，各半）"):
        z = sigs[name]
        per = {}
        for tk in z.columns:
            d = pd.concat([z[tk], ex12[tk]], axis=1).dropna()
            if len(d) >= 60:
                per[tk] = d.iloc[:, 0].corr(d.iloc[:, 1], method="spearman")
        per = pd.Series(per)
        # pooled: bands of own z -> mean excess 12m return
        st = z.stack().rename("z").to_frame().join(ex12.stack().rename("ex")).dropna()
        b = pd.cut(st["z"], [-9, -1.5, -0.75, 0, 0.75, 1.5, 9], labels=["≤−1.5", "−1.5～−0.75", "−0.75～0", "0～0.75", "0.75～1.5", "≥1.5"])
        g = st.groupby(b, observed=True)["ex"].agg(["mean", "count"])
        ts.append({"signal": name, "stocks": len(per), "median_corr": per.median(), "share_corr_pos": (per > 0).mean(),
                   **{f"ex12_{k}": v for k, v in g["mean"].items()}, **{f"n_{k}": v for k, v in g["count"].items()}})
    ts = pd.DataFrame(ts)
    ts.to_csv(OUT / "stock_own_history.csv", index=False)
    print(ts.round(3).T.to_string())

    # ---- 4. trend x valuation at stock level
    sma = close.rolling(10).mean()
    up = (close > sma).loc[START:]
    lo12 = pd.concat([close.shift(-i) for i in range(1, 13)], keys=range(12)).groupby(level=1).min()
    fall = (lo12.loc[START:] / close.loc[START:] - 1)
    z = sigs["SVS（自身 5 年＋同業，各半）"]
    st = pd.DataFrame({"z": z.stack(), "up": up.stack(), "ex": ex12.stack(), "fall": fall.stack()}).dropna()
    st["band"] = pd.cut(st["z"], [-9, -0.75, 0.75, 9], labels=["偏貴以下", "合理", "偏便宜以上"])
    tv = st.groupby(["up", "band"], observed=True).agg(months=("ex", "size"), ex12=("ex", "mean"),
                                                        p_fall20=("fall", lambda s: (s <= -0.2).mean()))
    tv.to_csv(OUT / "stock_trend_x_value.csv")
    print(tv.round(3).to_string())

    # ---- current snapshot of the universe
    t = base["z"].dropna(how="all").index[-1]
    snap = pd.DataFrame({"z": base["z"].loc[t], "z_own": base["z_own"].loc[t], "z_sector": base["z_sector"].loc[t],
                         "pe": 1 / pan["ey"].loc[t].where(pan["ey"].loc[t] > 0)}).dropna(subset=["z"])
    sec = uni.assign(ticker=uni["ticker"].str.replace("-", ".")).drop_duplicates("ticker").set_index("ticker")["sector"]
    snap["sector"] = sec.reindex(snap.index)
    snap.sort_values("z").round(3).to_csv(OUT / "stock_scores_now.csv")
    print(t, "share of S&P 500 stocks on the cheap side now:", (snap["z"] > 0).mean().round(3))
    print(snap.groupby("sector")["z"].median().sort_values().round(2).to_string())

    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    sh = (sigs["SVS（自身 5 年＋同業，各半）"] > 0).sum() / sigs["SVS（自身 5 年＋同業，各半）"].notna().sum()
    ax[0].hist(sh[sigs["SVS（自身 5 年＋同業，各半）"].notna().sum() >= 60], bins=20, color="#2a7")
    ax[0].axvline(0.07, color="#c55", ls="--", label="index AFV v1 since 1990 (7%)")
    ax[0].set_title("Share of months each stock scores on the cheap side (z > 0)")
    ax[0].legend(fontsize=8)
    for tk, col in (("AAPL", "#333"), ("NVDA", "#2a7"), ("JPM", "#36c"), ("MSFT", "#d90")):
        if tk in base["z"]:
            s = base["z"][tk].loc[START:]
            ax[1].plot(s.index.to_timestamp(), s.values, lw=1, color=col, label=tk)
    ax[1].axhline(0, color="#888", lw=0.7)
    ax[1].legend(fontsize=8)
    ax[1].set_title("Single-stock valuation score (cheap > 0)")
    fig.tight_layout()
    fig.savefig(FIGS / "fig7_stock_scores.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    main()
