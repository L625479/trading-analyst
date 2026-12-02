"""Final comparison, event study, bootstrap and current reading for the chosen model.

Outputs (../output): compare_*.csv, events_bear.csv, bulls_capture.csv, phase_stats.csv,
bootstrap.csv, exposure_history.csv, current.json; figures in ../figs.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from bt import ROOT, bear_markets, load_panel, metrics, run, table
from bt_daily import daily_panel, metrics_d, run_daily
from model import PHASE_ZH, Params, classify, flags

OUT = ROOT / "output"
from params import CAPE_V1, DAILY_BANDS, FINAL  # noqa: E402
PERIODS = [("1950", "2026"), ("1950", "1989"), ("1990", "2026"), ("2000", "2026"), ("1928", "2026")]


def precursor_score(p: pd.DataFrame) -> pd.Series:
    """Approximation of the user's fuel x pressure x confirmation score (0-5) with free data."""
    fuel = (p["buffett_pct"] >= 0.85) | (p["ret12m_px"] > 0.30) | (p["ret24m_px"] > 0.50)
    pr = pd.concat(
        [p["policy_chg12"] >= 1.0, p["cpi_accel12"] >= 0.01, p["oil_yoy"] > 0.40, p["curve_min12"] < 0, p["permit_yoy"] < -0.15],
        axis=1,
    ).fillna(False).sum(axis=1).clip(upper=3)
    conf = (p["nfci_chg3"].fillna(0) >= 0.15) | (p["px"] < p["sma10m"])
    return fuel.astype(int) + pr + conf.astype(int)


def strategies(p):
    S = {}
    S["買進持有 BH"] = pd.Series(1.0, index=p.index)
    S["10 月均線 SMA10"] = (p.px >= p.sma10m).astype(float).where(p.sma10m.notna(), 1)
    S["趨勢+失業率 GTT"] = (~((p.px < p.sma10m) & (p.unrate_vs_12m_ma > 0))).astype(float)
    sc = precursor_score(p)
    S["崩跌框架分數"] = sc.map({0: 1, 1: 1, 2: 1, 3: 0.8, 4: 0.5, 5: 0.2}).astype(float)
    S["估值單獨（CAPE≥90分位→50%）"] = pd.Series(np.where(p.cape_pct >= 0.9, 0.5, 1.0), index=p.index)
    S["初版：CAPE 估值、修正期 30%"] = classify(p, CAPE_V1)["exposure"]
    S["本研究：五階段模型"] = classify(p, FINAL)["exposure"]
    return S


