"""Forward-looking valuation without a historical-multiple anchor (2026-12-02 follow-up).

The user's concern: today's index is made of companies (and business models,
e.g. AI) that did not exist 30 years ago, so "compared with the last 30 years"
may not say much about today's value.  Here valuation is judged by what the
market *offers going forward*, built only from current inputs:

    expected real return  ER = payout x E_now / P  +  g_fwd
    forward risk premium  ERP = ER - real 10y yield

  E_now : current earning power = value today of a log-linear fit to the last
          `e_years` of real EPS (TTM if e_years == 0)
  g_fwd : expected real EPS growth over the next 10 years: recent growth
          (slope of the last `g_years` of real EPS, clipped to [-2%, +8%])
          fading linearly to a long-run 2% -> average = (g_recent + 2%) / 2
  payout: share of earnings paid out (dividends + buybacks); fixed 0.6, a
          theory input, because buyback history is not available for free.

No past valuation level enters the score.  The only judgement is the
*required* premium: z_fwd = (ERP - erp_req) / 1%, so z = 0 means "the market
offers exactly the required premium".  erp_req is a theory input (3.5% by
default; long-run equity premium estimates are mostly 3-5%), tested 3-4.5%.

Run:  python forward.py   -> ../output/forward_*.csv, ../figs/fig5_forward.png
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from model import FINAL, FINAL_MAPPING, _rolling_trend_now, base_features, compute, load_panel
from backtest import drawdown_events, market, perf, predictive, weights

ROOT = Path(__file__).resolve().parent.parent
OUT, FIGS = ROOT / "output", ROOT / "figs"
P = lambda s: pd.Period(s, "M")  # noqa: E731
G_LT = 0.02


@dataclass(frozen=True)
class Fwd:
    e_years: int = 5        # window for current earning power (0 = TTM)
    g_years: int = 10       # window for recent growth
    payout: float = 0.6
    erp_req: float = 0.035
    g_cap: float = 0.08
    g_mode: str = "fade"    # fade: recent growth fading to 2%; lt: no extrapolation, growth = 2%

    def label(self):
        e = "TTM" if self.e_years == 0 else f"E{self.e_years}y"
        g = "g=2%" if self.g_mode == "lt" else f"g{self.g_years}y"
        return f"{e}|{g}|po{self.payout}|req{self.erp_req * 100:.1f}%"


def _slope(log_s: pd.Series, years: int) -> pd.Series:
    n = years * 12
    x = np.arange(n, dtype=float)
    xm, sxx = x.mean(), ((x - x.mean()) ** 2).sum()
    y = log_s.to_numpy()
    out = np.full(len(y), np.nan)
    for i in range(n - 1, len(y)):
        w = y[i - n + 1 : i + 1]
        if not np.isnan(w).any():
            out[i] = ((x - xm) * (w - w.mean())).sum() / sxx * 12   # per year
    return pd.Series(out, index=log_s.index)


def forward_score(f: pd.DataFrame, q: Fwd) -> pd.DataFrame:
    re = f["real_eps"].clip(lower=1e-6)
    lre = np.log(re)
    e_now = re if q.e_years == 0 else np.exp(_rolling_trend_now(lre, q.e_years))
    g_rec = np.expm1(_slope(lre, q.g_years)).clip(-0.02, q.g_cap)
    g_fwd = (g_rec + G_LT) / 2 if q.g_mode == "fade" else pd.Series(G_LT, index=f.index)
    ey = e_now / f["real_price"]
    er = q.payout * ey + g_fwd
    erp = er - f["r_real"]
    out = pd.DataFrame({"ey_now": ey, "g_recent": g_rec, "g_fwd": g_fwd, "exp_real_return": er,
                        "erp_fwd": erp, "z": (erp - q.erp_req) / 0.01})
    # price at which the market would offer exactly the required premium
    req_ey = (q.erp_req + f["r_real"] - g_fwd) / q.payout
    out["fair_value_fwd"] = (e_now * f["cpi"]) / req_ey.where(req_ey > 0.01)
    return out


def forward_reference(f: pd.DataFrame, payout: float = 0.6, erp_req: float = 0.035) -> pd.DataFrame:
    """Forward reference shown next to AFV in reports (user's choice 2026-12-02); not part of the score.

    fwd_implied_growth : real EPS growth per year the price needs to deliver the required premium
    fwd_exp_real_return: expected real return if current earning power persists and growth = 2%
    fwd_erp            : that return minus the real 10y yield
    fwd_g_recent10     : last 10 years' real EPS growth (for comparison only; it does not predict the next 10)
    """
    o = forward_score(f, Fwd(g_mode="lt", payout=payout, erp_req=erp_req))
    return pd.DataFrame({
        "fwd_implied_growth": f["r_real"] + erp_req - payout * o["ey_now"],
        "fwd_exp_real_return": o["exp_real_return"],
        "fwd_erp": o["erp_fwd"],
        "fwd_g_recent10": o["g_recent"],
    })


def hist_real_eps_growth_10y(f: pd.DataFrame, start: str = "1934") -> float:
    """Median realised 10-year real EPS growth (per year) since `start`."""
    g = np.expm1(np.log(f["real_eps"].shift(-120) / f["real_eps"]) / 10)
    return float(g.loc[start:].dropna().median())


VARIANTS = {
    "前瞻 基準（E5、g10、配發 0.6、要求溢酬 3.5%）": Fwd(),
    "前瞻 用 TTM 盈餘": Fwd(e_years=0),
    "前瞻 E10、g10": Fwd(e_years=10),
    "前瞻 g 用 5 年": Fwd(g_years=5),
    "前瞻 g 用 20 年": Fwd(g_years=20),
    "前瞻 要求溢酬 3%": Fwd(erp_req=0.03),
    "前瞻 要求溢酬 4%": Fwd(erp_req=0.04),
    "前瞻 要求溢酬 4.5%": Fwd(erp_req=0.045),
    "前瞻 配發 0.5": Fwd(payout=0.5),
    "前瞻 配發 0.7": Fwd(payout=0.7),
    "前瞻 不外推成長（成長 2%、要求 3.5%）": Fwd(g_mode="lt"),
    "前瞻 不外推成長（成長 2%、要求 4.5%）": Fwd(g_mode="lt", erp_req=0.045),
    "前瞻 不外推成長、TTM（要求 4.5%）": Fwd(g_mode="lt", e_years=0, erp_req=0.045),
}


def main():
    p = load_panel()
    f = base_features(p)
    m = market(f, p, FINAL_MAPPING["trend_months"])
    last = m["r_eq"].last_valid_index()
    k, wmin, lam = FINAL_MAPPING["k"], FINAL_MAPPING["wmin"], FINAL_MAPPING["lam"]
    ev = [e for e in drawdown_events(f["price"].loc["1927-12":]) if e[0] >= P("1934-01")]
    price, div = f["price"], p["div"].ffill()
    lg = np.log((price.shift(-1) + div / 12) / price)
    fwd12 = np.expm1(lg.rolling(12).sum().shift(-11))
    fmin = pd.concat([price.shift(-i) for i in range(1, 13)], axis=1).min(axis=1) / price - 1

    v1 = compute(f, FINAL)
    from dataclasses import replace as rp
    short10 = compute(f, rp(FINAL, anchor_years=10, scale_years=30))
    zs = {"AFV 30 年（原版）": v1["z"], "AFV 10 年": short10["z"]}
    details = {}
    for name, q in VARIANTS.items():
        o = forward_score(f, q)
        zs[name] = o["z"]
        details[name] = o
    base = details["前瞻 基準（E5、g10、配發 0.6、要求溢酬 3.5%）"]
    # hybrids: forward lens + AFV
    zs["混合：前瞻 + AFV 30 年（平均）"] = pd.concat([base["z"], v1["z"]], axis=1).mean(axis=1).where(v1["z"].notna())
    zs["混合：前瞻 + AFV 巴菲特鏡頭"] = pd.concat([base["z"], v1["z_buffett"]], axis=1).mean(axis=1, skipna=True)
    lt = details["前瞻 不外推成長（成長 2%、要求 3.5%）"]
    zs["混合：前瞻不外推 + AFV 30 年（平均）"] = pd.concat([lt["z"], v1["z"]], axis=1).mean(axis=1).where(v1["z"].notna())

    rows = []
    for name, z in zs.items():
        z = z.where(z.index >= P("1934-01"))
        r = {"variant": name}
        w = weights(z, m["trend_up"], k, wmin, lam)
        for tag, (lo, hi) in (("full", (P("1934-01"), last)), ("train", (P("1934-01"), P("1979-12"))),
                              ("test", (P("1980-01"), last)), ("p1990", (P("1990-01"), last))):
            s = perf(w, m, lo, hi)
            r[f"{tag}_cagr"], r[f"{tag}_mdd"], r[f"{tag}_sharpe"] = s["cagr"], s["mdd"], s["sharpe"]
        d = pd.DataFrame({"z": z, "up": m["trend_up"], "r": fwd12, "dd": fmin}).loc["1934":].dropna()
        dn = d[~d["up"]]
        rich, ok = dn[dn["z"] <= -0.75], dn[dn["z"] > -0.75]
        r["down_rich_months"] = len(rich)
        r["down_rich_p20"], r["down_ok_p20"] = (rich["dd"] <= -0.2).mean(), (ok["dd"] <= -0.2).mean()
        r["share_rich_all"] = (z.loc["1934":] <= -0.75).mean()
        for a, b in (("1990", "1999"), ("2010", "2019"), ("2020", "2026")):
            r[f"share_rich_{a[:3]}0s"] = (z.loc[a:b] <= -0.75).mean()
        tz = [z.get(t, np.nan) for _, t, _ in ev]
        r["troughs_fair"] = f"{sum(x >= 0 for x in tz)}/{len(tz)}"
        post = [z.get(t, np.nan) for pk, t, _ in ev if pk >= P("1990-01")]
        r["troughs_fair_post1990"] = f"{sum(x >= 0 for x in post)}/{len(post)}"
        pk = [z.get(a, np.nan) for a, _, _ in ev]
        r["peaks_rich"] = f"{sum(x <= -0.75 for x in pk)}/{len(pk)}"
        r["now_z"] = z.dropna().iloc[-1]
        rows.append(r)
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "forward_compare.csv", index=False)
    print(res.round(3).to_string())

    pr = predictive(zs, p, f)
    pr.to_csv(OUT / "forward_predictive.csv", index=False)
    piv = pr.pivot_table(index="signal", columns=["period", "horizon_m"], values="spearman", sort=False)
    piv.to_csv(OUT / "forward_predictive_pivot.csv")
    print(piv.round(2).to_string())

    t = base["z"].last_valid_index()
    snap = base.loc["2025-01":].copy()
    snap = snap.join(lt.loc["2025-01":].add_suffix("_nogrowth"))
    snap["afv30_z"] = v1["z"]
    snap.round(4).to_csv(OUT / "forward_recent.csv")
    hist = pd.DataFrame({k_: base.loc[k_] for k_ in
                         [P(x) for x in ("1929-09", "1966-01", "1973-01", "1982-07", "1987-08", "1999-12",
                                         "2002-09", "2007-10", "2009-02", "2020-02", "2021-12", "2022-09", str(t))]}).T
    hist["z_nogrowth"] = [lt["z"][i] for i in hist.index]
    hist["exp_real_return_nogrowth"] = [lt["exp_real_return"][i] for i in hist.index]
    hist["afv30_z"] = [v1["z"][i] for i in hist.index]
    hist["sp500"] = [f["price"][i] for i in hist.index]
    # reverse view: real EPS growth the price implies, given the required premium (payout 0.6, req 3.5%)
    g_star = f["r_real"] + 0.035 - 0.6 * base["ey_now"]
    hist["implied_growth"] = [g_star[i] for i in hist.index]
    # does recent growth predict the next 10 years of real EPS growth?  (it is what extrapolation assumes)
    g_next = np.expm1(np.log(f["real_eps"].shift(-120) / f["real_eps"]) / 10)
    gp = pd.DataFrame({"implied_growth": g_star, "g_recent10": base["g_recent"], "g_next10": g_next}).loc["1934":].dropna()
    gp.corr(method="spearman").round(3).to_csv(OUT / "forward_growth_persistence.csv")
    print(gp.corr(method="spearman").round(2), gp.describe().round(3), sep="\n")
    hist.round(4).to_csv(OUT / "forward_key_dates.csv")
    print(hist.round(3).to_string())

    fig, ax = plt.subplots(2, 1, figsize=(12, 7), sharex=True)
    s = base.loc["1950":]
    x = s.index.to_timestamp()
    ax[0].plot(x, s["exp_real_return"] * 100, color="#2a7", lw=1.1, label="expected real return (payout x E/P + growth)")
    ax[0].plot(x, f["r_real"].loc["1950":] * 100, color="#555", lw=0.9, label="real 10y yield")
    ax[0].plot(x, s["g_recent"] * 100, color="#d90", lw=0.8, alpha=0.8, label="recent 10y real EPS growth")
    ax[0].legend(fontsize=8)
    ax[0].set_ylabel("%")
    ax[0].set_title("Forward-looking view: what the market offers from here")
    ax[1].plot(x, s["z"], color="#2a7", lw=1.1, label="forward z, recent growth extrapolated")
    ax[1].plot(x, lt["z"].loc["1950":], color="#c55", lw=0.9, label="forward z, no growth extrapolation (g = 2%)")
    ax[1].plot(x, v1["z"].loc["1950":], color="#333", lw=0.9, alpha=0.7, label="AFV 30y z (v1)")
    for y in (-1.5, -0.75, 0.75, 1.5):
        ax[1].axhline(y, color="#bbb", lw=0.5, ls="--")
    ax[1].legend(fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(FIGS / "fig5_forward.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    main()
