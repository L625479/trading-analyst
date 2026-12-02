"""Backtest the AFV valuation model against baselines.

Run:  python backtest.py      (needs data/panel_monthly.csv from build_data.py)

Writes CSVs to ../output and charts to ../figs.

Design choices (fixed before looking at results):
  * Monthly decisions at month-end close, applied to next month's total return.
  * Cash earns the 3-month T-bill.  Backtest window 1934-01 .. latest.
  * Train 1934-1979, test 1980-latest.  Walk-forward: re-pick parameters every
    10 years from 1960 using only data up to that point.
  * Exposure mapping (same family for every signal, so the comparison is fair):
        z_eff = z                         if z >= 0 or trend is down
              = lam * z                   if z < 0 and price > 10-month average
        w     = clip(1 + k * z_eff, wmin, 1)
    i.e. a cheap or fair market is held 100%; an expensive one is cut toward
    wmin; lam < 1 means "tolerate expensive while the trend is still up".
  * Baselines are special cases of the same model space, so they get the same
    optimisation budget: CAPE (cape10, beta 0, expanding anchor), excess CAPE
    yield (cape10, beta 1, expanding), Buffett indicator alone.
"""
from __future__ import annotations

import itertools
import json
from dataclasses import asdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from model import Params, base_features, compute, load_panel, _rolling_stats

ROOT = Path(__file__).resolve().parent.parent
OUT, FIGS = ROOT / "output", ROOT / "figs"
START = pd.Period("1934-01", "M")
TRAIN_END = pd.Period("1979-12", "M")

EARN = ["cape10", "trend20", "trend30", "blend"]
BETA = [0.0, 0.5, 1.0]
ANCHOR = [20, 30, 50, 0]
BUFF = [False, True]
K = [0.25, 0.5, 1.0]
WMIN = [0.0, 0.3, 0.5]
LAM = [0.0, 0.5, 1.0]


# ----------------------------------------------------------------------------- returns
def market(f: pd.DataFrame, p: pd.DataFrame, trend_months: int = 10) -> pd.DataFrame:
    m = pd.DataFrame(index=f.index)
    price = f["price"]
    div = p["div"].ffill()
    m["r_eq"] = (price.shift(-1) / price - 1) + div / 12 / price   # return over t -> t+1
    m["r_cash"] = p["tbill3m"] / 100 / 12
    m["infl_next"] = p["cpi"].shift(-1) / p["cpi"] - 1
    m["trend_up"] = price > price.rolling(trend_months).mean()
    m["price"] = price
    return m


def weights(z: pd.Series, trend_up: pd.Series, k: float, wmin: float, lam: float) -> pd.Series:
    z_eff = np.where((z < 0) & trend_up, lam * z, z)
    w = np.clip(1 + k * z_eff, wmin, 1.0)
    return pd.Series(w, index=z.index).where(z.notna(), 1.0)


def perf(w: pd.Series, m: pd.DataFrame, lo, hi) -> dict:
    sl = slice(lo, hi)
    r = (w * m["r_eq"] + (1 - w) * m["r_cash"]).loc[sl].dropna()
    rc = m["r_cash"].loc[r.index]
    eq = (1 + r).cumprod()
    yrs = len(r) / 12
    ex = r - rc
    dd = eq / eq.cummax() - 1
    return {
        "cagr": eq.iloc[-1] ** (1 / yrs) - 1,
        "vol": r.std() * np.sqrt(12),
        "sharpe": ex.mean() / ex.std() * np.sqrt(12),
        "mdd": dd.min(),
        "avg_w": w.loc[r.index].mean(),
        "months": len(r),
    }


def static_match(avg_w: float, m: pd.DataFrame, lo, hi) -> float:
    w = pd.Series(avg_w, index=m.index)
    return perf(w, m, lo, hi)["cagr"]


# ----------------------------------------------------------------------------- grid
def all_models(f):
    cache = {}
    for e, b, a, bi in itertools.product(EARN, BETA, ANCHOR, BUFF):
        prm = Params(e, b, a, bi)
        cache[prm] = compute(f, prm)
    return cache


