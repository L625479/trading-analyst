"""Live quant snapshot for the stock reports: what doc 07 validated, computed for today's universe.

For every stock in the universe (S&P 1500 ex financials / real estate, ~1,130 names) at one date:
  risk      predicted 12-month volatility rank (risk module R1), with the realised outcomes of that risk quintile in the holdout
  interval  80% interval for the 12-month return relative to the type median (location x scale x shape, doc 07 §8.2)
  growth    the P4 high-growth ranking score (playbook weights + risk matching, doc 07 §7.1) — exact for stocks classified P4,
            and "as if P4" for every other stock (ranked against the P4 peer group), so a report can use it when the analyst
            views a company as high-growth even though the classifier did not
Nothing here is re-estimated on returns that were not available: risk and interval parameters are the same models fitted on
the development sample with the usual 12-month purge + 1-month embargo before the snapshot date.

quant/run.sh -m quant.live build [YYYY-MM-DD]   # default date: last SPY close in the cache. Writes results/live/<date>.json
quant/run.sh -m quant.live show NVDA            # print one stock from the latest snapshot

Refresh prices and filings first (quant.download yahoo --refresh, quant.download sec --refresh) when the cache is older
than the date you want.
"""
from __future__ import annotations

import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

import numpy as np
import pandas as pd

from qmodel import factors as F
from qmodel import pit
from . import clean as CL
from . import features as FT
from . import lab as L
from . import q2 as Q
from . import risk as R
from . import universe as U

warnings.filterwarnings("ignore")
OUT = U.HERE / "results" / "live"
DEV = ("old", "dev_new")
P4 = "P4_growth"
FAM_ZH = {"growth": "營運動能", "momentum": "股價動能", "quality": "獲利品質", "investment": "資本紀律", "value": "相對估值"}
K_SHRINK, N_TYPE_MIN = 300, 1000        # same as quant/interval.py


# ---------------------------------------------------------------- 1. classification and features at one date
def _cls(args):
    t, d4 = args
    from qmodel import archetype_pit as AP
    r = AP.classify(t, d4)
    for fn in (pit.raw_facts, pit.prices, pit.raw_close, F.splits, F.filings_full, F._dvol, F._lt_ref):
        fn.cache_clear()
    return t, r


def _feat(args):
    t, a, d = args
    FT.MONTHS = [d]                     # the monthly builder, pointed at a single date
    rows = FT._one((t, {FT.arch_key(t, d): a}))
    for fn in (F._dvol, F._lt_ref):
        fn.cache_clear()
    return rows


def last_date() -> str:
    return str(pit.prices("SPY").index[-1].date())


def panel_at(d: str, workers: int = 3, refresh: bool = False) -> pd.DataFrame:
    p = U.DATA / f"live_panel_{d}.pkl"
    if p.exists() and not refresh:
        return pd.read_pickle(p)
    ts = pd.Timestamp(d)
    d4 = f"{ts.year if ts.month >= 5 else ts.year - 1}-04-30"
    tick = [t for t in U.tickers() if FT._has_raw(t)]
    ap = U.DATA / f"archetypes_live_{d4}.json"
    arch = json.loads(ap.read_text()) if ap.exists() else {}
    todo = [t for t in tick if t not in arch]
    print(f"classify as of {d4}: {len(todo)} stocks", flush=True)
    if todo:
        with ProcessPoolExecutor(workers) as ex:
            for i, (t, r) in enumerate(ex.map(_cls, [(t, d4) for t in todo], chunksize=4)):
                arch[t] = r
                if i % 200 == 0:
                    print("  arch", i, flush=True)
        ap.write_text(json.dumps(arch))
    print(f"features as of {d}: {len(tick)} stocks", flush=True)
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(_feat, [(t, arch.get(t) or {}, d) for t in tick], chunksize=4)):
            rows.extend(r)
            if i % 200 == 0:
                print("  feat", i, len(rows), flush=True)
    df = pd.DataFrame(rows)
    tab = U.table().set_index("ticker")
    df["sample"], df["sector"], df["idx"] = df["ticker"].map(U.sample_of()), df["ticker"].map(tab["sector"]), df["ticker"].map(tab["index"])
    for c in ("fvol_12m", "fmdd_12m", "ret_12m"):
        if c not in df:
            df[c] = np.nan
    df.to_pickle(p)
    return df


