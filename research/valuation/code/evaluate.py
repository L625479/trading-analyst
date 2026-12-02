"""Evaluate the final AFV model (fixed parameters) and write tables, charts and
the current reading.

Run after build_data.py:   python evaluate.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import model
from model import FINAL, FINAL_MAPPING, Params, base_features, compute, load_panel, verdict
from backtest import drawdown_events, event_table, market, perf, predictive, weights
from forward import forward_reference, hist_real_eps_growth_10y

ROOT = Path(__file__).resolve().parent.parent
OUT, FIGS = ROOT / "output", ROOT / "figs"
P = lambda s: pd.Period(s, "M")  # noqa: E731

CAPE_P = Params("cape10", 0.0, 0, False)
ECY_P = Params("cape10", 1.0, 0, False)


def nw_t(x: pd.Series, lags: int = 12):
    """Annualised mean and Newey-West t-stat of a monthly series."""
    x = x.dropna()
    n, mu = len(x), x.mean()
    e = (x - mu).to_numpy()
    v = e @ e / n
    for l in range(1, lags + 1):
        v += 2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l]) / n
    return mu * 12, mu / np.sqrt(v / n)


def strat_returns(w, m):
    return w * m["r_eq"] + (1 - w) * m["r_cash"]


def main():
    OUT.mkdir(exist_ok=True)
    FIGS.mkdir(exist_ok=True)
    p = load_panel()
    f = base_features(p)
    m = market(f, p, FINAL_MAPPING["trend_months"])
    last = m["r_eq"].last_valid_index()
    k, wmin, lam = FINAL_MAPPING["k"], FINAL_MAPPING["wmin"], FINAL_MAPPING["lam"]

    afv = compute(f, FINAL)
    z = afv["z"]
    z_cape = compute(f, CAPE_P)["z"]
    z_ecy = compute(f, ECY_P)["z"]
    fref = forward_reference(f)
    afv.join(f[["price", "r_real", "buffett_live"]]).join(fref).to_csv(OUT / "afv_monthly.csv")

    one = pd.Series(1.0, index=m.index)
    trend_only = pd.Series(np.where(m["trend_up"], 1.0, wmin), index=m.index)
    strategies = {
        "買進持有": one,
        "只看趨勢（10 個月線）": trend_only,
        "只看估值（AFV，不看趨勢）": weights(z, m["trend_up"], k, wmin, 1.0),
        "估值×趨勢（AFV）": weights(z, m["trend_up"], k, wmin, lam),
        "估值×趨勢（CAPE 擴張視窗）": weights(z_cape, m["trend_up"], k, wmin, lam),
        "估值×趨勢（ECY 擴張視窗）": weights(z_ecy, m["trend_up"], k, wmin, lam),
    }
    periods = {"1934–2026 全期": (P("1934-01"), last), "1934–1979 訓練": (P("1934-01"), P("1979-12")),
               "1980–2026 測試": (P("1980-01"), last), "1934–1959": (P("1934-01"), P("1959-12")),
               "1960–1979": (P("1960-01"), P("1979-12")), "1980–1999": (P("1980-01"), P("1999-12")),
               "2000–2026": (P("2000-01"), last)}
    rows = []
    for sn, w in strategies.items():
        for pn, (lo, hi) in periods.items():
            rows.append({"strategy": sn, "period": pn, **perf(w, m, lo, hi)})
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "final_strategies.csv", index=False)
    piv = res.pivot_table(index="strategy", columns="period", values=["cagr", "mdd", "sharpe"], sort=False)
    print(piv.round(3).to_string())

    # significance of active returns
    sig = []
    r_afv = strat_returns(strategies["估值×趨勢（AFV）"], m)
    for ref in ["買進持有", "只看趨勢（10 個月線）", "估值×趨勢（CAPE 擴張視窗）", "只看估值（AFV，不看趨勢）"]:
        r_ref = strat_returns(strategies[ref], m)
        for pn in ["1934–2026 全期", "1980–2026 測試"]:
            lo, hi = periods[pn]
            mu, t = nw_t((r_afv - r_ref).loc[lo:hi])
            sig.append({"vs": ref, "period": pn, "active_ann": mu, "nw_t": t})
    sig = pd.DataFrame(sig)
    sig.to_csv(OUT / "significance.csv", index=False)
    print(sig.round(3).to_string())

    # conditional forward returns: trend state x valuation bucket
    price, div = f["price"], p["div"].ffill()
    lg = np.log((price.shift(-1) + div / 12) / price)
    fwd = {h: np.expm1(lg.rolling(h).sum().shift(-h + 1)) for h in (3, 6, 12)}
    fmin = pd.concat([price.shift(-i) for i in range(1, 13)], axis=1).min(axis=1) / price - 1
    d = pd.DataFrame({"z": z, "trend": np.where(m["trend_up"], "趨勢向上", "趨勢向下"),
                      "r3": fwd[3], "r6": fwd[6], "r12": fwd[12], "dd12": fmin}).loc["1934":].dropna()
    d["bucket"] = pd.cut(d["z"], [-99, -1.5, -0.75, 0.75, 1.5, 99],
                         labels=["極貴 ≤-1.5", "偏貴 -1.5~-0.75", "合理 -0.75~0.75", "偏便宜 0.75~1.5", "便宜 ≥1.5"])
    cond = d.groupby(["trend", "bucket"], observed=True).agg(
        months=("z", "size"), fwd3=("r3", "mean"), fwd6=("r6", "mean"), fwd12=("r12", "mean"),
        fwd12_median=("r12", "median"), p_fall10=("dd12", lambda x: (x <= -0.10).mean()),
        p_fall20=("dd12", lambda x: (x <= -0.20).mean()))
    cond.to_csv(OUT / "conditional_trend_x_valuation.csv")
    print(cond.round(3).to_string())

    # bear-market events
    ev = drawdown_events(f["price"].loc["1927-12":])
    et = event_table(z, f["price"], ev)
    et_c = event_table(z_cape, f["price"], ev)
    et.to_csv(OUT / "events_afv.csv", index=False)
    et_c.to_csv(OUT / "events_cape.csv", index=False)
    # exposure of the strategy at each peak / trough
    w_afv = strategies["估值×趨勢（AFV）"]
    et["w_at_trough"] = [w_afv.get(P(t), np.nan) for t in et["trough"]]
    et["min_w_in_bear"] = [w_afv.loc[P(a):P(b)].min() for a, b in zip(et["peak"], et["trough"])]
    et.to_csv(OUT / "events_afv.csv", index=False)
    print(et.round(2).to_string())

    # predictive power (Spearman with forward real returns)
    cape = p["cape_shiller"]
    zs = {"AFV 綜合": z, "AFV 盈餘鏡頭": afv["z_earn"], "AFV 巴菲特鏡頭": afv["z_buffett"],
          "CAPE（擴張視窗）": z_cape, "ECY（擴張視窗）": z_ecy,
          "CAPE（全樣本，含未來資訊）": -(cape - cape.median()) / cape.std()}
    pr = predictive(zs, p, f)
    pr.to_csv(OUT / "predictive_spearman.csv", index=False)
    print(pr.pivot_table(index="signal", columns=["period", "horizon_m"], values="spearman").round(2).to_string())

    # how often each model says "expensive" / "cheap", by decade
    zz = pd.DataFrame({"AFV": z, "CAPE": z_cape, "ECY": z_ecy}).loc["1930":]
    dec = zz.index.year // 10 * 10
    share = pd.concat({"偏貴以上(z≤-0.75)": zz.le(-0.75).groupby(dec).mean(),
                       "偏便宜以上(z≥0.75)": zz.ge(0.75).groupby(dec).mean()}, axis=1)
    share.to_csv(OUT / "verdict_share_by_decade.csv")
    print(share.round(2).to_string())

    # sensitivity (one change at a time from the final setup)
    sens = []

    def run(label, prm=FINAL, kk=k, ww=wmin, ll=lam, tm=10, eps_lag=None):
        if eps_lag is not None:
            old = model.EPS_LAG
            model.EPS_LAG = eps_lag
            model._TREND_CACHE.clear()
            ff = base_features(p)
            model.EPS_LAG = old
        else:
            ff = f
        zz_ = compute(ff, prm)["z"]
        mm = market(ff, p, tm)
        w = weights(zz_, mm["trend_up"], kk, ww, ll)
        for pn in ["1934–2026 全期", "1980–2026 測試"]:
            lo, hi = periods[pn]
            sens.append({"change": label, "period": pn, **perf(w, mm, lo, hi)})

    run("最終設定")
    for tm in (6, 8, 12):
        run(f"趨勢均線 {tm} 個月", tm=tm)
    run("盈餘發布延遲 6 個月", eps_lag=6)
    model._TREND_CACHE.clear()
    for a in (20, 40):
        run(f"錨定視窗 {a} 年", prm=Params(FINAL.earn, FINAL.beta, a, FINAL.use_buffett))
    for kk in (0.5, 2.0):
        run(f"減碼斜率 k={kk}", kk=kk)
    run("最低持股 30%", ww=0.3)
    run("趨勢向上時容忍度 lam=0.25", ll=0.25)
    run("盈餘鏡頭用 CAPE 10 年平均", prm=Params("cape10", FINAL.beta, 30, True))
    run("不含巴菲特鏡頭", prm=Params(FINAL.earn, FINAL.beta, 30, False))
    sens = pd.DataFrame(sens)
    sens.to_csv(OUT / "sensitivity.csv", index=False)
    print(sens.round(3).to_string())

    # current reading
    t = z.last_valid_index()
    cur = {
        "as_of_month": str(t), "sp500_close": float(f["price"][t]),
        # 2026-12-02 user decision: "expensive or not" = earnings lens; combined z = bubble risk (exposure cuts)
        "z": float(z[t]), "verdict": verdict(float(z[t])), "z_role": "bubble_risk (exposure cuts only)",
        "z_earn": float(afv["z_earn"][t]), "verdict_earn": verdict(float(afv["z_earn"][t])),
        "z_earn_role": "valuation verdict shown in reports",
        "z_buffett": float(afv["z_buffett"][t]),
        "fair_value_earn": float(afv["fair_value"][t]), "fair_value_buffett": float(afv["fair_value_buffett"][t]),
        "fair_value_combined": float(afv["fair_value_combined"][t]),
        "premium_combined": float(afv["premium_combined"][t]),
        "trend_up_10m": bool(m["trend_up"][t]),
        "price_vs_10m_avg": float(f["price"][t] / f["price"].rolling(10).mean()[t] - 1),
        "backtest_weight_valuation_x_trend": float(w_afv[t]),
        "real_10y_proxy": float(f["r_real"][t]), "buffett_live": float(f["buffett_live"][t]),
        # forward reference (REPORT §12): context for reports, not part of z
        "forward": {"implied_real_eps_growth": float(fref["fwd_implied_growth"][t]),
                    "hist_median_10y_real_eps_growth": hist_real_eps_growth_10y(f),
                    "recent_10y_real_eps_growth": float(fref["fwd_g_recent10"][t]),
                    "exp_real_return_no_extrapolation": float(fref["fwd_exp_real_return"][t]),
                    "erp_no_extrapolation": float(fref["fwd_erp"][t]),
                    "assumptions": {"payout": 0.6, "required_erp": 0.035, "long_run_growth": 0.02}},
        "inputs": {"eps_ttm_used": float(f["eps"][t]), "eps_month": str(t - model.EPS_LAG),
                   "gs10": float(f["gs10"][t]), "cape_shiller": float(p["cape_shiller"][t])},
    }
    json.dump(cur, open(OUT / "current.json", "w"), indent=2, ensure_ascii=False)
    print(json.dumps(cur, indent=1, ensure_ascii=False))
    hist = afv[["z", "z_earn", "z_buffett", "fair_value_combined", "premium_combined"]].loc["2025-01":].round(3)
    hist.to_csv(OUT / "recent_readings.csv")

    charts(f, afv, z_cape, strategies, m, cond)


def charts(f, afv, z_cape, strategies, m, cond):
    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK TC", "Noto Sans CJK JP", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    # Fig 1: price + scores
    fig, ax = plt.subplots(2, 1, figsize=(12, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1.3]})
    s = f["price"].loc["1934":]
    x = s.index.to_timestamp()
    ax[0].semilogy(x, s.values, color="#333", lw=1)
    ax[0].plot(x, afv["fair_value_combined"].loc["1934":].values, color="#2a7", lw=1, label="AFV fair value")
    ax[0].legend(loc="upper left")
    ax[0].set_title("S&P 500 (log) and AFV valuation score")
    zz = afv["z"].loc["1934":]
    ax[1].plot(x, zz.values, color="#2a7", lw=1.2, label="AFV z (cheap > 0)")
    ax[1].plot(x, z_cape.loc["1934":].values, color="#c55", lw=0.8, alpha=0.7, label="CAPE z, expanding anchor")
    for y in (-1.5, -0.75, 0.75, 1.5):
        ax[1].axhline(y, color="#999", lw=0.5, ls="--")
    ax[1].legend(loc="lower left", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGS / "fig1_afv_score.png", dpi=110)
    plt.close(fig)

    # Fig 2: equity curves
    fig, ax = plt.subplots(figsize=(12, 5))
    for name, color in [("買進持有", "#333"), ("只看趨勢（10 個月線）", "#888"), ("只看估值（AFV，不看趨勢）", "#c90"),
                        ("估值×趨勢（AFV）", "#2a7"), ("估值×趨勢（CAPE 擴張視窗）", "#c55")]:
        w = strategies[name]
        r = (w * m["r_eq"] + (1 - w) * m["r_cash"]).loc["1934":].dropna()
        en = {"買進持有": "Buy & hold", "只看趨勢（10 個月線）": "Trend only", "只看估值（AFV，不看趨勢）": "Valuation only",
              "估值×趨勢（AFV）": "AFV x trend", "估值×趨勢（CAPE 擴張視窗）": "CAPE x trend"}[name]
        ax.semilogy(r.index.to_timestamp(), (1 + r).cumprod().values, label=en, color=color, lw=1.2)
    ax.legend()
    ax.set_title("Growth of $1, 1934-2026 (monthly, total return, cash = T-bill)")
    fig.tight_layout()
    fig.savefig(FIGS / "fig2_equity_curves.png", dpi=110)
    plt.close(fig)

    # Fig 3: conditional table
    c = cond.reset_index()
    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    labels = ["<=-1.5", "-1.5~-0.75", "-0.75~0.75", "0.75~1.5", ">=1.5"]
    for i, (tr, col) in enumerate([("趨勢向上", "#2a7"), ("趨勢向下", "#c55")]):
        cc = c[c["trend"] == tr]
        xs = np.arange(len(cc)) + (i - 0.5) * 0.38
        en = "trend up" if tr == "趨勢向上" else "trend down"
        ax[0].bar(xs, cc["fwd12"].values * 100, width=0.38, color=col, label=en)
        ax[1].bar(xs, cc["p_fall20"].values * 100, width=0.38, color=col, label=en)
    for a, t in zip(ax, ["Mean next-12m total return (%)", "P(fall >= 20% within 12m) (%)"]):
        a.set_xticks(range(5))
        a.set_xticklabels(labels)
        a.set_xlabel("AFV z bucket (expensive <-> cheap)")
        a.set_title(t)
        a.legend()
    fig.tight_layout()
    fig.savefig(FIGS / "fig3_trend_x_valuation.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    main()