def grid(cache, m, lo, hi, restrict=None):
    rows = []
    for prm, o in cache.items():
        if restrict and not restrict(prm):
            continue
        for k, wmin, lam in itertools.product(K, WMIN, LAM):
            w = weights(o["z"], m["trend_up"], k, wmin, lam)
            s = perf(w, m, lo, hi)
            rows.append({**asdict(prm), "k": k, "wmin": wmin, "lam": lam, **s})
    return pd.DataFrame(rows)


def key_of(row) -> tuple:
    return (Params(row["earn"], row["beta"], int(row["anchor_years"]), bool(row["use_buffett"])),
            row["k"], row["wmin"], row["lam"])


FAMILIES = {
    "AFV（本模型，全參數空間）": None,
    "CAPE（10 年平均盈餘、擴張視窗）": lambda p: p.earn == "cape10" and p.beta == 0 and p.anchor_years == 0 and not p.use_buffett,
    "超額 CAPE 殖利率（ECY 類）": lambda p: p.earn == "cape10" and p.beta == 1 and p.anchor_years == 0 and not p.use_buffett,
}


# ----------------------------------------------------------------------------- events
def drawdown_events(price: pd.Series, thresh=0.15, rebound=0.25):
    """Zigzag on month-end closes: peak -> trough with >= thresh fall."""
    ev = []
    px = price.dropna()
    peak_i, peak = px.index[0], px.iloc[0]
    trough_i, trough = peak_i, peak
    in_dd = False
    for t, v in px.items():
        if not in_dd:
            if v > peak:
                peak_i, peak = t, v
            elif v <= peak * (1 - thresh):
                in_dd, trough_i, trough = True, t, v
        else:
            if v < trough:
                trough_i, trough = t, v
            elif v >= trough * (1 + rebound):
                ev.append((peak_i, trough_i, trough / peak - 1))
                in_dd, peak_i, peak = False, t, v
    if in_dd:
        ev.append((peak_i, trough_i, trough / peak - 1))
    return ev


def event_table(z: pd.Series, price: pd.Series, events, rich=-0.75, cheap=0.75):
    rows = []
    for pk, tr, dd in events:
        if pk < START:
            continue
        pre = z.loc[pk - 60 : pk]
        first_rich = pre[pre <= rich]
        sig = first_rich.index[0] if len(first_rich) else None
        bear = z.loc[pk:tr]
        first_cheap = bear[bear >= 0]
        rows.append({
            "peak": str(pk), "trough": str(tr), "drawdown": dd,
            "z_peak": z.get(pk, np.nan), "z_trough": z.get(tr, np.nan),
            "rich_signal": str(sig) if sig is not None else "",
            "months_early": (pk - sig).n if sig is not None else np.nan,
            "upside_forgone": price[pk] / price[sig] - 1 if sig is not None else np.nan,
            "trough_vs_signal": price[tr] / price[sig] - 1 if sig is not None else np.nan,
            "first_fair_in_bear": str(first_cheap.index[0]) if len(first_cheap) else "",
            "fair_vs_trough": price[first_cheap.index[0]] / price[tr] - 1 if len(first_cheap) else np.nan,
        })
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- predictive
def predictive(zs: dict, p, f):
    tr = (f["price"] + p["div"].ffill() / 12).div(f["price"].shift(1))   # monthly gross
    real = tr / (p["cpi"] / p["cpi"].shift(1))
    lr = np.log(real)
    rows = []
    for h in (12, 36, 60, 120):
        fwd = lr[::-1].rolling(h).sum()[::-1].shift(-1) * 12 / h          # annualised fwd real
        for name, z in zs.items():
            for lo, hi in [("1934", "2026"), ("1934", "1979"), ("1980", "2026"), ("1990", "2026")]:
                d = pd.concat([z, fwd], axis=1).loc[lo:hi].dropna()
                if len(d) < 60:
                    continue
                rows.append({"signal": name, "horizon_m": h, "period": f"{lo}-{hi}",
                             "spearman": d.iloc[:, 0].corr(d.iloc[:, 1], method="spearman"), "n": len(d)})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- main