def boot_ci(bt: pd.DataFrame, a, b, n=2000, block=24, seed=7):
    """Stationary-ish block bootstrap of the CAGR and MaxDD difference vs buy-and-hold."""
    x = bt.loc[a:b]
    r, rb = x["r"].values, x["r_bh"].values
    T = len(r)
    rng = np.random.default_rng(seed)
    d_cagr, d_mdd = [], []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + block) % T for s in rng.integers(0, T, T // block + 1)])[:T]
        rs, rbs = r[idx], rb[idx]
        c1 = np.prod(1 + rs) ** (12 / T) - 1
        c0 = np.prod(1 + rbs) ** (12 / T) - 1
        e1 = np.cumprod(1 + rs); e0 = np.cumprod(1 + rbs)
        m1 = (e1 / np.maximum.accumulate(e1) - 1).min(); m0 = (e0 / np.maximum.accumulate(e0) - 1).min()
        d_cagr.append(c1 - c0); d_mdd.append(m1 - m0)
    q = lambda v: np.percentile(v, [5, 50, 95])
    return {"dCAGR_p5_p50_p95": q(d_cagr).round(4).tolist(), "P(dCAGR>0)": float(np.mean(np.array(d_cagr) > 0)),
            "dMaxDD_p5_p50_p95": q(d_mdd).round(4).tolist(), "P(dMaxDD>0)": float(np.mean(np.array(d_mdd) > 0))}


def main():
    p = load_panel()
    pd.set_option("display.width", 250)
    S = strategies(p)
    bts = {k: run(p, w) for k, w in S.items()}
    for a, b in PERIODS:
        t = table({k: metrics(bt, a, b) for k, bt in bts.items()})
        t.to_csv(OUT / f"compare_{a}_{b}.csv")
        print(f"\n=== {a}-{b}\n", t.to_string())

    # daily implementation
    dp = daily_panel(**DAILY_BANDS)
    btd = run_daily(dp, FINAL)
    btd1 = run_daily(dp, CAPE_V1)
    rows = {}
    for a, b in PERIODS:
        rows[f"日線版 {a}-{b}"] = metrics_d(btd, a, b)
        rows[f"日線初版(CAPE) {a}-{b}"] = metrics_d(btd1, a, b)
        rows[f"BH 日 {a}-{b}"] = metrics_d(btd, a, b, col="r_bh")
    td = table(rows)
    td.to_csv(OUT / "compare_daily.csv")
    print("\n", td.to_string())

    # phase statistics 1950-2025 (forward returns)
    f = classify(p, FINAL)
    px = p.px
    fmin = pd.concat([px.shift(-k) / px - 1 for k in range(1, 13)], axis=1).min(axis=1)
    d = pd.DataFrame({"phase": f.phase, "fwd1": p.ret_eq.shift(-1), "fwd12": px.shift(-12) / px - 1, "fall15": fmin <= -0.15,
                      "cash": p.ret_cash.shift(-1)}).loc["1950":"2025-10"]
    ps = d.groupby("phase").agg(
        months=("fwd1", "size"), share=("fwd1", lambda x: len(x) / len(d)), ann_ret=("fwd1", lambda x: x.mean() * 12),
        ann_vol=("fwd1", lambda x: x.std() * np.sqrt(12)), med_fwd12=("fwd12", "median"), p_fall15_12m=("fall15", "mean"),
        cash=("cash", lambda x: x.mean() * 12))
    ps["exposure"] = [ {"EXPANSION": FINAL.w_expansion, "LATE": FINAL.w_late, "CORRECTION": f"{FINAL.w_correction}/{FINAL.w_correction_hival}/{FINAL.w_correction_vhival}", "BEAR": FINAL.w_bear, "RECOVERY": FINAL.w_recovery}[i] for i in ps.index]
    ps.index = [f"{i} {PHASE_ZH[i]}" for i in ps.index]
    ps.to_csv(OUT / "phase_stats.csv", float_format="%.4f")
    print("\n", ps.round(3).to_string())

    # CORRECTION split by valuation
    d["val_hi"] = f["val_hi"]
    cs = d[d.phase == "CORRECTION"].groupby("val_hi").agg(months=("fwd1", "size"), ann_ret=("fwd1", lambda x: x.mean() * 12), p_fall15=("fall15", "mean"))
    cs.to_csv(OUT / "correction_by_valuation.csv", float_format="%.4f")
    print(cs)

    # bear-market event table (>=20% on month-end closes) since 1950 + the 15% ones from the precursor study
    bt = bts["本研究：五階段模型"]
    eq = (1 + bt.r).cumprod(); eqb = (1 + bt.r_bh).cumprod()
    ev = []
    for pk, tr, dd, rec in bear_markets(p.px.loc["1946":], 0.15):
        if pk.year < 1950:
            continue
        win = slice(pk, tr)
        w_at_pk = float(f.exposure.loc[pk])
        first_cut = f.exposure.loc[pk:tr]
        cut_dt = first_cut[first_cut < 1].index.min()
        m_dd = float((eq.loc[win] / eq.loc[:pk].max()).min() - 1)
        b_dd = float((eqb.loc[win] / eqb.loc[:pk].max()).min() - 1)
        ev.append({
            "peak": pk.strftime("%Y-%m"), "trough": tr.strftime("%Y-%m"), "index_dd": round(dd, 3),
            "BH_tr_dd": round(b_dd, 3), "model_dd": round(m_dd, 3),
            "phase_at_peak": f.phase.loc[pk], "exp_at_peak": w_at_pk,
            "first_cut": cut_dt.strftime("%Y-%m") if pd.notna(cut_dt) else "-",
            "idx_dd_at_cut": round(float(p.px.loc[cut_dt] / p.px.loc[pk] - 1), 3) if pd.notna(cut_dt) else None,
            "avg_exp_peak_to_trough": round(float(f.exposure.loc[pk:tr].mean()), 2),
            "recession": bool(p.usrec.loc[pk - pd.DateOffset(months=3): tr + pd.DateOffset(months=3)].max() == 1),
        })
    evd = pd.DataFrame(ev)
    evd.to_csv(OUT / "events_bear.csv", index=False)
    print("\n", evd.to_string())

    # bull participation: trough -> next peak
    bulls = []
    bm = bear_markets(p.px.loc["1946":], 0.15)
    for (pk0, tr0, _, _), (pk1, _, _, _) in zip(bm[:-1], bm[1:]):
        if tr0.year < 1950:
            continue
        rb = float(eqb.loc[pk1] / eqb.loc[tr0] - 1); rm = float(eq.loc[pk1] / eq.loc[tr0] - 1)
        bulls.append({"from_trough": tr0.strftime("%Y-%m"), "to_peak": pk1.strftime("%Y-%m"), "BH": round(rb, 3), "model": round(rm, 3),
                      "capture": round(np.log1p(rm) / np.log1p(rb), 2), "avg_exp": round(float(f.exposure.loc[tr0:pk1].mean()), 2)})
    # last bull (still running)
    tr_last = bm[-1][1]
    rb = float(eqb.iloc[-1] / eqb.loc[tr_last] - 1); rm = float(eq.iloc[-1] / eq.loc[tr_last] - 1)
    bulls.append({"from_trough": tr_last.strftime("%Y-%m"), "to_peak": "now", "BH": round(rb, 3), "model": round(rm, 3),
                  "capture": round(np.log1p(rm) / np.log1p(rb), 2), "avg_exp": round(float(f.exposure.loc[tr_last:].mean()), 2)})
    bl = pd.DataFrame(bulls)
    bl.to_csv(OUT / "bulls_capture.csv", index=False)
    print("\n", bl.to_string())

    # bootstrap
    bs = {f"{a}-{b}": boot_ci(bt, a, b) for a, b in [("1950", "2026"), ("1990", "2026")]}
    pd.DataFrame(bs).T.to_csv(OUT / "bootstrap.csv")
    print("\n", json.dumps(bs, indent=1))

    # exposure history & current reading
    hist = f[["phase", "exposure", "trend_ok", "econ_bad", "stress", "pressure", "val", "val_hi"]].join(p[["px", "sma10m", "cape", "unrate", "unrate_vs_12m_ma", "baa_spread_off_min12"]])
    hist.to_csv(OUT / "exposure_history.csv", float_format="%.4g")
    fl = flags(p, FINAL)
    last = p.index[-1]
    cur = {
        "as_of": str(last.date()), "phase": f.phase.iloc[-1], "exposure": float(f.exposure.iloc[-1]),
        "px": float(p.px.iloc[-1]), "sma10m": float(p.sma10m.iloc[-1]), "dist10m": float(p.dist10m.iloc[-1]),
        "dist200d": float(p.dist200d.iloc[-1]), "cape": float(p.cape.iloc[-1]), "cape_pct": float(p.cape_pct.iloc[-1]),
        "afv_z": float(p.afv_z.iloc[-1]),
        "unrate_vs_12m_ma": float(p.unrate_vs_12m_ma.iloc[-1]), "baa_off_min12": float(p.baa_spread_off_min12.dropna().iloc[-1]),
        "pressure_signals": {k: bool(fl[k].iloc[-1]) for k in ["curve_inv12", "fed_hike", "cpi_accel", "oil_spike", "permits_fall", "sloos_tight"]},
        "precursor_score": int(precursor_score(p).iloc[-1]),
        "daily_phase": btd["phase"].iloc[-1],
    }
    (OUT / "current.json").write_text(json.dumps(cur, indent=1))
    print(json.dumps(cur, indent=1))
    print(f.loc["2025-01":, ["phase", "exposure", "pressure", "val"]].to_string())


if __name__ == "__main__":
    main()
