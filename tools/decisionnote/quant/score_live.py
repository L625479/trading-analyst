"""Score the monthly live snapshots (quant/live.py) against what actually happened — the forward test of doc 07.

Every snapshot in results/live/<date>.json is a set of predictions made on <date> with nothing estimated on later data.
Once the horizon has passed, this script fetches the realised outcome of every stock and checks each prediction:

  growth    P4 ranking score (doc 07 §7.1)        rank IC vs 12-month return relative to the type median, hit rate,
                                                   quintile table next to the holdout table stored in the snapshot
            "as if P4" score for non-P4 stocks     same metrics, reported separately (that use was never validated)
  risk      R1 risk percentile (doc 07 §8.1)      rank IC vs realised volatility, AUC for a >= 35% drawdown,
                                                   drawdown rate and median volatility per risk quintile vs the holdout
  interval  80% interval (doc 07 §8.2)            coverage, share below / above, rank IC of the interval centre
All metrics are computed for ALL and for each type.

Horizons: every output of the model is a 12-month prediction, so 12 is the verdict. --horizons 1,3,6 adds an early read of
the P4 rank IC and hit rate only (descriptive: the score was validated at 12 months; risk and interval are not scored early).

Definitions
  ret        close on the last trading day <= horizon end / close on the last trading day <= snapshot date - 1 (adjusted)
  rel        ret minus the median ret of the stock's type within the same snapshot (stocks with an outcome only)
  hit rate   share of stocks with (pctl - 50) and rel of the same sign (pctl == 50 or rel == 0 skipped)
  missing    price history ends > 7 days before the horizon end (delisted / acquired / ticker change). Not imputed; counted
             as n_missing so survivorship is visible.

Usage (from the DecisionNote folder; refresh prices first with quant.download yahoo --refresh):
  quant/run.sh -m quant.score_live status            # which snapshots are due, pending, already scored
  quant/run.sh -m quant.score_live run               # score every due snapshot not yet in the log, then print the summary
  quant/run.sh -m quant.score_live run --rescore --snapshot 2026-11-13 --horizons 1,3,6,12
  quant/run.sh -m quant.score_live summary           # pool all scored snapshots (one per calendar month)
  python3 quant/score_live.py dry-run                # synthetic snapshots and prices; needs only numpy and pandas

Outputs (results/live_scores/; the dry run writes to ~/.cache/DecisionNote/quant/live_scores_dryrun/ instead):
  scorecard.csv                      running log, one row per snapshot x horizon x scope x metric (appended)
  detail/<snapshot>_h<H>.csv         per-stock predictions and outcomes
  summary.csv                        pooled view written by `summary`
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SNAP_DIR = HERE / "results" / "live"
OUT = HERE / "results" / "live_scores"
DRY = Path(os.environ.get("DECISIONNOTE_CACHE") or Path.home() / ".cache" / "DecisionNote") / "quant" / "live_scores_dryrun"  # outside iCloud
P4 = "P4_growth"
VERDICT_H = 12
STALE_DAYS = 7          # outcome counts only if a close exists within this many days of the horizon end
MIN_N = 8               # minimum stocks for a rank IC / AUC
EVENT_DD = -0.35        # same drawdown event as quant/risk.py
LOG_COLS = ["snapshot", "horizon", "family", "scope", "metric", "value", "n", "benchmark", "scored_at", "prices_to"]

PriceFn = Callable[[str], pd.Series]


# ---------------------------------------------------------------- statistics
def spearman(a, b) -> float:
    a, b = pd.Series(a, dtype=float), pd.Series(b, dtype=float)
    m = a.notna().values & b.notna().values
    if m.sum() < MIN_N or a[m].nunique() < 2 or b[m].nunique() < 2:
        return np.nan
    return float(np.corrcoef(a[m].rank().values, b[m].rank().values)[0, 1])


def auc(score, event) -> float:
    s, e = pd.Series(score, dtype=float), pd.Series(event, dtype=float)
    m = s.notna().values & e.notna().values
    s, e = s[m], e[m]
    n1, n0 = int((e == 1).sum()), int((e == 0).sum())
    if n1 == 0 or n0 == 0 or n1 + n0 < MIN_N:
        return np.nan
    r = s.rank().values
    return float((r[e.values == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def hit_rate(pctl, rel) -> tuple[float, int]:
    x = pd.Series(pctl, dtype=float) - 50
    y = pd.Series(rel, dtype=float)
    m = x.notna().values & y.notna().values & (x.values != 0) & (y.values != 0)
    if m.sum() == 0:
        return np.nan, 0
    return float((np.sign(x[m].values) == np.sign(y[m].values)).mean()), int(m.sum())


def nw_t(x, lag: int) -> float:
    """t-stat of the mean with Newey-West standard errors (overlapping 12-month outcomes -> lag 11)."""
    x = np.asarray(pd.Series(x, dtype=float).dropna())
    n = len(x)
    if n < 3:
        return np.nan
    e = x - x.mean()
    v = e @ e / n
    for k in range(1, min(lag, n - 1) + 1):
        v += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else np.nan


# ---------------------------------------------------------------- snapshots and prices
def list_snapshots(snap_dir: Path) -> list[str]:
    return sorted(p.stem for p in snap_dir.glob("????-??-??.json"))


def load_snapshot(snap_dir: Path, d: str) -> dict:
    return json.loads((snap_dir / f"{d}.json").read_text())


def horizon_end(d: str, h: int) -> pd.Timestamp:
    return pd.Timestamp(d) + pd.DateOffset(months=h)


def real_prices() -> tuple[PriceFn, pd.Timestamp]:
    """Adjusted closes from the quant price cache (same source as the snapshot features)."""
    import quant  # noqa: F401  (points the qmodel cache at ~/.cache/DecisionNote before qmodel loads)
    from qmodel import pit

    def close(t: str) -> pd.Series:
        df = pit.prices(t)
        return df["Close"].dropna() if "Close" in df else pd.Series(dtype=float)

    return close, pd.Timestamp(pit.prices("SPY").index[-1]).normalize()


def outcome(px: pd.Series, d: str, h: int) -> dict:
    """Realised return, volatility and max drawdown from snapshot date d over h months."""
    if px is None or len(px) == 0:
        return {"status": "no_prices"}
    px = px.sort_index()
    t0, t1 = pd.Timestamp(d), horizon_end(d, h)
    i = px.index.searchsorted(t0, side="right") - 1
    j = px.index.searchsorted(t1, side="right") - 1
    if i < 0 or (t0 - px.index[i]).days > STALE_DAYS:
        return {"status": "no_start_price"}
    if j <= i or (t1 - px.index[j]).days > STALE_DAYS:
        return {"status": "ended_early", "last_date": str(px.index[-1].date()), "ret_to_last": float(px.iloc[-1] / px.iloc[i] - 1)}
    w = px.iloc[i:j + 1].values.astype(float)
    r = np.diff(w) / w[:-1]
    return {"status": "ok", "ret": float(w[-1] / w[0] - 1),
            "fvol": float(np.std(r, ddof=1) * np.sqrt(252)) if len(r) > 20 else np.nan,
            "fmdd": float((w / np.maximum.accumulate(w) - 1).min())}


def frame(snap: dict, close: PriceFn, h: int) -> pd.DataFrame:
    rows = []
    for t, v in snap["tickers"].items():
        g, rk, iv = v.get("growth") or {}, v.get("risk") or {}, v.get("interval") or {}
        o = outcome(close(t), snap["as_of"], h)
        rows.append({"ticker": t, "type": v.get("type"), "sample": v.get("sample"),
                     "growth_pctl": g.get("pctl"), "growth_q": g.get("quintile"), "growth_exact": g.get("exact"),
                     "risk_pctl": rk.get("pctl"), "risk_q": rk.get("quintile"),
                     "iv_lo": iv.get("lo"), "iv_center": iv.get("center"), "iv_hi": iv.get("hi"),
                     "status": o["status"], "ret": o.get("ret"), "fvol": o.get("fvol"), "fmdd": o.get("fmdd"),
                     "last_date": o.get("last_date"), "ret_to_last": o.get("ret_to_last")})
    df = pd.DataFrame(rows)
    for c in ("growth_pctl", "growth_q", "risk_pctl", "risk_q", "iv_lo", "iv_center", "iv_hi", "ret", "fvol", "fmdd"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    ok = df["status"] == "ok"
    df["rel"] = df["ret"] - df.loc[ok].groupby("type")["ret"].transform("median").reindex(df.index)
    df["dd_event"] = (df["fmdd"] <= EVENT_DD).astype(float).where(df["fmdd"].notna())
    return df


# ---------------------------------------------------------------- metrics for one snapshot x horizon
def metrics(df: pd.DataFrame, snap: dict, h: int) -> list[dict]:
    ev = snap.get("evidence", {})
    out = []

    def add(family, scope, metric, value, n, bench=np.nan):
        out.append({"family": family, "scope": scope, "metric": metric, "value": value, "n": n, "benchmark": bench})

    ok = df[df["status"] == "ok"]
    types = sorted(t for t in df["type"].dropna().unique())
    add("universe", "ALL", "n_scored", len(ok), len(df))
    add("universe", "ALL", "n_missing", int((df["status"] != "ok").sum()), len(df))
    for t in types:
        add("universe", t, "n_missing", int(((df["type"] == t) & (df["status"] != "ok")).sum()), int((df["type"] == t).sum()))

    # growth: exact P4 (the validated use) and "as if P4" (not validated)
    gv = ev.get("growth_validation", {})
    for scope, sub in ((P4, ok[(ok["type"] == P4) & (ok["growth_exact"] == True)]),           # noqa: E712
                       ("as_if_P4", ok[(ok["type"] != P4) & ok["growth_pctl"].notna()])):
        sub = sub.dropna(subset=["growth_pctl", "rel"])
        add("growth", scope, "rank_ic", spearman(sub["growth_pctl"], sub["rel"]), len(sub), gv.get("ic_12m", np.nan) if scope == P4 and h == VERDICT_H else np.nan)
        hr, n = hit_rate(sub["growth_pctl"], sub["rel"])
        add("growth", scope, "hit_rate", hr, n)
        if h != VERDICT_H:
            continue
        gq = ev.get("growth_quintile", {})
        med = {}
        for q in range(1, 6):
            s = sub[sub["growth_q"] == q]["rel"]
            b = gq.get(str(q), gq.get(q, {})) if scope == P4 else {}
            med[q] = s.median() if len(s) else np.nan
            add("growth", scope, f"q{q}_rel_median", med[q], len(s), b.get("rel_median", np.nan))
            add("growth", scope, f"q{q}_beat_rate", (s > 0).mean() if len(s) else np.nan, len(s), b.get("beat_rate", np.nan))
        add("growth", scope, "top_minus_bottom_rel_median", med[5] - med[1], len(sub),
            (gq.get("5", {}).get("rel_median", np.nan) - gq.get("1", {}).get("rel_median", np.nan)) if scope == P4 and gq else np.nan)
    if h != VERDICT_H:
        return out

    # risk
    rq_bench = ev.get("risk_quintile", {})
    rv = ev.get("risk_validation", {})
    for scope in ["ALL"] + types:
        sub = ok if scope == "ALL" else ok[ok["type"] == scope]
        sub = sub.dropna(subset=["risk_pctl"])
        add("risk", scope, "rank_ic_vol", spearman(sub["risk_pctl"], sub["fvol"]), int(sub["fvol"].notna().sum()), rv.get("ic_vol", np.nan) if scope == "ALL" else np.nan)
        add("risk", scope, "auc_dd35", auc(sub["risk_pctl"], sub["dd_event"]), int(sub["dd_event"].notna().sum()), rv.get("auc_dd35", np.nan) if scope == "ALL" else np.nan)
        add("risk", scope, "dd35_rate", sub["dd_event"].mean(), int(sub["dd_event"].notna().sum()))
    sub = ok.dropna(subset=["risk_q"])
    for q in range(1, 6):
        s = sub[sub["risk_q"] == q]
        b = rq_bench.get(str(q), rq_bench.get(q, {}))
        add("risk", "ALL", f"q{q}_dd35_rate", s["dd_event"].mean() if len(s) else np.nan, int(s["dd_event"].notna().sum()), b.get("dd35_rate", np.nan))
        add("risk", "ALL", f"q{q}_fvol_median", s["fvol"].median() if len(s) else np.nan, int(s["fvol"].notna().sum()), b.get("fvol_median", np.nan))
        add("risk", "ALL", f"q{q}_mdd_median", s["fmdd"].median() if len(s) else np.nan, int(s["fmdd"].notna().sum()), b.get("mdd_median", np.nan))

    # interval
    cov = ev.get("interval_coverage", {})
    for scope in ["ALL"] + types:
        sub = ok if scope == "ALL" else ok[ok["type"] == scope]
        sub = sub.dropna(subset=["iv_lo", "iv_hi", "rel"])
        n = len(sub)
        add("interval", scope, "coverage", ((sub["rel"] >= sub["iv_lo"]) & (sub["rel"] <= sub["iv_hi"])).mean() if n else np.nan, n, cov.get(scope, 0.80))
        add("interval", scope, "below", (sub["rel"] < sub["iv_lo"]).mean() if n else np.nan, n, 0.10)
        add("interval", scope, "above", (sub["rel"] > sub["iv_hi"]).mean() if n else np.nan, n, 0.10)
        add("interval", scope, "center_rank_ic", spearman(sub["iv_center"], sub["rel"]), n)
        add("interval", scope, "width_median", (sub["iv_hi"] - sub["iv_lo"]).median() if n else np.nan, n)
    return out


# ---------------------------------------------------------------- running log
def read_log(out: Path) -> pd.DataFrame:
    p = out / "scorecard.csv"
    return pd.read_csv(p, dtype={"snapshot": str}) if p.exists() else pd.DataFrame(columns=LOG_COLS)


def status(snap_dir: Path, out: Path, prices_to: pd.Timestamp, horizons=(VERDICT_H,)) -> pd.DataFrame:
    log = read_log(out)
    done = set(zip(log["snapshot"].astype(str), log["horizon"].astype(int))) if len(log) else set()
    rows = []
    for d in list_snapshots(snap_dir):
        for h in horizons:
            end = horizon_end(d, h)
            st = "scored" if (d, h) in done else ("due" if end <= prices_to else "pending")
            rows.append({"snapshot": d, "horizon": h, "horizon_end": str(end.date()), "state": st})
    return pd.DataFrame(rows)


def run(snap_dir: Path, out: Path, close: PriceFn, prices_to: pd.Timestamp, horizons=(VERDICT_H,), only=None, rescore=False, quiet=False):
    out.mkdir(parents=True, exist_ok=True)
    (out / "detail").mkdir(exist_ok=True)
    log = read_log(out)
    st = status(snap_dir, out, prices_to, horizons)
    if only:
        st = st[st["snapshot"].isin(only)]
    todo = st[(st["state"] == "due") | ((st["state"] == "scored") & rescore)]
    if not quiet:
        pend = st[st["state"] == "pending"]
        print(f"prices to {prices_to.date()} | snapshots {st['snapshot'].nunique()} | to score {len(todo)} | not due yet {len(pend)}"
              + (f" (next: {pend['snapshot'].iloc[0]} h{pend['horizon'].iloc[0]} on {pend['horizon_end'].iloc[0]})" if len(pend) else ""))
    new = []
    for d, h in zip(todo["snapshot"], todo["horizon"]):
        snap = load_snapshot(snap_dir, d)
        df = frame(snap, close, int(h))
        df.to_csv(out / "detail" / f"{d}_h{h}.csv", index=False)
        m = pd.DataFrame(metrics(df, snap, int(h)))
        m.insert(0, "horizon", int(h))
        m.insert(0, "snapshot", d)
        m["scored_at"], m["prices_to"] = datetime.now().isoformat(timespec="seconds"), str(prices_to.date())
        new.append(m[LOG_COLS])
        if not quiet:
            g = m.set_index(["family", "scope", "metric"])["value"]
            pick = lambda *k: g.get(k, np.nan)  # noqa: E731
            print(f"  {d} h{h}: n={int(pick('universe', 'ALL', 'n_scored'))} missing={int(pick('universe', 'ALL', 'n_missing'))}"
                  f" | P4 IC {pick('growth', P4, 'rank_ic'):+.3f} hit {pick('growth', P4, 'hit_rate'):.2f}"
                  + (f" | risk IC {pick('risk', 'ALL', 'rank_ic_vol'):.3f} AUC {pick('risk', 'ALL', 'auc_dd35'):.3f}"
                     f" | coverage {pick('interval', 'ALL', 'coverage'):.3f}" if h == VERDICT_H else " (early read)"))
    if new:
        add = pd.concat(new)
        if rescore and len(log):
            key = set(zip(add["snapshot"], add["horizon"].astype(int)))
            log = log[[(s, int(hh)) not in key for s, hh in zip(log["snapshot"], log["horizon"])]]
        log = pd.concat([log, add]) if len(log) else add
        log.to_csv(out / "scorecard.csv", index=False)
    return log


# ---------------------------------------------------------------- pooled summary
def summary(out: Path, quiet=False) -> pd.DataFrame:
    log = read_log(out)
    if not len(log):
        print("nothing scored yet")
        return pd.DataFrame()
    log["horizon"] = log["horizon"].astype(int)
    log["month"] = log["snapshot"].str[:7]
    # one snapshot per calendar month (the latest), so a re-built month is not counted twice
    keep = log.groupby(["month", "horizon"])["snapshot"].transform("max") == log["snapshot"]
    log = log[keep]
    rows = []
    for (h, fam, scope, metric), g in log.groupby(["horizon", "family", "scope", "metric"]):
        v = g.sort_values("snapshot")["value"].astype(float)
        rows.append({"horizon": h, "family": fam, "scope": scope, "metric": metric, "snapshots": int(v.notna().sum()),
                     "mean": v.mean(), "positive_share": (v > 0).mean() if metric == "rank_ic" else np.nan,
                     "t_nw": nw_t(v, lag=h - 1) if metric == "rank_ic" else np.nan,
                     "n_total": int(g["n"].sum()), "benchmark": g["benchmark"].astype(float).mean()})
    s = pd.DataFrame(rows)
    # pooled per-stock coverage / quintile tables from the detail files (larger n than averaging monthly values)
    det = []
    for p in sorted((out / "detail").glob(f"*_h{VERDICT_H}.csv")):
        d = pd.read_csv(p)
        d["snapshot"] = p.stem.split("_h")[0]
        det.append(d)
    if det:
        d = pd.concat(det)
        d = d[d["snapshot"].isin(log["snapshot"].unique()) & (d["status"] == "ok")]
        z = d.dropna(subset=["iv_lo", "iv_hi", "rel"])
        for scope, g in [("ALL", z)] + list(z.groupby("type")):
            rows.append({"horizon": VERDICT_H, "family": "interval", "scope": scope, "metric": "pooled_coverage", "snapshots": g["snapshot"].nunique(),
                         "mean": ((g["rel"] >= g["iv_lo"]) & (g["rel"] <= g["iv_hi"])).mean(), "n_total": len(g)})
        gp = d[(d["type"] == P4) & (d["growth_exact"] == True)].dropna(subset=["growth_q", "rel"])  # noqa: E712
        for q, g in gp.groupby("growth_q"):
            rows.append({"horizon": VERDICT_H, "family": "growth", "scope": P4, "metric": f"pooled_q{int(q)}_rel_median", "snapshots": g["snapshot"].nunique(),
                         "mean": g["rel"].median(), "n_total": len(g)})
            rows.append({"horizon": VERDICT_H, "family": "growth", "scope": P4, "metric": f"pooled_q{int(q)}_beat_rate", "snapshots": g["snapshot"].nunique(),
                         "mean": (g["rel"] > 0).mean(), "n_total": len(g)})
        s = pd.DataFrame(rows)
    s.to_csv(out / "summary.csv", index=False)
    if not quiet:
        pd.set_option("display.width", 200)
        key = s[s["metric"].isin(["rank_ic", "hit_rate", "rank_ic_vol", "auc_dd35", "coverage", "pooled_coverage", "top_minus_bottom_rel_median"])
                & s["scope"].isin([P4, "as_if_P4", "ALL"])]
        print(f"\nsummary over {log['snapshot'].nunique()} snapshot(s) — one per month; t uses Newey-West with lag = horizon - 1")
        print(key[["horizon", "family", "scope", "metric", "snapshots", "mean", "positive_share", "t_nw", "n_total", "benchmark"]]
              .round(3).to_string(index=False))
        n12 = s[(s["horizon"] == VERDICT_H) & (s["metric"] == "rank_ic") & (s["scope"] == P4)]["snapshots"]
        if len(n12) and n12.iloc[0] < 24:
            print(f"\nnote: {int(n12.iloc[0])} monthly 12-month IC(s) so far; with overlapping windows, about 24+ months are needed before the t-stat means much.")
    return s


# ---------------------------------------------------------------- dry run: synthetic snapshots and prices
TYPES = ["P1_early", "P2_distress_turn", "P3_deep_cyclical", P4, "P5_cyclical", "P6_quality", "P7_defensive_income", "P8_mature_value"]


def _dry_world(seed=7, n=800, alpha=0.30):
    """Synthetic universe: daily prices 2023-01 .. 2026-11, monthly snapshots 2024-01 .. 2025-12 built like quant/live.py.
    True structure planted: each stock has a vol level (risk percentile is a noisy view of it) and, for P4 stocks,
    an alpha that follows the growth signal (alpha = signal x vol x `alpha` per year), so the true 12-month IC is
    positive (about 0.1-0.2); the 'as if P4' scores are pure noise (true IC 0). Some stocks stop trading (missing outcomes)."""
    rng = np.random.default_rng(seed)
    tick = [f"S{i:03d}" for i in range(n)]
    typ = rng.choice(TYPES, n, p=[.02, .18, .17, .12, .33, .09, .08, .01])
    days = pd.bdate_range("2023-01-02", "2026-11-20")
    vol = np.exp(rng.normal(np.log(0.32), 0.35, n))                    # annual vol per stock
    market = rng.normal(0.08 / 252, 0.17 / np.sqrt(252), len(days))
    snaps = [d.strftime("%Y-%m-%d") for d in pd.date_range("2024-01-31", "2025-12-31", freq="BME")]
    # monthly growth signal that drifts slowly (AR(1)), alpha over the next 12 months follows the signal
    sig = np.zeros((len(snaps), n))
    sig[0] = rng.normal(size=n)
    for k in range(1, len(snaps)):
        sig[k] = 0.97 * sig[k - 1] + np.sqrt(1 - 0.97 ** 2) * rng.normal(size=n)
    alpha_daily = np.zeros((len(days), n))
    month_of_day = np.searchsorted(pd.DatetimeIndex(snaps), days, side="right") - 1
    for i in range(len(days)):
        k = month_of_day[i]
        if k >= 0:
            alpha_daily[i] = np.where(typ == P4, alpha * sig[k] * vol / 252, 0)
    eps = rng.normal(size=(len(days), n)) * (vol / np.sqrt(252))
    beta = rng.normal(1.0, 0.3, n)
    lr = market[:, None] * beta + alpha_daily + eps - 0.5 * (vol / np.sqrt(252)) ** 2
    px = pd.DataFrame(100 * np.exp(np.cumsum(lr, axis=0)), index=days, columns=tick)
    for t in rng.choice(tick, 18, replace=False):                     # delisted names
        px.loc[px.index > pd.Timestamp("2025-03-01") + pd.Timedelta(days=int(rng.integers(0, 400))), t] = np.nan
    ev = {"risk_quintile": {str(q): {"dd35_rate": r, "fvol_median": v, "mdd_median": m} for q, r, v, m in
                            zip(range(1, 6), (.146, .214, .305, .427, .651), (.244, .294, .344, .418, .550), (-.206, -.242, -.278, -.325, -.412))},
          "growth_quintile": {str(q): {"rel_median": r, "beat_rate": b, "n": 1000} for q, r, b in
                              zip(range(1, 6), (-.066, -.026, .012, .002, .056), (.431, .459, .526, .503, .555))},
          "growth_validation": {"ic_12m": 0.094, "t": 2.13, "pos_years": 7, "years": 9, "ls_net_ann": 0.036},
          "interval_coverage": {**{t: 0.80 for t in TYPES}, "ALL": 0.803}, "risk_validation": {"ic_vol": 0.793, "auc_dd35": 0.748}}
    files = {}
    for k, d in enumerate(snaps):
        rp = pd.Series(np.log(vol) + rng.normal(0, 0.15, n)).rank(pct=True).values
        tk = {}
        for i, t in enumerate(tick):
            if np.isnan(px.loc[:d, t].iloc[-1]):
                continue
            p4 = typ[i] == P4
            gs = sig[k][typ == P4] if p4 else None
            g = {"pctl": int(round(100 * (gs < sig[k][i]).mean())) if p4 else int(rng.integers(0, 101)), "exact": bool(p4)}
            g["quintile"] = int(min(5, max(1, np.ceil(g["pctl"] / 20 or 1))))
            center = 0.05 * (g["quintile"] - 3) / 2 if p4 else 0.0
            v = vol[i] * np.exp(rng.normal(0, 0.1))
            tk[t] = {"type": typ[i], "sample": "dry",
                     "risk": {"pctl": round(rp[i] * 100), "quintile": int(min(5, max(1, np.ceil(rp[i] * 5))))},
                     "interval": {"type": typ[i], "lo": round(center - 1.28 * v, 3), "hi": round(center + 1.28 * v, 3), "center": round(center, 3)},
                     "growth": g if (p4 or rng.random() < 0.9) else None}
        files[d] = {"as_of": d, "built": "dry-run", "n_universe": len(tk), "evidence": ev, "tickers": tk}
    return px, files


def dry_run():
    if DRY.exists():
        shutil.rmtree(DRY)
    snap_dir = DRY / "snapshots"
    snap_dir.mkdir(parents=True)
    px, files = _dry_world()
    for d, s in files.items():
        (snap_dir / f"{d}.json").write_text(json.dumps(s))
    close = lambda t: px[t].dropna() if t in px else pd.Series(dtype=float)  # noqa: E731
    prices_to = px.index[-1]
    print(f"dry run: {len(files)} synthetic snapshots ({min(files)} .. {max(files)}), {px.shape[1]} stocks, prices to {prices_to.date()}")
    print("planted truth: P4 score predicts returns (IC > 0), 'as if P4' scores are noise (IC 0),"
          " risk percentile = noisy rank of true vol, interval = centre +/- 1.28 x vol (about 80%)\n")
    print(status(snap_dir, DRY, prices_to, (1, 3, 6, 12))["state"].value_counts().to_string(), "\n")
    # first pass: pretend prices only reach 2025-06 -> only part of the snapshots are due; then the full run appends the rest
    cut = pd.Timestamp("2025-06-30")
    run(snap_dir, DRY, lambda t: close(t)[:cut], cut, (1, 3, 6, 12))
    n1 = len(read_log(DRY))
    print()
    run(snap_dir, DRY, close, prices_to, (1, 3, 6, 12))
    n2 = len(read_log(DRY))
    run(snap_dir, DRY, close, prices_to, (1, 3, 6, 12), quiet=True)            # nothing new: the log must not grow
    assert len(read_log(DRY)) == n2, "re-running appended duplicate rows"
    run(snap_dir, DRY, close, prices_to, (12,), only=[min(files)], rescore=True, quiet=True)
    assert len(read_log(DRY)) == n2, "rescore did not replace the old rows"
    print(f"\nlog rows: {n1} after the first pass, {n2} after the second; re-run and rescore leave it at {n2}")
    s = summary(DRY)
    ic = s[(s["horizon"] == 12) & (s["scope"] == P4) & (s["metric"] == "rank_ic")]["mean"].iloc[0]
    ic_fake = s[(s["horizon"] == 12) & (s["scope"] == "as_if_P4") & (s["metric"] == "rank_ic")]["mean"].iloc[0]
    cov = s[(s["horizon"] == 12) & (s["scope"] == "ALL") & (s["metric"] == "pooled_coverage")]["mean"].iloc[0]
    ok = ic > 0.05 and abs(ic_fake) < 0.04 and 0.70 < cov < 0.90
    print(f"\ncheck: P4 IC {ic:.3f} (planted > 0), 'as if P4' IC {ic_fake:+.3f} (planted 0), pooled coverage {cov:.3f} (target ~0.80)"
          f" -> {'PASS' if ok else 'FAIL'}")
    print(f"outputs in {DRY}")
    return ok


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description="Score monthly live snapshots against realised outcomes.")
    ap.add_argument("cmd", choices=["status", "run", "summary", "dry-run"])
    ap.add_argument("--horizons", default=str(VERDICT_H), help="comma list of months, e.g. 1,3,6,12 (12 = verdict)")
    ap.add_argument("--snapshot", action="append", help="only this snapshot date (repeatable)")
    ap.add_argument("--rescore", action="store_true", help="replace rows already in the log")
    ap.add_argument("--snapshots-dir", default=str(SNAP_DIR))
    a = ap.parse_args(argv)
    if a.cmd == "dry-run":
        sys.exit(0 if dry_run() else 1)
    hs = tuple(int(x) for x in a.horizons.split(","))
    if a.cmd == "summary":
        summary(OUT)
        return
    close, prices_to = real_prices()
    if (pd.Timestamp.now().normalize() - prices_to).days > 10:
        print(f"warning: price cache ends {prices_to.date()} — run `quant/run.sh -m quant.download yahoo --refresh` first")
    if a.cmd == "status":
        st = status(Path(a.snapshots_dir), OUT, prices_to, hs)
        print(st.to_string(index=False) if len(st) else f"no snapshots in {a.snapshots_dir}")
        return
    run(Path(a.snapshots_dir), OUT, close, prices_to, hs, only=a.snapshot, rescore=a.rescore)
    summary(OUT)


if __name__ == "__main__":
    main()