def main():
    OUT.mkdir(exist_ok=True)
    FIGS.mkdir(exist_ok=True)
    p = load_panel()
    f = base_features(p)
    m = market(f, p)
    last = m["r_eq"].last_valid_index()
    cache = all_models(f)

    # 1) training grid + test of the train-chosen parameters, per family
    tr = grid(cache, m, START, TRAIN_END)
    te = grid(cache, m, TRAIN_END + 1, last)
    full = grid(cache, m, START, last)
    tr.to_csv(OUT / "grid_train.csv", index=False)
    te.to_csv(OUT / "grid_test.csv", index=False)
    full.to_csv(OUT / "grid_full.csv", index=False)

    bh = {n: perf(pd.Series(1.0, index=m.index), m, lo, hi)
          for n, (lo, hi) in {"train": (START, TRAIN_END), "test": (TRAIN_END + 1, last), "full": (START, last)}.items()}

    cols = ["earn", "beta", "anchor_years", "use_buffett", "k", "wmin", "lam"]
    summary = []
    chosen = {}
    for fam, rf in FAMILIES.items():
        mask_tr = tr.apply(lambda r: rf is None or rf(key_of(r)[0]), axis=1)
        best = tr[mask_tr].sort_values("cagr", ascending=False).iloc[0]
        sel = (te[cols] == best[cols]).all(axis=1)
        tst = te[sel].iloc[0]
        sel_f = (full[cols] == best[cols]).all(axis=1)
        ful = full[sel_f].iloc[0]
        chosen[fam] = {c: (best[c].item() if hasattr(best[c], "item") else best[c]) for c in cols}
        summary.append({"family": fam, **chosen[fam],
                        "train_cagr": best.cagr, "train_mdd": best.mdd, "train_sharpe": best.sharpe, "train_avg_w": best.avg_w,
                        "test_cagr": tst.cagr, "test_mdd": tst.mdd, "test_sharpe": tst.sharpe, "test_avg_w": tst.avg_w,
                        "test_static_same_w": static_match(tst.avg_w, m, TRAIN_END + 1, last),
                        "full_cagr": ful.cagr, "full_mdd": ful.mdd, "full_sharpe": ful.sharpe})
    summary.append({"family": "買進持有", "train_cagr": bh["train"]["cagr"], "train_mdd": bh["train"]["mdd"],
                    "train_sharpe": bh["train"]["sharpe"], "test_cagr": bh["test"]["cagr"], "test_mdd": bh["test"]["mdd"],
                    "test_sharpe": bh["test"]["sharpe"], "full_cagr": bh["full"]["cagr"], "full_mdd": bh["full"]["mdd"],
                    "full_sharpe": bh["full"]["sharpe"], "train_avg_w": 1, "test_avg_w": 1})
    summ = pd.DataFrame(summary)
    summ.to_csv(OUT / "summary_train_test.csv", index=False)
    print(summ.round(3).to_string())

    # 2) robustness: distribution of test CAGR across the whole AFV grid and top-decile of train
    te2 = te.copy()
    te2["train_cagr"] = tr["cagr"].values
    te2["train_rank_pct"] = te2["train_cagr"].rank(pct=True)
    rob = {
        "test_cagr_median_all": te2["cagr"].median(),
        "test_cagr_median_top10pct_train": te2[te2.train_rank_pct >= 0.9]["cagr"].median(),
        "test_share_beating_bh": (te2["cagr"] > bh["test"]["cagr"]).mean(),
        "test_share_beating_bh_top10pct_train": (te2[te2.train_rank_pct >= 0.9]["cagr"] > bh["test"]["cagr"]).mean(),
        "train_test_rank_corr": te2["train_cagr"].corr(te2["cagr"], method="spearman"),
    }
    json.dump(rob, open(OUT / "robustness.json", "w"), indent=2)
    print(rob)

    # marginal effect of each lever on test CAGR / MDD (mean over the rest of the grid)
    lev = []
    for c in cols:
        g = te.groupby(c)[["cagr", "mdd", "sharpe", "avg_w"]].mean()
        g2 = tr.groupby(c)[["cagr", "mdd", "sharpe"]].mean().add_prefix("train_")
        g = g.join(g2)
        g.insert(0, "lever", c)
        g.index = g.index.astype(str)
        lev.append(g.reset_index().rename(columns={c: "value"}))
    lev = pd.concat(lev)
    lev.to_csv(OUT / "lever_effects.csv", index=False)
    print(lev.round(4).to_string())

    # 3) walk-forward (re-pick each decade using only data up to then)
    #    a) everything re-picked; b) model fixed at FINAL, only the mapping re-picked
    from model import FINAL
    wf_rows, wf_res = [], {}
    bh_w = pd.Series(1.0, index=m.index)
    for tag, restrict in [("all_params", None), ("final_model_fixed", lambda q: q == FINAL)]:
        wf_w = pd.Series(np.nan, index=m.index)
        for y0 in range(1960, 2030, 10):
            lo_t = pd.Period(f"{y0}-01", "M")
            hi_t = min(pd.Period(f"{y0 + 9}-12", "M"), last)
            if lo_t > last:
                break
            g = grid(cache, m, START, lo_t - 1, restrict)
            b = g.sort_values("cagr", ascending=False).iloc[0]
            prm, k, wmin, lam = key_of(b)
            w = weights(cache[prm]["z"], m["trend_up"], k, wmin, lam)
            wf_w.loc[lo_t:hi_t] = w.loc[lo_t:hi_t]
            s_ = perf(w, m, lo_t, hi_t)
            b_ = perf(bh_w, m, lo_t, hi_t)
            wf_rows.append({"variant": tag, "decade": y0, "params": prm.label(), "k": k, "wmin": wmin, "lam": lam,
                            "cagr": s_["cagr"], "bh_cagr": b_["cagr"], "mdd": s_["mdd"], "bh_mdd": b_["mdd"]})
        wf = perf(wf_w.fillna(1.0), m, pd.Period("1960-01", "M"), last)
        wf_res[tag] = {**wf, "static_same_avg_w_cagr": static_match(wf["avg_w"], m, pd.Period("1960-01", "M"), last)}
    wf_res["buyhold"] = perf(bh_w, m, pd.Period("1960-01", "M"), last)
    pd.DataFrame(wf_rows).to_csv(OUT / "walkforward_by_decade.csv", index=False)
    json.dump(wf_res, open(OUT / "walkforward.json", "w"), indent=2, default=float)
    print(pd.DataFrame(wf_rows).round(3).to_string())
    print(json.dumps(wf_res, indent=1, default=float))

    # 4) sub-periods for the train-chosen AFV and baselines
    subs = [("1934", "1959"), ("1960", "1979"), ("1980", "1999"), ("2000", "2026")]
    rows = []
    for fam, c in chosen.items():
        prm = Params(c["earn"], c["beta"], int(c["anchor_years"]), bool(c["use_buffett"]))
        w = weights(cache[prm]["z"], m["trend_up"], c["k"], c["wmin"], c["lam"])
        for lo, hi in subs:
            s = perf(w, m, pd.Period(f"{lo}-01", "M"), min(pd.Period(f"{hi}-12", "M"), last))
            rows.append({"family": fam, "period": f"{lo}-{hi}", **s})
    for lo, hi in subs:
        s = perf(pd.Series(1.0, index=m.index), m, pd.Period(f"{lo}-01", "M"), min(pd.Period(f"{hi}-12", "M"), last))
        rows.append({"family": "買進持有", "period": f"{lo}-{hi}", **s})
    sp = pd.DataFrame(rows)
    sp.to_csv(OUT / "subperiods.csv", index=False)
    print(sp.round(3).to_string())

    json.dump(chosen, open(OUT / "chosen_params.json", "w"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