# ---------------------------------------------------------------- 2. parameters carried over from the validated models
def _risk_design(d: pd.DataFrame):
    arch = d["arch"].values
    X = np.column_stack([np.ones(len(d)), d["lvl"].values] + [d["r_" + c].values for c in R.FEATS])
    D = np.column_stack([(arch == t).astype(float) for t in L.TYPES])
    Xf = X[:, 2:]
    A = np.hstack([X, D] + [Xf * D[:, [k]] for k in range(D.shape[1])])
    J = X.shape[1]
    pen1 = np.concatenate([[0, 0], np.full(J - 2, R.LAM1)])
    pen2 = np.concatenate([pen1, np.full(D.shape[1], 50.0), np.full(Xf.shape[1] * D.shape[1], R.LAM2)])
    return X, A, pen1, pen2


def cutoff(d: str) -> str:
    """Last formation month whose 12-month outcome is known one month before d (purge 12 + embargo 1)."""
    return (pd.Timestamp(d) - pd.DateOffset(months=13) + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")


def risk_coefs(d: str):
    """R1 / R2 fitted on development rows whose 12-month outcome is known at the snapshot date."""
    h = R.prep(L.prepared())
    X, A, pen1, pen2 = _risk_design(h)
    y = h["y_lvol"].values
    tr = h["sample"].isin(DEV).values & (h["as_of"] <= cutoff(d)).values & ~np.isnan(y) & ~np.isnan(X).any(axis=1)
    b1 = np.linalg.solve(X[tr].T @ X[tr] + np.diag(pen1), X[tr].T @ y[tr])
    b2 = np.linalg.solve(A[tr].T @ A[tr] + np.diag(pen2), A[tr].T @ y[tr])
    return b1, b2, int(tr.sum()), str(h.loc[tr, "as_of"].max())


def interval_tables(d: str):
    """Location by (type, score quintile) and the 10% / 90% quantiles of the standardised residual — development sample."""
    iv = pd.read_pickle(U.DATA / "intervals.pkl")
    tr = iv[(iv["sample"] != "holdout") & (iv["as_of"] <= cutoff(d)) & iv["rel12"].notna() & iv["qn"].notna() & iv["R2"].notna()]
    pooled = tr.groupby("qn")["rel12"].mean()
    cell = tr.groupby(["arch", "qn"])["rel12"].agg(["mean", "count"])
    w = cell["count"] / (cell["count"] + K_SHRINK)
    loc = w * cell["mean"] + (1 - w) * pooled.reindex(cell.index.get_level_values("qn")).values
    tloc = pd.Series(loc.reindex(pd.MultiIndex.from_arrays([tr["arch"], tr["qn"]])).values, index=tr.index)
    e = (tr["rel12"] - tloc) / np.exp(tr["R2"])
    qp = e.quantile([0.10, 0.90])
    qt = e.groupby(tr["arch"]).quantile([0.10, 0.90]).unstack()
    nt = tr.groupby("arch").size()
    q = {k: ((float(qt.loc[k, 0.10]), float(qt.loc[k, 0.90])) if k in nt.index and nt[k] >= N_TYPE_MIN else (float(qp[0.10]), float(qp[0.90])))
         for k in L.TYPES}
    return loc, pooled, q


def evidence() -> dict:
    """Holdout outcomes shown next to the scores (doc 07 §7.1 and §8.1)."""
    out = {}
    r = pd.read_pickle(U.DATA / "risk_scores.pkl")
    r = r[(r["as_of"] >= "2017-01-31") & r["dd_event"].notna() & r["R1"].notna()].copy()
    r["q"] = np.ceil(r.groupby("as_of")["R1"].rank(pct=True) * 5).clip(1, 5)
    g = r[r["sample"] == "holdout"].groupby("q")
    out["risk_quintile"] = {int(k): {"dd35_rate": float(v["dd_event"].mean()), "fvol_median": float(v["fvol_12m"].median()),
                                     "mdd_median": float(v["fmdd_12m"].median())} for k, v in g}
    iv = pd.read_pickle(U.DATA / "intervals.pkl")
    h = iv[(iv["sample"] == "holdout") & (iv["as_of"] >= "2017-01-31") & iv["rel12"].notna() & (iv["arch"] == P4)]
    out["growth_quintile"] = {int(k): {"rel_median": float(v["rel12"].median()), "beat_rate": float((v["rel12"] > 0).mean()), "n": int(len(v))}
                              for k, v in h.groupby("qn")}
    v = pd.read_csv(U.HERE / "results" / "q02_verdict_holdout.csv", index_col=0).loc[P4]
    out["growth_validation"] = {"ic_12m": float(v["IC_12mN"]), "t": float(v["t"]), "pos_years": int(v["pos_years"]), "years": int(v["years"]),
                                "ls_net_ann": float(v["ls_net_ann"])}
    c = pd.read_csv(U.HERE / "results" / "interval_coverage_holdout.csv", index_col=0)
    out["interval_coverage"] = {k: float(c.loc[k, "coverage"]) for k in c.index}
    hr = pd.read_csv(U.HERE / "results" / "holdout_risk.csv")
    out["risk_validation"] = {"ic_vol": float(hr[(hr.model == "R1") & (hr.scope == "ALL")]["IC_vol"].iloc[0]),
                              "auc_dd35": float(hr[(hr.model == "R1") & (hr.scope == "ALL")]["AUC_dd"].iloc[0])}
    return out


# ---------------------------------------------------------------- 3. scoring
def _pos(v, arr) -> float:
    """Percentile position (0..1) of v among the non-missing values of arr (mid-rank)."""
    arr = arr[~np.isnan(arr)]
    if np.isnan(v) or len(arr) == 0:
        return np.nan
    return float(((arr < v).sum() + 0.5 * (arr == v).sum()) / len(arr))


def _quint(p) -> int | None:
    return None if p is None or np.isnan(p) else int(min(5, max(1, np.ceil(p * 5))))


def _growth(f: pd.DataFrame) -> dict:
    """P4 score for every stock: exact inside the P4 group, 'as if P4' (ranked against the P4 peers) outside it."""
    W = Q.playbook_weights()[P4]
    fam = {}
    for s in W:
        fam.setdefault(L.FAM_OF[s], []).append(s)
    peers = f[f["arch"] == P4]
    n = len(peers)
    # coefficients of the risk matching inside the P4 group (same regression as Q.neutral)
    g = peers["M2"]
    r = (g.rank(pct=True) - 0.5 - 0.5 / g.count()).values
    ok = ~np.isnan(r)
    C = peers[Q.CTRL].values
    b, *_ = np.linalg.lstsq(C[ok] - C[ok].mean(axis=0), r[ok] - r[ok].mean(), rcond=None)
    pv = {s: (L.SIGNALS[s] * peers[s]).values.astype(float) for s in W}
    pfam = {k: peers[["z_" + s for s in v]].mean(axis=1).values for k, v in fam.items()}
    pm2, pm2n = peers["M2"].values.astype(float), peers["M2n"].values.astype(float)
    pc = {c: peers[src].values.astype(float) for c, src in (("c_beta", "beta"), ("c_vol", "vol12"), ("c_mcap", "mcap"))}
    out = {}
    for _, x in f.iterrows():
        if x["arch"] == P4:
            fz = {k: x[["z_" + s for s in v]].astype(float).mean() for k, v in fam.items()}
            q = _pos(x["M2n"], pm2n)
            cov = int(x[["z_" + s for s in W]].notna().sum())
            exact = True
        else:
            z = {s: (_pos(L.SIGNALS[s] * x[s], pv[s]) - 0.5) if s != "val_resid" and pd.notna(x[s]) else np.nan for s in W}
            fz = {k: np.nanmean([z[s] for s in v]) if any(not np.isnan(z[s]) for s in v) else np.nan for k, v in fam.items()}
            ww = np.array([W[s] for s in W])
            zz = np.array([z[s] for s in W])
            m = ~np.isnan(zz)
            cov = int(m.sum())
            if cov < 8:
                out[x["ticker"]] = None
                continue
            score = float((zz[m] * ww[m]).sum() / ww[m].sum())
            ri = _pos(score, pm2) - 0.5
            ci = np.array([(_pos(x[src], pc[c]) - 0.5) if pd.notna(x[src]) else 0.0 for c, src in (("c_beta", "beta"), ("c_vol", "vol12"), ("c_mcap", "mcap"))])
            q = _pos(ri - float(ci @ b), pm2n)
            exact = False
        if q is None or np.isnan(q):
            out[x["ticker"]] = None
            continue
        out[x["ticker"]] = {"pctl": round(q * 100), "quintile": _quint(q), "exact": exact, "n_peers": n, "signals_used": cov, "signals_total": len(W),
                            "families": {k: (None if np.isnan(v) else round(_pos(v, pfam[k]) * 100)) for k, v in fz.items()}}
    return out


def score(panel: pd.DataFrame, d: str) -> dict:
    from .run_holdout2 import frozen, q_score
    x = panel[panel["arch"].isin(L.TYPES)].copy()
    x = L.rank_signals(L.derive(CL.clean(x))).reset_index(drop=True)
    x["M0"], x["M2"] = Q.m0_gen(x), Q.m2_playbook(x)
    f = Q.neutral_scores(Q.add_controls(x), ["M0", "M2"])
    models = {k: (m if m in ("M0", "M1", "M2") else "M0") for k, m in frozen()["models"].items()}
    f["Q"] = q_score(f, models)
    f["qn"] = np.ceil(f.groupby("arch")["Q"].rank(pct=True) * 5).clip(1, 5)
    # risk
    rd = R.prep(f)
    X, A, _, _ = _risk_design(rd)
    b1, b2, n_tr, last_tr = risk_coefs(d)
    f["R1"], f["R2"] = X @ b1, A @ b2
    f["risk_p"] = f["R1"].rank(pct=True)
    f["risk_p_type"] = f.groupby("arch")["R1"].rank(pct=True)
    # interval
    loc, pooled, q = interval_tables(d)
    growth = _growth(f)
    ev = evidence()
    tick = {}
    for _, r in f.iterrows():
        t, a = r["ticker"], r["arch"]
        has_vol = pd.notna(r["vol12"])
        rq = _quint(r["risk_p"])
        vol = float(np.exp(r["R2"]))

        def band(arch, qn):
            if qn is None or np.isnan(qn):
                return None
            lc = loc.get((arch, qn), pooled.get(qn, np.nan))
            if np.isnan(lc):
                lc = float(pooled.get(qn, 0.0))
            # a relative return cannot be much below -100%: clip the lower bound for presentation
            return {"type": arch, "lo": round(max(-1.0, float(lc + vol * q[arch][0])), 3), "hi": round(float(lc + vol * q[arch][1]), 3), "center": round(float(lc), 3)}

        g = growth.get(t)
        tick[t] = {
            "type": a, "sample": r["sample"], "mcap": None if pd.isna(r["mcap"]) else float(r["mcap"]),
            "risk": None if not has_vol else {
                "pctl": round(float(r["risk_p"]) * 100), "quintile": rq, "pctl_in_type": round(float(r["risk_p_type"]) * 100),
                "vol12": round(float(r["vol12"]), 3), "beta": None if pd.isna(r["beta"]) else round(float(r["beta"]), 2),
                "mdd12": None if pd.isna(r["mdd12"]) else round(float(r["mdd12"]), 3), **ev["risk_quintile"].get(rq, {})},
            "interval": band(a, r["qn"]) if has_vol else None,
            "growth": g,
            "interval_as_growth": (band(P4, g["quintile"]) if g and has_vol and a != P4 else None),
        }
    ts = pd.Timestamp(d)
    return {"as_of": d, "built": datetime.now().isoformat(timespec="seconds"), "types_as_of": f"{ts.year if ts.month >= 5 else ts.year - 1}-04-30",
            "n_universe": int(len(f)), "n_by_type": {k: int(v) for k, v in f["arch"].value_counts().items()},
            "risk_fit": {"rows": n_tr, "last_formation_month": last_tr}, "evidence": ev,
            "family_names": FAM_ZH, "tickers": tick}


def build(d: str | None = None, refresh: bool = False):
    d = d or last_date()
    res = score(panel_at(d, refresh=refresh), d)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{d}.json").write_text(json.dumps(res, ensure_ascii=False))
    n = res["n_by_type"]
    print(f"live snapshot {d}: {res['n_universe']} stocks; by type {n}")
    g = [v["growth"]["pctl"] for v in res["tickers"].values() if v["growth"] and v["growth"]["exact"]]
    print("P4 stocks scored:", len(g), "| risk scored:", sum(1 for v in res["tickers"].values() if v["risk"]))
    return res


def latest() -> dict | None:
    fs = sorted(OUT.glob("*.json"))
    return json.loads(fs[-1].read_text()) if fs else None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        dates = [x for x in sys.argv[2:] if not x.startswith("--")]
        build(dates[0] if dates else None, refresh="--refresh" in sys.argv)
    else:
        s = latest()
        t = sys.argv[2].upper()
        print("snapshot", s["as_of"])
        print(json.dumps(s["tickers"].get(t), ensure_ascii=False, indent=1))
