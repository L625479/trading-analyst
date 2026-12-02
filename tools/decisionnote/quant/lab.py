"""Signal preparation for the quant model: derived fields, within-type percentile ranks, family composites, targets.

Everything here follows quant/spec_q0_1.yaml (pre-registered). Nothing in this file looks at returns except `targets()`.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from . import universe as U

HERE = Path(__file__).resolve().parent
SPEC = yaml.safe_load((HERE / "spec_q0_1.yaml").read_text())
TYPES = ["P1_early", "P2_distress_turn", "P3_deep_cyclical", "P4_growth", "P5_cyclical", "P6_quality",
         "P7_defensive_income", "P8_mature_value"]
SHORT = {t: t.split("_")[0] for t in TYPES}
FAMILIES = {f: {k: (1 if str(v).strip() == "+" else -1) for k, v in sigs.items()}
            for f, sigs in SPEC["signals"].items() if f != "notes"}
SIGNALS = {k: s for sigs in FAMILIES.values() for k, s in sigs.items()}
FAM_OF = {k: f for f, sigs in FAMILIES.items() for k in sigs}
GROUP_MIN = 20
SQ12 = np.sqrt(12.0)


def load(samples=("old", "dev_new", "holdout")) -> pd.DataFrame:
    from . import features as FT
    from . import clean as CL
    d = FT.load_panel(samples)
    d = d[d["arch"].isin(TYPES)].copy()
    return CL.clean(d)          # data repairs (DEVIATIONS.md #4, #5): market-cap unit errors, CHRD splice


# ---------------------------------------------------------------- derived fields (no returns)
def derive(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    inf = [np.inf, -np.inf]
    d["nd_ebitda_c"] = d["nd_ebitda"].clip(-5, 10)
    d.loc[(d["ebitda"] <= 0) & (d["debt"] > 0), "nd_ebitda_c"] = 10
    d["icr_c"] = d["icr"].clip(-10, 50)
    d["bp"] = (1 / d["pb"]).where(d["pb"] > 0)
    d["sales_ev"] = (1 / d["evs"]).where(d["evs"] > 0)
    d["ey_norm"] = np.where((d["ev_norm_ebit"] > 0) & (d["ev_norm_ebit"] < 1e8), 1 / d["ev_norm_ebit"], -0.05)
    d.loc[d["ev_norm_ebit"].isna(), "ey_norm"] = np.nan
    d["ep_ttm"] = d["ep_ttm"].fillna(d["ep"])
    d["fcfy_ttm"] = d["fcfy_ttm"].fillna(d["fcf_yield"])
    d["acc_ttm"] = d["acc_ttm"].fillna(d["accruals"])
    d["m_ttm"] = d["m_ttm"].fillna(d["op_margin"])
    d["runway_c"] = d["runway_m"].clip(upper=60)
    d["lmcap"] = np.log(d["mcap"].where(d["mcap"] > 0))
    d["loss"] = (d["ep_ttm"] < 0).astype(float).where(d["ep_ttm"].notna())
    for c in SIGNALS:
        if c in d:
            d[c] = d[c].replace(inf, np.nan)
    # peer group: same month, same type; small groups fall back to the whole cross-section
    n = d.groupby(["as_of", "arch"])["ticker"].transform("count")
    d["_grp"] = np.where(n >= GROUP_MIN, d["arch"], "_all")
    d["val_resid"] = _val_resid(d)
    return d


def _val_resid(d: pd.DataFrame) -> pd.Series:
    """Residual of log(EV/sales) on growth, margin, ROIC and gross margin within (month, type). >0 = expensive vs peers."""
    out = pd.Series(np.nan, index=d.index)
    y = np.log(d["evs"].where(d["evs"] > 0))
    X = d[["g", "m_ttm", "roic_5y_xgw", "gm_5y"]]
    n = d.groupby(["as_of", "arch"])["ticker"].transform("count")
    key = np.where(n >= 30, d["arch"], "_all")
    for (_, _), ix in d.groupby([d["as_of"], key]).groups.items():
        yy = y.loc[ix]
        ok = yy.notna()
        if ok.sum() < 20:
            continue
        xx = X.loc[ix].rank(pct=True) - 0.5
        xx = xx.fillna(0.0)
        A = np.column_stack([np.ones(ok.sum()), xx[ok].values])
        b, *_ = np.linalg.lstsq(A, yy[ok].values, rcond=None)
        out.loc[yy[ok].index] = yy[ok].values - A @ b
    return out


# ---------------------------------------------------------------- ranks and families
def rank_signals(d: pd.DataFrame) -> pd.DataFrame:
    """z_<sig>: signed percentile within (month, peer group); u_<sig>: signed percentile within month (whole cross-section)."""
    d = d.copy()
    for c, sgn in SIGNALS.items():
        v = sgn * d[c]
        zt = v.groupby([d["as_of"], d["arch"]]).rank(pct=True) - 0.5
        zu = v.groupby(d["as_of"]).rank(pct=True) - 0.5
        d["u_" + c] = zu
        d["z_" + c] = np.where(d["_grp"] == "_all", zu, zt)
    for f, sigs in FAMILIES.items():
        d["fz_" + f] = d[["z_" + c for c in sigs]].mean(axis=1)
        d["fu_" + f] = d[["u_" + c for c in sigs]].mean(axis=1)
    return d


def targets(d: pd.DataFrame) -> pd.DataFrame:
    """y{h}z: rank-normalised forward return within (month, type), unit variance. Call on the sample being used."""
    d = d.copy()
    for h in ("1m", "3m", "6m", "12m"):
        g = d.groupby(["as_of", "arch"])[f"ret_{h}"]
        n = g.transform("count")
        d[f"y{h}z"] = ((g.rank(pct=True) - 0.5 - 0.5 / n) * SQ12).where(n >= 5)
        d[f"rel_{h}"] = d[f"ret_{h}"] - g.transform("median")
    return d


def prepared(samples=("old", "dev_new", "holdout"), refresh=False) -> pd.DataFrame:
    """Derived fields + ranks for the given samples (cached). Ranks use every stock in `samples` (features only, no returns)."""
    p = U.DATA / ("prepared_" + "_".join(samples) + ".pkl")
    src = [U.DATA / f"panel_m_{s}.pkl" for s in samples]
    if p.exists() and not refresh and all(p.stat().st_mtime > s.stat().st_mtime for s in src):
        return pd.read_pickle(p)
    d = rank_signals(derive(load(samples))).reset_index(drop=True)
    d.to_pickle(p)
    return d
