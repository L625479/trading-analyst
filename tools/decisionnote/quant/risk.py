"""Risk module (spec: risk_module). Predicts forward 12-month realised volatility; the same score ranks drawdown risk.

R0: trailing 12-month volatility only.
R1: pooled ridge on price-risk and balance-sheet features.
R2: R1 + type intercepts + type-specific coefficient deviations shrunk towards the pooled ones (partial pooling).
Walk-forward: expanding window, purge 12 months + 1 month embargo, refit every January, fitted on the development sample only.

python3 -m quant.risk            # development-sample evaluation, writes quant/results/dev_risk.csv
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import evalq as E
from . import lab as L
from . import models as M
from . import universe as U

RES = U.HERE / "results"
H = 12
LAM1, LAM2 = 10.0, 3000.0          # weak penalty on pooled coefficients, strong shrinkage of type deviations (fixed a priori)
FEATS = ["lvol12", "lvol3", "beta", "livol", "mdd12", "lmcap", "nd_ebitda_c", "icr_c", "cash_a", "m_ttm", "loss", "acc_ttm", "sh_chg", "asset_g"]
EVENT_DD = -0.35


def prep(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["lvol12"], d["lvol3"], d["livol"] = np.log(d["vol12"]), np.log(d["vol3"]), np.log(d["ivol"])
    d["y_lvol"] = np.log(d["fvol_12m"])
    d["dd_event"] = (d["fmdd_12m"] <= EVENT_DD).astype(float).where(d["fmdd_12m"].notna())
    for c in FEATS:      # winsorise at 1/99 within month, then standardise within month; missing -> 0
        g = d.groupby("as_of")[c]
        lo, hi = g.transform(lambda x: x.quantile(0.01)), g.transform(lambda x: x.quantile(0.99))
        v = d[c].clip(lo, hi)
        d["r_" + c] = ((v - v.groupby(d["as_of"]).transform("mean")) / v.groupby(d["as_of"]).transform("std")).fillna(0.0)
    # level anchor: cross-sectional mean of trailing log-vol in the month (known at formation)
    d["lvl"] = d.groupby("as_of")["lvol12"].transform("mean")
    return d


def walk_forward(d: pd.DataFrame, dev_mask) -> pd.DataFrame:
    months = sorted(d["as_of"].unique())
    mi = d["as_of"].map({m: i for i, m in enumerate(months)}).values
    arch = d["arch"].values
    X = np.column_stack([np.ones(len(d)), d["lvl"].values] + [d["r_" + c].values for c in FEATS])
    y = d["y_lvol"].values
    D = np.column_stack([(arch == t).astype(float) for t in L.TYPES])
    J = X.shape[1]
    out = {"R1": np.full(len(d), np.nan), "R2": np.full(len(d), np.nan)}
    coefs = {}
    for r, pred in M.refit_schedule(months):
        tr = dev_mask.values & (mi <= r - H - 1) & ~np.isnan(y) & ~np.isnan(X).any(axis=1)
        te = np.isin(mi, pred)
        pen = np.concatenate([[0, 0], np.full(J - 2, LAM1)])
        b1 = np.linalg.solve(X[tr].T @ X[tr] + np.diag(pen), X[tr].T @ y[tr])
        out["R1"][te] = X[te] @ b1
        Xf = X[:, 2:]
        A = np.hstack([X, D] + [Xf * D[:, [k]] for k in range(D.shape[1])])
        pen2 = np.concatenate([pen, np.full(D.shape[1], 50.0), np.full(Xf.shape[1] * D.shape[1], LAM2)])
        b2 = np.linalg.solve(A[tr].T @ A[tr] + np.diag(pen2), A[tr].T @ y[tr])
        out["R2"][te] = A[te] @ b2
        coefs[months[r]] = (b1, b2)
    res = pd.DataFrame(out, index=d.index)
    res["R0"] = d["lvol12"]
    return res, coefs


def _auc(score, y):
    s, y = np.asarray(score), np.asarray(y)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    if n1 < 3 or n0 < 3:
        return np.nan
    r = pd.Series(s).rank().values
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def evaluate(dd: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for m in ("R0", "R1", "R2"):
        for scope in ("ALL",) + tuple(L.TYPES):
            sub = dd if scope == "ALL" else dd[dd["arch"] == scope]
            ic, auc = [], []
            for _, g in sub.groupby("as_of"):
                g1 = g[[m, "fvol_12m"]].dropna()
                if len(g1) >= 8:
                    ic.append(E._spearman(g1[m].values, g1["fvol_12m"].values))
                g2 = g[[m, "dd_event"]].dropna()
                if len(g2) >= 8:
                    auc.append(_auc(g2[m].values, g2["dd_event"].values))
            mu, t, n = E.nw(ic, 12)
            row = {"model": m, "scope": scope, "IC_vol": mu, "t": t, "AUC_dd": np.nanmean(auc) if len(auc) else np.nan}
            if m != "R0":
                z = sub[[m, "y_lvol"]].dropna()
                row["R2_oos"] = 1 - ((z["y_lvol"] - z[m]) ** 2).sum() / ((z["y_lvol"] - z["y_lvol"].mean()) ** 2).sum()
                row["bias"] = (z[m] - z["y_lvol"]).mean()
            rows.append(row)
    return pd.DataFrame(rows)


def scored(d: pd.DataFrame, dev_mask) -> pd.DataFrame:
    d = prep(d)
    res, coefs = walk_forward(d, dev_mask)
    for c in res:
        d[c] = res[c]
    return d, coefs


def main():
    pd.set_option("display.width", 250)
    d = L.prepared()
    dev = d["sample"].isin(("old", "dev_new"))
    d, coefs = scored(d, dev)
    d[["ticker", "as_of", "arch", "sample", "R0", "R1", "R2", "y_lvol", "fvol_12m", "fmdd_12m", "dd_event"]].to_pickle(U.DATA / "risk_scores.pkl")
    dd = d[dev & (d["as_of"] >= "2017-01-31")]
    ev = evaluate(dd)
    ev.to_csv(RES / "dev_risk.csv", index=False)
    print(ev.pivot(index="scope", columns="model", values="IC_vol").round(3).to_string())
    print(ev.pivot(index="scope", columns="model", values="AUC_dd").round(3).to_string())
    print(ev[ev.model != "R0"].pivot(index="scope", columns="model", values="R2_oos").round(3).to_string())
    from .run_holdout2 import USED
    if USED.exists():      # the risk models were fully specified a priori; holdout is evaluated only after the alpha holdout run
        eh = evaluate(d[(d["sample"] == "holdout") & (d["as_of"] >= "2017-01-31")])
        eh.to_csv(RES / "holdout_risk.csv", index=False)
        print("\nHOLDOUT")
        print(eh.pivot(index="scope", columns="model", values="IC_vol").round(3).to_string())
        print(eh.pivot(index="scope", columns="model", values="AUC_dd").round(3).to_string())
        print(eh[eh.model != "R0"].pivot(index="scope", columns="model", values="R2_oos").round(3).to_string())
    # calibration of the level by formation year (dev): mean predicted vs realised log-vol
    cal = dd.dropna(subset=["R1", "y_lvol"]).groupby(dd["as_of"].str[:4])[["R0", "R1", "y_lvol"]].mean()
    cal.to_csv(RES / "dev_risk_calibration_by_year.csv")
    print("\nmean log-vol by formation year (dev): trailing, predicted, realised")
    print(cal.round(3).to_string())
    # latest pooled coefficients
    last = sorted(coefs)[-1]
    b1 = coefs[last][0]
    print("R1 coefficients at", last)
    print(pd.Series(b1, index=["const", "lvl"] + FEATS).round(3).to_string())


if __name__ == "__main__":
    main()
