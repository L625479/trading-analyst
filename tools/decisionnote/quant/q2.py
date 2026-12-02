"""q0.2 (quant/spec_q0_2.yaml): risk-matched targets and scores, and the model ladder M0–M6.

neutral(d, col)   rank within (month, type), then the residual on the same-group ranks of beta, volatility and market cap.
                  Always computed inside the DataFrame passed in (development rows, or holdout rows — never mixed).
ICW (M3)          stability-selected IC-weighted composite: a signal is used only if its training-period IC against the
                  risk-matched 12-month target is positive (agrees with the prior sign) and positive in >= 60% of training years.
All trained models are walk-forward (purge 12 months + embargo 1 month, refit each January, development sample only).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from . import evalq as E
from . import lab as L
from . import models as M

SPEC2 = yaml.safe_load((Path(__file__).resolve().parent / "spec_q0_2.yaml").read_text())
FAMS = SPEC2["signals"]["families"]
SIGS = [s for s in L.SIGNALS if L.FAM_OF[s] in FAMS]
ZC = ["z_" + s for s in SIGS]
LADDER = SPEC2["ladder"]["order"]
H = 12
HP = SPEC2["ladder"]["hyperparameters"]
LAM1 = HP["ridge"]["overlap_factor"] / HP["ridge"]["prior_sd_beta"] ** 2
LAM2 = HP["ridge"]["overlap_factor"] / HP["ridge"]["prior_sd_delta"] ** 2
ICW = HP["icw"]
CTRL = ["c_beta", "c_vol", "c_mcap"]
OWN_MIN = 30
for _h in ("3m", "6m", "12m"):
    E.NW_LAG[_h + "N"] = E.NW_LAG[_h]


# ---------------------------------------------------------------- risk matching
def add_controls(d: pd.DataFrame) -> pd.DataFrame:
    """Within-(month, type) percentile ranks of the three controls, inside this DataFrame. Missing -> 0 (neutral)."""
    d = d.copy()
    g = [d["as_of"], d["arch"]]
    for c, src in (("c_beta", "beta"), ("c_vol", "vol12"), ("c_mcap", "mcap")):
        d[c] = (d[src].groupby(g).rank(pct=True) - 0.5).fillna(0.0)
    return d


def neutral(d: pd.DataFrame, col: str, scale: float = 1.0) -> pd.Series:
    """N(x) of the spec. d must come from add_controls()."""
    g = d.groupby(["as_of", "arch"])[col]
    n = g.transform("count")
    r = (g.rank(pct=True) - 0.5 - 0.5 / n).where(n >= 5).values
    C = d[CTRL].values
    a = pd.Categorical(d["arch"], categories=L.TYPES).codes
    out = np.full(len(d), np.nan)
    for _, ix in d.groupby("as_of").indices.items():
        ok = ix[~np.isnan(r[ix])]
        if len(ok) < 20:
            out[ok] = r[ok]
            continue
        y, X, ak = r[ok].copy(), C[ok].copy(), a[ok]
        for k in np.unique(ak):
            mk = ak == k
            y[mk] -= y[mk].mean()
            X[mk] -= X[mk].mean(axis=0)
        b, *_ = np.linalg.lstsq(X, y, rcond=None)
        res = y - X @ b
        for k in np.unique(ak):
            mk = ak == k
            if mk.sum() >= OWN_MIN:
                bk, *_ = np.linalg.lstsq(X[mk], y[mk], rcond=None)
                res[mk] = y[mk] - X[mk] @ bk
        out[ok] = res
    return pd.Series(out * scale, index=d.index)


def add_targets(d: pd.DataFrame, hs=("3m", "6m", "12m")) -> pd.DataFrame:
    """ret_{h}N = risk-matched forward return (rank residual), inside this DataFrame."""
    for h in hs:
        d[f"ret_{h}N"] = neutral(d, f"ret_{h}")
    return d


def neutral_scores(d: pd.DataFrame, cols) -> pd.DataFrame:
    for c in cols:
        d[c + "n"] = neutral(d, c)
    return d


# ---------------------------------------------------------------- parameter-free rungs
def m0_gen(d):
    return d[["fu_" + f for f in FAMS]].mean(axis=1)


def m1_peer(d):
    return d[["fz_" + f for f in FAMS]].mean(axis=1)


def playbook_weights() -> dict:
    W = M.playbook_weights()
    return {t: {s: w for s, w in ws.items() if s in SIGS} for t, ws in W.items()}


def m2_playbook(d):
    W = playbook_weights()
    s = pd.Series(np.nan, index=d.index)
    for t, w in W.items():
        m = d["arch"] == t
        if not m.any():
            continue
        Z = d.loc[m, ["z_" + c for c in w]]
        ww = np.array(list(w.values()))
        num = (Z.fillna(0).values * ww).sum(axis=1)
        den = (Z.notna().values * ww).sum(axis=1)
        s.loc[m] = np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)
    return s


# ---------------------------------------------------------------- M3: stability-selected IC weights
def ic_panel(dev: pd.DataFrame, months: list[str], target: str):
    """IC[j, k, m] of each signal vs the target inside (month, type); N[k, m] = stocks with a target."""
    J, K, T = len(SIGS), len(L.TYPES), len(months)
    IC, N = np.full((J, K, T), np.nan), np.zeros((K, T))
    mpos = {m: i for i, m in enumerate(months)}
    for (m, a), g in dev.groupby(["as_of", "arch"]):
        y = g[target].values
        ok = ~np.isnan(y)
        if ok.sum() < ICW["min_group"]:
            continue
        k, i = L.TYPES.index(a), mpos[m]
        N[k, i] = ok.sum()
        Z = g[ZC].values
        for j in range(J):
            mk = ok & ~np.isnan(Z[:, j])
            if mk.sum() >= ICW["min_group"]:
                IC[j, k, i] = E._spearman(Z[mk, j], y[mk])
    return IC, N


def _stats(series: np.ndarray, years: np.ndarray):
    """series: J x T. Returns mean IC and the share of calendar years (>= 6 months of data) with a positive mean."""
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mean = np.nanmean(series, axis=1)
        pos, tot = np.zeros(series.shape[0]), np.zeros(series.shape[0])
        for y in np.unique(years):
            sub = series[:, years == y]
            valid = (~np.isnan(sub)).sum(axis=1) >= ICW["min_months_per_year"]
            ym = np.nanmean(sub, axis=1)
            pos += valid & (ym > 0)
            tot += valid
    share = np.where(tot > 0, pos / np.where(tot > 0, tot, 1), 0.0)
    return mean, share


def _weights(mean, share):
    sel = (mean > 0) & (share >= ICW["stable_share"])
    w = np.where(sel, mean, 0.0)
    fam = np.array([L.FAM_OF[s] for s in SIGS])
    for f in FAMS:
        k = sel & (fam == f)
        if k.sum() > 1:
            w[k] /= k.sum()
    return w


def icw_weights(IC, N, months, r):
    """Weights fitted with formation months <= r - 13. Returns (pooled w [J], typed W [K, J], diagnostics)."""
    tr = np.arange(len(months)) <= r - H - 1
    ICt, Nt = IC[:, :, tr], N[:, tr]
    years = np.array([m[:4] for m in months])[tr]
    wn = np.where(np.isnan(ICt), 0.0, Nt[None, :, :])
    den = wn.sum(axis=1)
    pooled = np.nansum(np.where(np.isnan(ICt), 0.0, ICt) * wn, axis=1) / np.where(den > 0, den, np.nan)
    mp, sp = _stats(pooled, years)
    w = _weights(mp, sp)
    W, diag = np.zeros((len(L.TYPES), len(SIGS))), []
    for k in range(len(L.TYPES)):
        nk = Nt[k][Nt[k] > 0]
        s_k = (np.median(nk) / (np.median(nk) + ICW["shrink_n0"])) if len(nk) else 0.0
        typed = np.where(np.isnan(ICt[:, k, :]), pooled, s_k * ICt[:, k, :] + (1 - s_k) * pooled)
        mk, sk = _stats(typed, years)
        W[k] = _weights(mk, sk)
        diag.append((s_k, mk, sk))
    return w, W, (mp, sp, diag)


def icw_scores(d: pd.DataFrame, dev_mask: pd.Series, target_col: str, keep=False):
    months = sorted(d["as_of"].unique())
    mi = d["as_of"].map({m: i for i, m in enumerate(months)}).values
    IC, N = ic_panel(d[dev_mask.values], months, target_col)
    X0 = d[ZC].fillna(0.0).values
    kcode = pd.Categorical(d["arch"], categories=L.TYPES).codes
    fallback = m1_peer(d).values
    p, t = np.full(len(d), np.nan), np.full(len(d), np.nan)
    log = []
    sched = M.refit_schedule(months) + ([(len(months), [])] if keep else [])
    for r, pred_idx in sched:
        w, W, (mp, sp, diag) = icw_weights(IC, N, months, r)
        label = months[r] if r < len(months) else "final"
        te = np.isin(mi, pred_idx)
        if te.any():
            p[te] = X0[te] @ w / w.sum() if w.sum() > 0 else fallback[te]
            for k in range(len(L.TYPES)):
                mk = te & (kcode == k)
                if mk.any():
                    t[mk] = X0[mk] @ W[k] / W[k].sum() if W[k].sum() > 0 else fallback[mk]
        if keep:
            for j, s in enumerate(SIGS):
                log.append({"refit": label, "type": "POOLED", "signal": s, "family": L.FAM_OF[s], "mean_ic": mp[j], "pos_year_share": sp[j],
                            "weight": w[j] / w.sum() if w.sum() > 0 else 0.0})
                for k, tname in enumerate(L.TYPES):
                    s_k, mk_, sk_ = diag[k]
                    log.append({"refit": label, "type": tname, "signal": s, "family": L.FAM_OF[s], "mean_ic": mk_[j], "pos_year_share": sk_[j],
                                "weight": W[k, j] / W[k].sum() if W[k].sum() > 0 else 0.0, "shrink": s_k})
    out = pd.DataFrame({"M3p": p, "M3t": t}, index=d.index)
    return (out, pd.DataFrame(log)) if keep else out


# ---------------------------------------------------------------- M4 / M5: ridge and boosted trees on the neutral target
def walk_forward(d: pd.DataFrame, dev_mask: pd.Series, target_col: str, which=("M4p", "M4t", "M5p", "M5t"), keep_coefs=False):
    months = sorted(d["as_of"].unique())
    mi = d["as_of"].map({m: i for i, m in enumerate(months)}).values
    arch = d["arch"].values
    X = d[ZC].fillna(0.0).values * L.SQ12
    Xg = d[ZC].values
    y = d[target_col].values
    dev = dev_mask.values
    tcode = pd.Categorical(d["arch"], categories=L.TYPES).codes.astype(float)
    out = {k: np.full(len(d), np.nan) for k in which}
    coefs = []
    for r, pred_idx in M.refit_schedule(months):
        tr = dev & (mi <= r - H - 1) & ~np.isnan(y)
        te = np.isin(mi, pred_idx)
        if "M4p" in which:
            b = M.fit_ridge(X[tr], y[tr], lam1=LAM1)
            out["M4p"][te] = X[te] @ b
            if keep_coefs:
                coefs.append(("M4p", months[r], b))
        if "M4t" in which:
            b = M.fit_ridge(X[tr], y[tr], arch[tr], LAM1, LAM2)
            out["M4t"][te] = M._design_typed(X[te], arch[te]) @ b
            if keep_coefs:
                coefs.append(("M4t", months[r], b))
        if "M5p" in which or "M5t" in which:
            from sklearn.ensemble import HistGradientBoostingRegressor as HGB
            g = HP["gbm"]
            kw = dict(max_depth=g["max_depth"], learning_rate=g["learning_rate"], max_iter=g["max_iter"],
                      min_samples_leaf=g["min_samples_leaf"], l2_regularization=g["l2_regularization"], early_stopping=False,
                      random_state=0)
            if "M5p" in which:
                out["M5p"][te] = HGB(**kw).fit(Xg[tr], y[tr]).predict(Xg[te])
            if "M5t" in which:
                Xt = np.column_stack([Xg, tcode])
                out["M5t"][te] = HGB(categorical_features=[Xg.shape[1]], **kw).fit(Xt[tr], y[tr]).predict(Xt[te])
    res = pd.DataFrame(out, index=d.index)
    return (res, coefs) if keep_coefs else res


def all_scores(d: pd.DataFrame, dev_mask: pd.Series, target_col="yN12_dev"):
    """Adds M0..M6 (raw scores; neutralise inside the evaluation sample before use). Returns (d, ICW weight log)."""
    d = d.copy()
    d["M0"], d["M1"], d["M2"] = m0_gen(d), m1_peer(d), m2_playbook(d)
    icw, log = icw_scores(d, dev_mask, target_col, keep=True)
    wf = walk_forward(d, dev_mask, target_col)
    for src in (icw, wf):
        for c in src:
            d[c] = src[c]
    zs = pd.concat([M.zscore_in_group(d, c) for c in ("M1", "M3t", "M5t")], axis=1)
    d["M6"] = zs.mean(axis=1).where(zs.notna().all(axis=1))
    return d, log
