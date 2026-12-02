"""Why is the index AFV z below zero most of the time since 1990, and can it be re-centred
without losing the drawdown protection?  (2026-12-02 follow-up 3)

The user: "in 30 years z > 0 only three times, and those were the big drawdowns; as a
trader I need a score that moves around zero".  Variants change only how the gap is
measured (centre / scale / lens weights); inputs are the same as AFV v1.

Run:  python calibrate.py   -> ../output/calib_*.csv, ../figs/fig6_calibration.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from model import FINAL, FINAL_MAPPING, base_features, compute, load_panel, normalised_real_eps
from backtest import drawdown_events, market, perf, predictive, weights

ROOT = Path(__file__).resolve().parent.parent
OUT, FIGS = ROOT / "output", ROOT / "figs"
P = lambda s: pd.Period(s, "M")  # noqa: E731


def rolling_trend_center(s: pd.Series, years: int, min_years: int = 15) -> pd.Series:
    """Value at t of an OLS line fitted to s over the trailing window (NaNs skipped)."""
    n, nmin = years * 12, min_years * 12
    v = s.to_numpy()
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        lo = max(0, i - n + 1)
        w = v[lo : i + 1]
        x = np.arange(len(w), dtype=float)
        ok = ~np.isnan(w)
        if ok.sum() < nmin or np.isnan(v[i]):
            continue
        b, a = np.polyfit(x[ok], w[ok], 1)
        out[i] = a + b * x[-1]
    return pd.Series(out, index=s.index)


def gaps(f: pd.DataFrame, years: int = 30):
    """The two raw gaps AFV uses: earnings excess yield x and log Buffett ratio."""
    en = normalised_real_eps(f, FINAL.earn)
    x = en / f["real_price"] - FINAL.beta * f["r_real"]
    lb = np.log(f["buffett_live"])
    return x, lb


def z_median(s, years, sign=1, min_years=15):
    med = s.rolling(years * 12, min_periods=min_years * 12).median()
    sd = s.rolling(years * 12, min_periods=min_years * 12).std()
    return sign * (s - med) / sd


def z_detrend(s, years, sign=1, min_years=15):
    c = rolling_trend_center(s, years, min_years)
    r = s - c
    sd = r.rolling(years * 12, min_periods=min_years * 12).std()
    return sign * r / sd


def z_pct(s, years, sign=1, min_years=15):
    """Rolling percentile of the current value in its window, mapped to a normal score."""
    from scipy.stats import norm
    n = years * 12
    pr = s.rolling(n, min_periods=min_years * 12).apply(lambda w: (w[:-1] < w[-1]).mean() + 0.5 * (w[:-1] == w[-1]).mean(), raw=True)
    return sign * pd.Series(norm.ppf(pr.clip(0.02, 0.98)), index=s.index)


def variants(f):
    x, lb = gaps(f)
    v1 = compute(f, FINAL)
    out = {"V1 原版（中位數錨、兩鏡頭平均）": v1["z"]}
    ze_d, zb_d = z_detrend(x, 30), z_detrend(lb, 30, sign=-1, min_years=10)
    ze_m, zb_m = z_median(x, 30), z_median(lb, 30, sign=-1, min_years=10)
    avg = lambda a, b: pd.concat([a, b], axis=1).mean(axis=1, skipna=True).where(a.notna())  # noqa: E731
    out["A 兩鏡頭都去趨勢（30 年趨勢線當中心）"] = avg(ze_d, zb_d)
    out["B 只把巴菲特鏡頭去趨勢"] = avg(ze_m, zb_d)
    out["C 只用盈餘鏡頭（中位數錨）"] = ze_m
    out["D 盈餘 2/3＋巴菲特去趨勢 1/3"] = (2 * ze_m + zb_d.fillna(ze_m)) / 3
    out["E 30 年百分位（兩鏡頭）"] = avg(z_pct(x, 30), z_pct(lb, 30, sign=-1, min_years=10))
    # F: split into slow (regime) + fast (cycle) part: deviation of V1 from its own 5y mean
    zf = v1["z"] - v1["z"].rolling(60, min_periods=36).mean()
    out["F 短週期：V1 減去自身 5 年平均"] = zf / zf.rolling(360, min_periods=120).std()
    out["G 只用盈餘鏡頭（去趨勢）"] = ze_d
    return out, v1, (ze_m, zb_m, ze_d, zb_d)


def crossings(z: pd.Series, lo: str, thr: float = 0.0, gap: int = 6) -> int:
    """Number of distinct up-crossings of `thr` (a new one needs `gap` months below first)."""
    s = z.loc[lo:].dropna()
    n, below = 0, 0
    for v in s:
        if v < thr:
            below += 1
        else:
            if below >= gap:
                n += 1
            below = 0
    return n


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

    zs, v1, parts = variants(f)
    ze_m, zb_m, ze_d, zb_d = parts

    # diagnosis: how each lens sits since 1990, and the drift of the raw gaps
    diag = pd.DataFrame({"z_earn_median": ze_m, "z_buffett_median": zb_m, "z_v1": v1["z"],
                         "z_earn_detrend": ze_d, "z_buffett_detrend": zb_d})
    dd = []
    for a, b in (("1934", "1959"), ("1960", "1989"), ("1990", "2026"), ("2010", "2026")):
        s = diag.loc[a:b]
        dd.append({"period": f"{a}-{b}", **{f"{c}_mean": s[c].mean() for c in s},
                   **{f"{c}_share_pos": (s[c] > 0).mean() for c in s}})
    diag_t = pd.DataFrame(dd)
    diag_t.to_csv(OUT / "calib_diagnosis.csv", index=False)
    print(diag_t.round(2).T.to_string())

    rows = []
    for name, z in zs.items():
        z = z.where(z.index >= P("1934-01"))
        r = {"variant": name}
        w = weights(z, m["trend_up"], k, wmin, lam)
        for tag, (lo, hi) in (("full", (P("1934-01"), last)), ("test", (P("1980-01"), last)),
                              ("p1990", (P("1990-01"), last))):
            s = perf(w, m, lo, hi)
            r[f"{tag}_cagr"], r[f"{tag}_mdd"], r[f"{tag}_sharpe"] = s["cagr"], s["mdd"], s["sharpe"]
        zz = z.loc["1990":].dropna()
        r["share_pos_1990"] = (zz > 0).mean()
        r["share_fair_or_cheap_1990"] = (zz > -0.75).mean()
        r["share_rich_1990"] = (zz <= -0.75).mean()
        r["mean_1990"], r["sd_1990"] = zz.mean(), zz.std()
        r["upcross0_1990"] = crossings(z, "1990")
        r["upcross_m075_1990"] = crossings(z, "1990", -0.75)
        d = pd.DataFrame({"z": z, "up": m["trend_up"], "r": fwd12, "dd": fmin}).loc["1934":].dropna()
        dn = d[~d["up"]]
        rich, ok = dn[dn["z"] <= -0.75], dn[dn["z"] > -0.75]
        r["down_rich_p20"], r["down_ok_p20"] = (rich["dd"] <= -0.2).mean(), (ok["dd"] <= -0.2).mean()
        r["down_rich_fwd12"], r["down_ok_fwd12"] = rich["r"].mean(), ok["r"].mean()
        # z > 0 as a "buy" signal: forward 12m return and P(fall 20%) when z > 0 vs <= 0, all months
        d1 = d.loc["1990":]
        r["pos_fwd12_1990"], r["neg_fwd12_1990"] = d1[d1["z"] > 0]["r"].mean(), d1[d1["z"] <= 0]["r"].mean()
        tz = [z.get(t, np.nan) for _, t, _ in ev]
        r["troughs_fair"] = f"{sum(x >= 0 for x in tz)}/{len(tz)}"
        pk = [z.get(a, np.nan) for a, _, _ in ev]
        r["peaks_rich"] = f"{sum(x <= -0.75 for x in pk)}/{len(pk)}"
        r["now_z"] = z.dropna().iloc[-1]
        rows.append(r)
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "calib_compare.csv", index=False)
    pd.set_option("display.width", 250)
    print(res.round(3).T.to_string())

    pr = predictive(zs, p, f)
    piv = pr.pivot_table(index="signal", columns=["period", "horizon_m"], values="spearman", sort=False)
    piv.to_csv(OUT / "calib_predictive_pivot.csv")
    print(piv[["1934-2026", "1990-2026"]].round(2).to_string())

    pd.DataFrame(zs).loc["1990":].round(3).to_csv(OUT / "calib_monthly.csv")

    # role split: earnings lens as the user-facing score, by trend state and band
    bands = [(-9, -1.5, "極貴"), (-1.5, -0.75, "偏貴"), (-0.75, 0, "合理偏貴"), (0, 0.75, "合理偏便宜"),
             (0.75, 1.5, "偏便宜"), (1.5, 9, "便宜")]
    ct = []
    for per in ("1934", "1990"):
        d = pd.DataFrame({"z": ze_m, "up": m["trend_up"], "r": fwd12, "dd": fmin, "zb": zb_m}).loc[per:].dropna(subset=["z", "r", "dd"])
        for up in (True, False):
            for lo, hi, nm in bands:
                s = d[(d["up"] == up) & (d["z"] > lo) & (d["z"] <= hi)]
                if len(s):
                    ct.append({"since": per, "trend": "向上" if up else "向下", "band": nm, "months": len(s),
                               "fwd12": s["r"].mean(), "p_fall20": (s["dd"] <= -0.2).mean(),
                               "buffett_rich_share": (s["zb"] <= -0.75).mean()})
    ct = pd.DataFrame(ct)
    ct.to_csv(OUT / "calib_earn_lens_bands.csv", index=False)
    print(ct.round(3).to_string())
    plot(zs, ["V1 原版（中位數錨、兩鏡頭平均）", "C 只用盈餘鏡頭（中位數錨）", "A 兩鏡頭都去趨勢（30 年趨勢線當中心）"])
    return zs, v1


EN = {"V1 原版（中位數錨、兩鏡頭平均）": "AFV v1 (earnings + Buffett, 30y median)",
      "C 只用盈餘鏡頭（中位數錨）": "earnings lens only (30y median)",
      "A 兩鏡頭都去趨勢（30 年趨勢線當中心）": "both lenses vs 30y trend line (detrended)"}


def plot(zs, keys):
    fig, ax = plt.subplots(figsize=(12, 4.5))
    cols = ["#333", "#2a7", "#c55", "#36c"]
    for kname, col in zip(keys, cols):
        s = zs[kname].loc["1990":]
        ax.plot(s.index.to_timestamp(), s.values, color=col, lw=1.1, label=kname)
    for y in (-1.5, -0.75, 0.75, 1.5):
        ax.axhline(y, color="#bbb", lw=0.5, ls="--")
    ax.axhline(0, color="#888", lw=0.7)
    ax.legend([EN.get(k_, k_) for k_ in keys], fontsize=8, loc="lower left")
    ax.set_title("Index valuation score, 1990-2026 (cheap > 0)")
    fig.tight_layout()
    fig.savefig(FIGS / "fig6_calibration.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    zs, _ = main()
