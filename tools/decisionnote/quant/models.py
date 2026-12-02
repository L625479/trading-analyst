"""Model ladder L0–L5 (quant/spec_q0_1.yaml). All trained models are walk-forward: expanding window, purge = horizon, embargo = 1 month,
refit every January, parameters estimated on the development sample only and applied to every stock (so holdout stocks are
out-of-sample in both stock and time).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import lab as L

H_TRAIN = 3          # months (training target horizon)
BURN_IN = 36         # months
RIDGE = L.SPEC["ladder"]["hyperparameters"]["ridge"]
GBM = L.SPEC["ladder"]["hyperparameters"]["gbm"]
LAM1 = RIDGE["overlap_factor"] / RIDGE["prior_sd_beta"] ** 2
LAM2 = RIDGE["overlap_factor"] / RIDGE["prior_sd_delta"] ** 2
SIGS = list(L.SIGNALS)
ZC = ["z_" + c for c in SIGS]


# ---------------------------------------------------------------- parameter-free rungs
def l0_gen(d):
    return d[["fu_" + f for f in L.FAMILIES]].mean(axis=1)


def l1_peer(d):
    return d[["fz_" + f for f in L.FAMILIES]].mean(axis=1)


def playbook_weights() -> dict:
    """type -> {signal: weight}; family weight spread equally over the family's signals (value family: only the type's anchors)."""
    pb = L.SPEC["playbook"]
    out = {}
    for t in L.TYPES:
        w = {}
        for fam, fw in pb[t].items():
            sigs = list(L.FAMILIES[fam])
            if fam == "value" and t in pb["anchors"]:
                sigs = pb["anchors"][t]
            for s in sigs:
                w[s] = fw / len(sigs)
        out[t] = w
    return out


def l2_playbook(d):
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


# ---------------------------------------------------------------- walk-forward scaffolding
def refit_schedule(months: list[str]):
    """[(refit_month_index, [indices of months predicted with that fit])]"""
    out = []
    i = BURN_IN
    while i < len(months):
        j = i + 1
        while j < len(months) and not months[j].startswith(months[j][:4] + "-01"):
            j += 1
        out.append((i, list(range(i, j))))
        i = j
    return out


def _X(d):
    return d[ZC].fillna(0.0).values * L.SQ12


def _design_typed(X, arch):
    blocks = [X]
    for t in L.TYPES:
        blocks.append(X * (arch == t)[:, None])
    return np.hstack(blocks)


def fit_ridge(X, y, typed_arch=None, lam1=LAM1, lam2=LAM2):
    if typed_arch is None:
        A, pen = X, np.full(X.shape[1], lam1)
    else:
        A = _design_typed(X, typed_arch)
        J = X.shape[1]
        pen = np.concatenate([np.full(J, lam1), np.full(J * len(L.TYPES), lam2)])
    return np.linalg.solve(A.T @ A + np.diag(pen), A.T @ y)


def walk_forward(d: pd.DataFrame, dev_mask: pd.Series, which=("L3p", "L3t", "L4p", "L4t"), lam_scale=1.0, gbm_iter=None,
                 keep_coefs=False):
    """Returns DataFrame of scores (index = d.index) and optionally the fitted ridge coefficients per refit."""
    months = sorted(d["as_of"].unique())
    mi = d["as_of"].map({m: i for i, m in enumerate(months)}).values
    arch = d["arch"].values
    X = _X(d)
    y = d["y3z_dev"].values
    out = {k: np.full(len(d), np.nan) for k in which}
    coefs = []
    dev = dev_mask.values
    tcode = pd.Categorical(d["arch"], categories=L.TYPES).codes.astype(float)
    Xg = d[ZC].values
    for r, pred_idx in refit_schedule(months):
        tr = dev & (mi <= r - H_TRAIN - 1) & ~np.isnan(y)
        te = np.isin(mi, pred_idx)
        if "L3p" in which:
            b = fit_ridge(X[tr], y[tr], lam1=LAM1 * lam_scale)
            out["L3p"][te] = X[te] @ b
            if keep_coefs:
                coefs.append(("L3p", months[r], b))
        if "L3t" in which:
            b = fit_ridge(X[tr], y[tr], arch[tr], LAM1 * lam_scale, LAM2 * lam_scale)
            out["L3t"][te] = _design_typed(X[te], arch[te]) @ b
            if keep_coefs:
                coefs.append(("L3t", months[r], b))
        if "L4p" in which or "L4t" in which:
            from sklearn.ensemble import HistGradientBoostingRegressor as HGB
            kw = dict(max_depth=GBM["max_depth"], learning_rate=GBM["learning_rate"], max_iter=gbm_iter or GBM["max_iter"],
                      min_samples_leaf=GBM["min_samples_leaf"], l2_regularization=GBM["l2_regularization"],
                      early_stopping=False, random_state=0)
            if "L4p" in which:
                m = HGB(**kw).fit(Xg[tr], y[tr])
                out["L4p"][te] = m.predict(Xg[te])
            if "L4t" in which:
                Xt = np.column_stack([Xg, tcode])
                m = HGB(categorical_features=[Xg.shape[1]], **kw).fit(Xt[tr], y[tr])
                out["L4t"][te] = m.predict(Xt[te])
    res = pd.DataFrame(out, index=d.index)
    return (res, coefs) if keep_coefs else res


def zscore_in_group(d, col):
    g = d.groupby(["as_of", "arch"])[col]
    return (d[col] - g.transform("mean")) / g.transform("std").replace(0, np.nan)


def all_scores(d: pd.DataFrame, dev_mask: pd.Series) -> pd.DataFrame:
    """Adds L0..L5 columns. d must contain y3z_dev (training target computed on the development sample only)."""
    d = d.copy()
    d["L0"], d["L1"], d["L2"] = l0_gen(d), l1_peer(d), l2_playbook(d)
    wf = walk_forward(d, dev_mask)
    for c in wf:
        d[c] = wf[c]
    zs = pd.concat([zscore_in_group(d, c) for c in ("L1", "L3t", "L4t")], axis=1)
    d["L5"] = zs.mean(axis=1).where(zs.notna().all(axis=1))
    return d
