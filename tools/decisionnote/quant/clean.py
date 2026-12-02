"""Data repairs applied to the monthly panel before any modelling (DEVIATIONS.md #4, #5). Uses features only — never returns.

1. Market-cap unit errors. Some XBRL share counts are filed in thousands or millions, so price x shares is 1e3 or 1e6 too
   small (e.g. MCD at USD 0.2m). Detected with daily turnover = 63-day average dollar volume / market cap, which does not depend
   on the share count: normal log10 turnover is about -2.2 (0.6% a day); a unit error moves it by +3 or +6.
     lt >= 2.6            -> multiply market cap by 1e6
     0.4 <= lt < 2.6      -> multiply by 1e3
     -0.3 <= lt < 0.4     -> ambiguous (unit error on a quiet stock, or stale share count on a fast diluter) -> market cap missing
     lt < -4              -> market cap too large to be true -> missing
     market cap < USD 1m and no repair possible (e.g. no volume history) -> missing
   A repaired value is kept only if the repaired turnover is within 0.8 (log10) of the stock's own median turnover in unflagged
   months (within 1.0 of the universe median when the stock has fewer than 12 such months); otherwise market cap is set missing.
   Every ratio that has market cap or EV in it is rescaled or set missing accordingly.
2. CHRD before 2020-12-31: the price history splices the pre-bankruptcy Oasis Petroleum equity (cancelled) onto the new shares
   (+30,990% in one month). Those rows are dropped.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PER_MCAP = ["ep", "ep_ttm", "de_p", "fcf_yield", "fcfy_ttm", "div_yield", "bb_yield", "sh_yield", "cash_mcap"]   # x / mcap
MCAP_PER = ["pb", "ps"]                                                                                          # mcap / x
EV_PER = ["evs", "ev_norm_ebit", "ev_ebit"]                                                                      # ev / x
PER_EV = ["ebitda_ev"]                                                                                           # x / ev
UNFIXABLE = ["altman"]
ALL_DEP = ["mcap", "ev"] + PER_MCAP + MCAP_PER + EV_PER + PER_EV + UNFIXABLE
DROP = {"CHRD": "2020-12-31"}       # ticker -> first month kept


def repair_factor(d: pd.DataFrame) -> pd.Series:
    """1, 1e3, 1e6 or NaN (= market cap unusable) per row."""
    lt = np.log10((d["dvol"] / d["mcap"]).where((d["dvol"] > 0) & (d["mcap"] > 0)))
    k = pd.Series(1.0, index=d.index)
    k[lt >= 2.6] = 1e6
    k[(lt >= 0.4) & (lt < 2.6)] = 1e3
    k[(lt >= -0.3) & (lt < 0.4)] = np.nan
    k[lt < -4] = np.nan
    k[d["mcap"] < 1e6] = np.where(k[d["mcap"] < 1e6].isin([1e3, 1e6]), k[d["mcap"] < 1e6], np.nan)   # below USD 1m and not repairable
    clean = (k == 1.0) & lt.notna()
    med = lt.where(clean).groupby(d["ticker"]).transform("median")
    cnt = clean.groupby(d["ticker"]).transform("sum")
    gmed = lt[clean].median()
    ref = med.where(cnt >= 12, gmed)
    tol = pd.Series(np.where(cnt >= 12, 0.8, 1.0), index=d.index)
    fixed = k.isin([1e3, 1e6])
    bad = fixed & ((lt - np.log10(k.where(fixed, 1.0)) - ref).abs() > tol)
    k[bad] = np.nan
    return k


def clean(d: pd.DataFrame, report: bool = False):
    d = d.copy()
    for t, first in DROP.items():
        d = d[~((d["ticker"] == t) & (d["as_of"] < first))]
    k = repair_factor(d)
    fix, kill = k.isin([1e3, 1e6]), k.isna()
    kk = k.where(fix, 1.0)
    mcap_old, ev_old = d["mcap"].copy(), d["ev"].copy()
    d.loc[fix, "mcap"] = mcap_old[fix] * kk[fix]
    ev_new = ev_old + (d["mcap"] - mcap_old)
    d.loc[fix, "ev"] = ev_new[fix]
    for c in PER_MCAP:
        if c in d:
            d.loc[fix, c] = d.loc[fix, c] / kk[fix]
    for c in MCAP_PER:
        if c in d:
            d.loc[fix, c] = d.loc[fix, c] * kk[fix]
    ratio = (ev_new / ev_old).where((ev_old > 0) & (ev_new > 0))
    for c in EV_PER:
        if c in d:
            d.loc[fix, c] = d.loc[fix, c] * ratio[fix]
    for c in PER_EV:
        if c in d:
            d.loc[fix, c] = d.loc[fix, c] / ratio[fix]
    # where the old EV was not positive the ratios cannot be rescaled: rebuild what we can from levels
    nr = fix & ratio.isna() & (ev_new > 0)
    if nr.any():
        d.loc[nr, "evs"] = (ev_new / d["rev_ttm"].where(d["rev_ttm"] > 0))[nr]
        d.loc[nr, "ebitda_ev"] = (d["ebitda"] / ev_new)[nr]
    for c in UNFIXABLE:
        if c in d:
            d.loc[fix, c] = np.nan
    for c in ALL_DEP:
        if c in d:
            d.loc[kill, c] = np.nan
    if report:
        r = pd.DataFrame({"sample": d["sample"], "ticker": d["ticker"], "x1e3": k == 1e3, "x1e6": k == 1e6,
                          "set_missing": kill & mcap_old.notna()})
        rep = r.groupby("sample")[["x1e3", "x1e6", "set_missing"]].sum()
        rep["rows"] = r.groupby("sample").size()
        rep["tickers_touched"] = r[r[["x1e3", "x1e6", "set_missing"]].any(axis=1)].groupby("sample")["ticker"].nunique()
        return d, rep
    return d


if __name__ == "__main__":
    from . import features as FT
    from . import universe as U
    raw = FT.load_panel(("old", "dev_new", "holdout"))
    out, rep = clean(raw, report=True)
    print(rep.to_string())
    res = U.HERE / "results"
    res.mkdir(exist_ok=True)
    rep.to_csv(res / "clean_report.csv")
    k = repair_factor(raw[~((raw["ticker"] == "CHRD") & (raw["as_of"] < "2020-12-31"))])
    apr = raw.loc[k.index][(k != 1.0) & raw.loc[k.index, "as_of"].str[5:7].eq("04")]
    print("rows touched at April month-ends (classification dates):", len(apr), "of", int(raw["as_of"].str[5:7].eq("04").sum()))
    lt = np.log10(out["dvol"] / out["mcap"])
    print("after repair, log10 turnover quantiles:", lt.quantile([0.001, 0.01, 0.5, 0.99, 0.999]).round(2).to_dict())
    print("mcap < 20m rows:", int((out["mcap"] < 20e6).sum()), " min mcap:", out["mcap"].min())
