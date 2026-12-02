"""Valuation model for the S&P 500, computed in real time (no look-ahead).

Name: AFV — "Adaptive Fundamental Value" gauge.

Idea (built from standard pieces, combined in our own way):
  1. Normalised earnings: instead of the 10-year average used by CAPE
     (which lags whenever earnings grow fast), fit a log-linear trend to the
     last N years of real EPS and read the trend value *now*.  Recession dips
     and one-off write-downs do not swing it, but structural growth is kept.
  2. Earnings yield vs. real bond yield: excess yield X = E_norm / P - beta * r_real,
     r_real = 10y Treasury - trailing 10y CPI inflation.  beta lets the data
     decide how much rates matter (0 = ignore rates, 1 = full "excess yield").
  3. Adaptive anchor: X is judged against its own rolling median over the last
     L years (not the full 150-year history).  This is what stops the model
     from calling the 1990s–2020s market "expensive" every single month, while
     still flagging moves far above the regime's own norm.
  4. Second lens, independent of earnings: Buffett indicator (nonfinancial
     corporate equity market value / GDP, Fed Z.1), updated monthly with the
     index move since the last quarter, judged against its own rolling median.
  5. Score Z = average of the standardised gaps (positive = cheap,
     negative = expensive).  Fair value = the index level at which the
     earnings gap would be zero.

Publication lags used: EPS 3 months, dividends 2, CPI 1, Z.1 3 months after
quarter end.  Rates and prices are known at month end.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"

EPS_LAG, DIV_LAG, CPI_LAG, Z1_LAG = 3, 2, 1, 3


@dataclass(frozen=True)
class Params:
    earn: str = "trend20"      # cape10 | trend20 | trend30 | blend (geo-mean cape10 & trend20)
    beta: float = 0.5          # weight on real bond yield
    anchor_years: int = 30     # rolling window for the anchor (0 = expanding since 1881)
    use_buffett: bool = True   # add the Z.1 lens when available (1952+)
    # How "normal" is defined (the centre of the z-score):
    #   rolling : fixed trailing window of anchor_years
    #   mcycle  : market cycle - since the cycles_back-th most recent confirmed bear-market
    #             trough (>= 20% fall, confirmed by a 20% rebound), clipped to [cyc_min, cyc_max] years
    #   ecycle  : earnings cycle - same, with troughs of real EPS (>= 10% fall, confirmed by +10%)
    anchor: str = "rolling"
    cycles_back: int = 1
    cyc_min: int = 5
    cyc_max: int = 10
    scale_years: int = 0       # window for the dispersion (0 = same window as the centre)

    def label(self) -> str:
        a = "exp" if self.anchor_years == 0 else f"{self.anchor_years}y"
        if self.anchor != "rolling":
            a = f"{self.anchor}{self.cycles_back}[{self.cyc_min}-{self.cyc_max}y]"
        sc = f"|sd{self.scale_years}y" if self.scale_years else ""
        return f"{self.earn}|b{self.beta}|L{a}{sc}|{'BI' if self.use_buffett else 'noBI'}"


def load_panel() -> pd.DataFrame:
    p = pd.read_csv(DATA / "panel_monthly.csv", index_col=0)
    p.index = pd.PeriodIndex(p.index, freq="M")
    return p


def base_features(p: pd.DataFrame) -> pd.DataFrame:
    """Real-time inputs (everything here is known at the end of month t)."""
    f = pd.DataFrame(index=p.index)
    f["price"] = p["p_close"].fillna(p["p_avg"])          # month-end close from 1927-12
    f["cpi"] = p["cpi"].ffill().shift(CPI_LAG)
    f["eps"] = p["eps"].shift(EPS_LAG)
    f["div"] = p["div"].shift(DIV_LAG)
    f["gs10"] = p["gs10_h15"].fillna(p["gs10_shiller"])
    f["tbill"] = p["tbill3m"]
    infl = np.log(f["cpi"]).diff(120) / 10.0               # trailing 10y avg inflation
    f["infl10"] = np.expm1(infl)
    f["r_real"] = f["gs10"] / 100.0 - f["infl10"]
    f["real_price"] = f["price"] / f["cpi"]
    f["real_eps"] = f["eps"] / f["cpi"]

    # Buffett indicator, live: last released quarter scaled by index move since then.
    q = p[["nfc_equity_mv", "gdp_ttm"]].copy()
    q["p_q"] = f["price"].where(q["nfc_equity_mv"].notna())
    rel = q.shift(Z1_LAG).ffill()
    f["buffett_live"] = (rel["nfc_equity_mv"] * f["price"] / rel["p_q"]) / rel["gdp_ttm"]
    # but never project from a quarter older than ~6 months (gap at the start)
    return f


def _rolling_trend_now(log_e: pd.Series, years: int) -> pd.Series:
    """Value at t of an OLS line fitted to log_e over the trailing window."""
    n = years * 12
    y = log_e.to_numpy()
    out = np.full(len(y), np.nan)
    x = np.arange(n, dtype=float)
    xm = x.mean()
    sxx = ((x - xm) ** 2).sum()
    for i in range(n - 1, len(y)):
        w = y[i - n + 1 : i + 1]
        if np.isnan(w).any():
            continue
        b = ((x - xm) * (w - w.mean())).sum() / sxx
        out[i] = w.mean() + b * (x[-1] - xm)
    return pd.Series(out, index=log_e.index)


_TREND_CACHE: dict[tuple, pd.Series] = {}


def normalised_real_eps(f: pd.DataFrame, how: str) -> pd.Series:
    re = f["real_eps"].clip(lower=1e-6)
    if how == "cape10":
        return re.rolling(120).mean()
    if how.startswith("trend"):
        yrs = int(how[5:])
        key = (yrs, len(re), str(re.index[0]), str(re.index[-1]), float(np.nansum(re.to_numpy())))
        if key not in _TREND_CACHE:
            _TREND_CACHE[key] = np.exp(_rolling_trend_now(np.log(re), yrs))
        return _TREND_CACHE[key]
    if how == "blend":
        return np.sqrt(normalised_real_eps(f, "cape10") * normalised_real_eps(f, "trend20"))
    raise ValueError(how)


def _rolling_stats(s: pd.Series, years: int, min_years: int = 15):
    if years == 0:
        med = s.expanding(min_periods=min_years * 12).median()
        sd = s.expanding(min_periods=min_years * 12).std()
    else:
        med = s.rolling(years * 12, min_periods=min_years * 12).median()
        sd = s.rolling(years * 12, min_periods=min_years * 12).std()
    return med, sd


def cycle_troughs(s: pd.Series, fall: float, rebound: float) -> list[tuple]:
    """Real-time cycle troughs: (trough_month, confirmed_month).

    A cycle trough needs a fall of `fall` from the running high, and is only
    known once the series has rebounded `rebound` above the low.
    """
    out = []
    peak = low = None
    low_t = None
    in_down = False
    for t, v in s.dropna().items():
        if not in_down:
            if peak is None or v > peak:
                peak = v
            elif v <= peak * (1 - fall):
                in_down, low, low_t = True, v, t
        else:
            if v < low:
                low, low_t = v, t
            elif v >= low * (1 + rebound):
                out.append((low_t, t))
                in_down, peak = False, v
    return out


def anchor_windows(f: pd.DataFrame, prm: Params) -> pd.Series:
    """Length (months) of the 'normal' window at each month."""
    if prm.anchor == "rolling":
        return pd.Series(prm.anchor_years * 12, index=f.index)
    if prm.anchor == "mcycle":
        tr = cycle_troughs(f["price"], 0.20, 0.20)
    elif prm.anchor == "ecycle":
        tr = cycle_troughs(f["real_eps"], 0.10, 0.10)
    else:
        raise ValueError(prm.anchor)
    lo, hi = prm.cyc_min * 12, prm.cyc_max * 12
    w = []
    for i, t in enumerate(f.index):
        known = [a for a, c in tr if c <= t]
        if len(known) >= prm.cycles_back:
            start = known[-prm.cycles_back]
            n = (t - start).n + 1
        else:
            n = hi
        w.append(int(min(max(n, lo), hi)))
    return pd.Series(w, index=f.index)


def _window_stats(s: pd.Series, win: pd.Series, prm: Params, min_years: int = 15):
    """Centre (median over the variable window) and scale (std over scale_years or the window)."""
    if prm.anchor == "rolling":
        yrs = prm.anchor_years
        mn = min(min_years, yrs) if yrs else min_years
        med, sd = _rolling_stats(s, yrs, mn)
    else:
        v = s.to_numpy()
        med = np.full(len(v), np.nan)
        for i in range(len(v)):
            n = int(win.iloc[i])
            if i + 1 < n:
                continue
            w = v[i - n + 1 : i + 1]
            w = w[~np.isnan(w)]
            if len(w) >= 0.8 * n:
                med[i] = np.median(w)
        med = pd.Series(med, index=s.index)
        sd = None
    if prm.scale_years:
        sd = s.rolling(prm.scale_years * 12, min_periods=min(min_years, prm.scale_years) * 12).std()
    elif sd is None:
        sd = s.rolling(30 * 12, min_periods=min_years * 12).std()
    return med, sd


def compute(f: pd.DataFrame, prm: Params) -> pd.DataFrame:
    out = pd.DataFrame(index=f.index)
    en = normalised_real_eps(f, prm.earn)
    ey = en / f["real_price"]                       # real normalised earnings yield
    x = ey - prm.beta * f["r_real"]
    win = anchor_windows(f, prm)
    out["anchor_months"] = win
    med, sd = _window_stats(x, win, prm)
    z_e = (x - med) / sd
    out["ey_norm"] = ey
    out["x"] = x
    out["z_earn"] = z_e
    # Fair value: price at which x == rolling median
    req_ey = med + prm.beta * f["r_real"]
    out["fair_value"] = (en * f["cpi"]) / req_ey.where(req_ey > 0.005)
    out["premium"] = f["price"] / out["fair_value"] - 1

    if prm.use_buffett:
        lb = np.log(f["buffett_live"])
        bmed, bsd = _window_stats(lb, win, prm, min_years=10)
        out["z_buffett"] = -(lb - bmed) / bsd
        out["z"] = out[["z_earn", "z_buffett"]].mean(axis=1, skipna=True)
        # index level at which the Buffett ratio would sit at its rolling median
        out["fair_value_buffett"] = f["price"] * np.exp(bmed - lb)
    else:
        out["z_buffett"] = np.nan
        out["fair_value_buffett"] = np.nan
        out["z"] = z_e
    out.loc[z_e.isna(), "z"] = np.nan
    fv = np.exp(np.log(out[["fair_value", "fair_value_buffett"]]).mean(axis=1, skipna=True))
    out["fair_value_combined"] = fv
    out["premium_combined"] = f["price"] / fv - 1
    return out


def verdict(z: float) -> str:
    if np.isnan(z):
        return "n/a"
    if z <= -1.5:
        return "極貴"
    if z <= -0.75:
        return "偏貴"
    if z < 0.75:
        return "合理"
    if z < 1.5:
        return "偏便宜"
    return "便宜"


# Final choice (see REPORT.md §4 for why): earnings lens = 20-year trend EPS,
# half weight on real rates, 30-year rolling anchor, plus the Buffett lens.
FINAL = Params(earn="trend20", beta=0.5, anchor_years=30, use_buffett=True)

# How the backtest turns the score into exposure ("valuation x trend"):
# trend up -> stay invested whatever the valuation (lam = 0);
# trend down -> w = clip(1 + K * z, WMIN, 1): fair/cheap keeps 100 %,
# every 0.1 of expensiveness cuts 10 points of equity.
FINAL_MAPPING = {"k": 1.0, "wmin": 0.0, "lam": 0.0, "trend_months": 10}


def params_dict(p: Params) -> dict:
    return asdict(p)
