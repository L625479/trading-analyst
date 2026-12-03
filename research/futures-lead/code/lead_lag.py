"""Do US equity index futures lead the cash market? Lead-lag tests on free Yahoo data.

Run from the repo root:
    python research/futures-lead/code/lead_lag.py            # uses cached data if present
    python research/futures-lead/code/lead_lag.py --refresh  # re-download (Yahoo keeps only ~730 days of hourly bars)

Writes research/futures-lead/output/results.json (every number REPORT.md quotes) and figs/*.png.

Tests (see REPORT.md for the reasoning):
  T1  overnight transmission: ES move from the prior 16:00 ET close to 09:00 ET (and to the 18:37 Taipei
      report time) vs the SPY opening gap. Same for NQ->QQQ, RTY->IWM.          hourly bars, ~2024-07 onward
  T2  information beyond the gap: does the overnight futures move predict SPY from the open onward
      (open->close, open->+5d, open->+20d)? Hourly sample, plus a 1993-2026 proxy that uses the SPY gap
      itself (T1 shows gap ~= futures overnight move).
  T3  daily lead-lag 2000-2026: past futures return vs past cash return as predictors of the next
      1/5/20 days; roll days dropped.
  T4  basis: futures minus fair value (carry), and whether the residual predicts returns.
  T5  intraday (1-minute and 5-minute bars): cross-correlation ES vs SPY and ES vs ^GSPC.
  T6  VIX term structure (spot VIX indices, proxy for the VIX futures curve): forward returns and
      forward realised volatility by VIX/VIX3M bucket.
All t-stats are Newey-West (HAC). Out-of-sample: fit on the first half, test on the second (R2_oos vs
the training mean, Campbell-Thompson style).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
OUT = HERE / "output"
FIGS = HERE / "figs"
ET = "America/New_York"

DAILY = {
    "ES": "ES=F", "NQ": "NQ=F", "RTY": "RTY=F",
    "SPX": "^GSPC", "NDX": "^NDX", "RUT": "^RUT",
    "SPY": "SPY", "QQQ": "QQQ", "IWM": "IWM",
    "VIX": "^VIX", "VIX9D": "^VIX9D", "VIX3M": "^VIX3M", "VIX6M": "^VIX6M", "IRX": "^IRX",
}
ADJUSTED = {"SPY", "QQQ", "IWM"}          # ETFs: dividend-adjusted OHLC so gaps are not ex-dividend drops
HOURLY = {"ES": "ES=F", "NQ": "NQ=F", "RTY": "RTY=F"}
INTRADAY = {"ES": "ES=F", "SPY": "SPY", "SPX": "^GSPC"}
PAIRS = [("ES", "SPY", "SPX"), ("NQ", "QQQ", "NDX"), ("RTY", "IWM", "RUT")]


# ---------------------------------------------------------------- data

def _yf():
    import yfinance as yf
    return yf


def _flat(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df


def load_daily(refresh: bool) -> dict[str, pd.DataFrame]:
    out = {}
    for name, sym in DAILY.items():
        p = DATA / f"daily_{name}.csv.gz"
        if refresh or not p.exists():
            df = _flat(_yf().download(sym, start="1993-01-01", progress=False, auto_adjust=name in ADJUSTED))
            df.index = pd.to_datetime(df.index).tz_localize(None)
            DATA.mkdir(parents=True, exist_ok=True)
            df[["Open", "High", "Low", "Close"]].to_csv(p)
        out[name] = pd.read_csv(p, index_col=0, parse_dates=True)
    return out


def _merge_intraday(p: Path, new: pd.DataFrame) -> pd.DataFrame:
    if p.exists():
        old = pd.read_csv(p, index_col=0)
        old.index = pd.to_datetime(old.index, utc=True)
        new = pd.concat([old, new[~new.index.isin(old.index)]]).sort_index()
    new.to_csv(p)
    return new


def load_intraday(refresh: bool) -> tuple[dict, dict, dict]:
    """Hourly futures (730 days), 5-minute (60 days) and 1-minute (7 days) bars. Cached and appended."""
    yf = _yf()
    res = []
    for interval, period, table in (("1h", "730d", HOURLY), ("5m", "60d", INTRADAY), ("1m", "7d", INTRADAY)):
        got = {}
        for name, sym in table.items():
            p = DATA / f"{interval}_{name}.csv.gz"
            if refresh or not p.exists():
                df = _flat(yf.download(sym, period=period, interval=interval, progress=False, prepost=False))
                df.index = pd.to_datetime(df.index, utc=True)
                df = _merge_intraday(p, df[["Open", "High", "Low", "Close"]])
            else:
                df = pd.read_csv(p, index_col=0)
                df.index = pd.to_datetime(df.index, utc=True)
            got[name] = df.tz_convert(ET) if hasattr(df.index, "tz") else df
        res.append(got)
    return tuple(res)


# ---------------------------------------------------------------- stats helpers

def hac(y: pd.Series, X: pd.DataFrame, lags: int) -> dict:
    d = pd.concat([y.rename("y"), X], axis=1).dropna()
    if len(d) < 30:
        return {"n": len(d)}
    m = sm.OLS(d["y"], sm.add_constant(d[X.columns])).fit(cov_type="HAC", cov_kwds={"maxlags": max(lags, 1)})
    return {
        "n": int(len(d)),
        "coef": {k: round(float(v), 4) for k, v in m.params.items() if k != "const"},
        "t": {k: round(float(v), 2) for k, v in m.tvalues.items() if k != "const"},
        "r2": round(float(m.rsquared), 4),
    }


def oos_r2(y: pd.Series, X: pd.DataFrame, split) -> dict:
    """Fit on index < split, forecast index >= split; R2 against the training-sample mean."""
    d = pd.concat([y.rename("y"), X], axis=1).dropna()
    tr, te = d[d.index < split], d[d.index >= split]
    if len(tr) < 30 or len(te) < 30:
        return {"n_test": int(len(te))}
    m = sm.OLS(tr["y"], sm.add_constant(tr[X.columns])).fit()
    pred = m.predict(sm.add_constant(te[X.columns], has_constant="add"))
    sse = float(((te["y"] - pred) ** 2).sum())
    sse0 = float(((te["y"] - tr["y"].mean()) ** 2).sum())
    hit = float((np.sign(pred) == np.sign(te["y"])).mean())
    return {"n_train": int(len(tr)), "n_test": int(len(te)), "r2_oos": round(1 - sse / sse0, 4),
            "sign_hit": round(hit, 3), "coef_train": {k: round(float(v), 4) for k, v in m.params.items() if k != "const"}}


def fwd(close: pd.Series, h: int) -> pd.Series:
    """Log return from close t to close t+h."""
    return np.log(close.shift(-h) / close)


def third_friday(y: int, m: int) -> date:
    d = date(y, m, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def expiries(start: int = 1999, end: int = 2028) -> list[date]:
    return [third_friday(y, m) for y in range(start, end) for m in (3, 6, 9, 12)]


def front_expiry(idx: pd.DatetimeIndex) -> pd.Series:
    ex = pd.to_datetime(expiries())
    pos = np.searchsorted(ex.values, idx.values, side="left")
    return pd.Series(ex.values[pos], index=idx)


def roll_days(idx: pd.DatetimeIndex) -> pd.Index:
    """Yahoo's continuous ES=F/NQ=F/RTY=F switch to the next contract on the first trading day after the
    quarterly expiry (checked: 2024-03-18, 2024-06-24, 2025-09-22, 2026-09-21). Returns over that day mix two
    contracts, so they are dropped; the expiry day itself too (settles to the opening quotation)."""
    ex = set(expiries())
    out = []
    for i in range(1, len(idx)):
        prev, cur = idx[i - 1].date(), idx[i].date()
        if any(prev <= e < cur for e in ex) or cur in ex:
            out.append(idx[i])
    return pd.Index(out)


# ---------------------------------------------------------------- T1 + T2: overnight

def _at(bars: pd.DataFrame, ts: pd.Timestamp, field="Open"):
    """Price at a wall-clock time from hourly bars: Open of the bar starting at ts (or the latest bar
    starting before ts, using its Close)."""
    if ts in bars.index:
        return float(bars.at[ts, field])
    prev = bars.index[bars.index < ts]
    if len(prev) and ts - prev[-1] <= pd.Timedelta(hours=3):
        return float(bars.at[prev[-1], "Close"])
    return np.nan


def overnight_table(hour: pd.DataFrame, etf: pd.DataFrame) -> pd.DataFrame:
    """One row per ETF trading day t: futures at the prior 16:00 ET, at the report time (18:37 Taipei =
    10:37 UTC -> price at 10:00 UTC, no look-ahead) and at 09:00 ET; ETF open/close."""
    days = etf.index
    rows = []
    for i in range(1, len(days)):
        t, p = days[i], days[i - 1]
        close_ts = pd.Timestamp(p.strftime("%Y-%m-%d") + " 15:00", tz=ET)       # bar 15:00-16:00 -> close = 16:00
        if close_ts not in hour.index:
            continue
        f_close = float(hour.at[close_ts, "Close"])
        f_pre = _at(hour, pd.Timestamp(t.strftime("%Y-%m-%d") + " 09:00", tz=ET))
        f_rep = _at(hour, pd.Timestamp(t.strftime("%Y-%m-%d") + " 10:00", tz="UTC").tz_convert(ET))
        rows.append({"date": t, "f_close": f_close, "f_rep": f_rep, "f_pre": f_pre})
    df = pd.DataFrame(rows).set_index("date")
    df["x_rep"] = np.log(df.f_rep / df.f_close)
    df["x_pre"] = np.log(df.f_pre / df.f_close)
    df["x_late"] = np.log(df.f_pre / df.f_rep)
    o, c = etf["Open"], etf["Close"]
    df["gap"] = np.log(o / c.shift(1)).reindex(df.index)
    df["intra"] = np.log(c / o).reindex(df.index)
    for h in (5, 20):
        df[f"o_{h}d"] = np.log(c.shift(-(h - 1)) / o).reindex(df.index)
    df["next_cc"] = fwd(c, 1).reindex(df.index)
    return df.dropna(subset=["x_pre", "gap"])


def t1_t2(hourly: dict, daily: dict) -> dict:
    out = {}
    for fut, etf, _ in PAIRS:
        if fut not in hourly:
            continue
        df = overnight_table(hourly[fut], daily[etf][daily[etf].index >= hourly[fut].index.min().tz_localize(None)])
        split = df.index[len(df) // 2]
        r = {"n": int(len(df)), "from": str(df.index.min().date()), "to": str(df.index.max().date()),
             "split": str(split.date())}
        r["gap_on_x_pre"] = hac(df.gap, df[["x_pre"]], 1)
        r["gap_on_x_rep"] = hac(df.gap, df[["x_rep"]], 1)
        r["gap_sign_agree_pre"] = round(float((np.sign(df.gap) == np.sign(df.x_pre)).mean()), 3)
        big = df[df.x_rep.abs() >= 0.005]
        r["gap_sign_agree_rep_big"] = {"n": int(len(big)),
                                       "agree": round(float((np.sign(big.gap) == np.sign(big.x_rep)).mean()), 3)}
        r["share_gap_var_known_at_report"] = r["gap_on_x_rep"]["r2"]
        r["after_open"] = {}
        for y in ("intra", "o_5d", "o_20d", "next_cc"):
            lag = {"intra": 1, "next_cc": 1, "o_5d": 5, "o_20d": 20}[y]
            r["after_open"][y] = {"is": hac(df[y], df[["x_pre"]], lag), "oos": oos_r2(df[y], df[["x_pre"]], split)}
        out[fut] = r
        if fut == "ES":
            out["_es_table"] = df
    return out


def t2_long_proxy(daily: dict) -> dict:
    """1993-2026: SPY overnight gap as the proxy for the futures overnight move (T1: R2 ~ 0.9)."""
    s = daily["SPY"]
    o, c = s["Open"], s["Close"]
    df = pd.DataFrame({"gap": np.log(o / c.shift(1)), "intra": np.log(c / o)})
    for h in (5, 20):
        df[f"o_{h}d"] = np.log(c.shift(-(h - 1)) / o)
    df = df.dropna(subset=["gap"])
    split = pd.Timestamp("2010-01-01")
    res = {"from": str(df.index.min().date()), "to": str(df.index.max().date()), "split": str(split.date())}
    for y, lag in (("intra", 1), ("o_5d", 5), ("o_20d", 20)):
        res[y] = {"is": hac(df[y], df[["gap"]], lag), "oos": oos_r2(df[y], df[["gap"]], split),
                  "is_1993_2009": hac(df[y][df.index < split], df[["gap"]][df.index < split], lag),
                  "is_2010_2026": hac(df[y][df.index >= split], df[["gap"]][df.index >= split], lag)}
    # gap buckets: what happens after the open (fill vs continue)
    bins = [-1, -0.02, -0.01, -0.005, -0.002, 0.002, 0.005, 0.01, 0.02, 1]
    labels = ["<=-2%", "-2..-1%", "-1..-0.5%", "-0.5..-0.2%", "flat ±0.2%", "+0.2..0.5%", "+0.5..1%", "+1..2%", ">=+2%"]
    df["bucket"] = pd.cut(df.gap, bins=bins, labels=labels)
    rows = []
    for lab, g in df.groupby("bucket", observed=True):
        fill = (np.sign(g.intra) == -np.sign(g.gap)) & (g.gap.abs() > 0)
        full = np.where(g.gap < 0, g.intra >= -g.gap, g.intra <= -g.gap)   # close back through the prior close
        rows.append({"bucket": lab, "n": int(len(g)), "intra_mean_pct": round(100 * g.intra.mean(), 3),
                     "intra_t": round(float(g.intra.mean() / (g.intra.std() / math.sqrt(len(g)))), 2),
                     "o5d_mean_pct": round(100 * g.o_5d.mean(), 2), "o20d_mean_pct": round(100 * g.o_20d.mean(), 2),
                     "intra_against_gap_pct": round(100 * float(fill.mean()), 1),
                     "full_fill_pct": round(100 * float(np.mean(full)), 1)})
    res["buckets"] = rows
    res["base_intra_mean_pct"] = round(100 * df.intra.mean(), 3)
    res["base_o20d_mean_pct"] = round(100 * df.o_20d.mean(), 2)
    return res


# ---------------------------------------------------------------- T3: daily lead-lag

def t3_daily(daily: dict) -> dict:
    out = {}
    for fut, _, idx in PAIRS:
        f, s = daily[fut]["Close"], daily[idx]["Close"]
        d = pd.concat([f.rename("f"), s.rename("s")], axis=1, sort=True).dropna()
        d = d[d.index >= "2000-01-01"]
        rf = np.log(d.f / d.f.shift(1))
        rf[rf.index.isin(roll_days(d.index))] = np.nan
        rs = np.log(d.s / d.s.shift(1))
        start = d.index[0]
        split = pd.Timestamp("2013-01-01") if start < pd.Timestamp("2010-01-01") else d.index[len(d) // 2]
        r = {"from": str(start.date()), "to": str(d.index[-1].date()), "split": str(split.date()),
             "corr_same_day": round(float(rf.corr(rs)), 4),
             "corr_f_t_s_t+1": round(float(rf.corr(rs.shift(-1))), 4),
             "corr_s_t_s_t+1": round(float(rs.corr(rs.shift(-1))), 4),
             "corr_s_t_f_t+1": round(float(rs.corr(rf.shift(-1))), 4)}
        for h in (1, 5, 20):
            pf = rf.rolling(h, min_periods=h).sum()      # past h-day futures return (roll days excluded -> NaN)
            ps = rs.rolling(h, min_periods=h).sum()
            y = fwd(d.s, h)
            X = pd.DataFrame({"past_cash": ps, "fut_minus_cash": pf - ps})
            r[f"h{h}"] = {"cash_only": hac(y, X[["past_cash"]], h),
                          "both": hac(y, X, h),
                          "fut_only": hac(y, pf.rename("past_fut").to_frame(), h),
                          "oos_cash_only": oos_r2(y, X[["past_cash"]], split),
                          "oos_both": oos_r2(y, X, split)}
        out[fut] = r
    return out


def t3b_close_dislocation(daily: dict) -> dict:
    """The one daily effect with |t| >= 3 in T3: the one-day change in the futures-cash gap at the close
    (futures settlement return minus index return, roll days dropped). Where does the next-day effect
    show up (index vs SPY, overnight gap vs session) and how big is it?"""
    out = {}
    for fut, etf, idx in PAIRS[:2]:
        f, s, e = daily[fut]["Close"], daily[idx]["Close"], daily[etf]
        d = pd.concat([f.rename("f"), s.rename("s")], axis=1, sort=True).dropna()
        d = d[d.index >= "2000-01-01"]
        rf = np.log(d.f / d.f.shift(1))
        rf[rf.index.isin(roll_days(d.index))] = np.nan
        rs = np.log(d.s / d.s.shift(1))
        X = pd.DataFrame({"past_cash": rs, "dislocation": rf - rs})
        o, c = e["Open"].reindex(d.index), e["Close"].reindex(d.index)
        ys = {"index_next_day": fwd(d.s, 1), "etf_next_day": fwd(c, 1),
              "etf_next_gap": np.log(o.shift(-1) / c), "etf_next_session": np.log(c.shift(-1) / o.shift(-1))}
        r = {"dislocation_bp_std": round(1e4 * float(X.dislocation.std()), 1),
             "dislocation_bp_std_2013on": round(1e4 * float(X.dislocation[X.index >= "2013"].std()), 1)}
        for k, y in ys.items():
            r[k] = {"all": hac(y, X, 1), "2013on": hac(y[y.index >= "2013"], X[X.index >= "2013"], 1),
                    "oos_2013on": oos_r2(y, X, pd.Timestamp("2013-01-01"))}
        q = pd.qcut(X.dislocation, 5, labels=False)
        g = pd.DataFrame({"x": X.dislocation, "y_idx": ys["index_next_day"], "y_etf": ys["etf_next_day"], "q": q}).groupby("q")
        r["quintiles"] = [{"q": int(k) + 1, "dislocation_bp": round(1e4 * float(v.x.mean()), 1),
                           "index_next_bp": round(1e4 * float(v.y_idx.mean()), 1),
                           "etf_next_bp": round(1e4 * float(v.y_etf.mean()), 1), "n": int(len(v))} for k, v in g]
        out[fut] = r
    return out


# ---------------------------------------------------------------- T4: basis

def dividend_yield(spx: pd.Series) -> pd.Series:
    """Trailing-12-month SPY dividends / SPY price, as the S&P 500 dividend yield."""
    try:
        divs = _yf().Ticker("SPY").dividends
        divs.index = pd.to_datetime(divs.index).tz_localize(None)
        p = DATA / "spy_dividends.csv"
        divs.to_csv(p)
    except Exception:
        divs = pd.read_csv(DATA / "spy_dividends.csv", index_col=0, parse_dates=True).iloc[:, 0]
    raw = _flat(pd.read_csv(DATA / "daily_SPY_raw.csv.gz", index_col=0, parse_dates=True))["Close"] \
        if (DATA / "daily_SPY_raw.csv.gz").exists() else None
    if raw is None:
        raw = _flat(_yf().download("SPY", start="1993-01-01", progress=False, auto_adjust=False))["Close"]
        raw.index = pd.to_datetime(raw.index).tz_localize(None)
        raw.to_frame("Close").to_csv(DATA / "daily_SPY_raw.csv.gz")
    ttm = divs.rolling("365D").sum().reindex(raw.index, method="ffill")
    return (ttm / raw).reindex(spx.index, method="ffill")


def t4_basis(daily: dict) -> tuple[dict, pd.DataFrame]:
    f, s = daily["ES"]["Close"], daily["SPX"]["Close"]
    d = pd.concat([f.rename("f"), s.rename("s"), (daily["IRX"]["Close"] / 100).rename("r")], axis=1).dropna()
    d = d[d.index >= "2000-01-01"]
    d["q"] = dividend_yield(d.s)
    d["T"] = (front_expiry(d.index) - d.index).dt.days / 365.0
    d = d.dropna()
    d["basis"] = np.log(d.f / d.s)
    # T-bill discount yield -> continuously compounded approx; good enough at bp precision for this purpose
    d["fair"] = (d.r - d.q) * d["T"]
    d["resid"] = d.basis - d.fair
    bad = roll_days(d.index).union(pd.Index([i for i in d.index if i.date() in set(expiries())]))
    d = d[~d.index.isin(bad) & (d["T"] > 2 / 365)]
    # the fair model misses financing spreads / dividend timing: compare with the per-quarter level
    d["contract"] = front_expiry(d.index)
    d["resid_dm"] = d.resid - d.groupby("contract").resid.transform(lambda x: x.rolling(20, min_periods=5).mean())
    out = {"from": str(d.index.min().date()), "to": str(d.index.max().date()), "n": int(len(d)),
           "basis_bp_median": round(1e4 * float(d.basis.median()), 1),
           "fair_vs_basis_corr": round(float(d.basis.corr(d.fair)), 3),
           "resid_bp_mean": round(1e4 * float(d.resid.mean()), 1),
           "resid_bp_std": round(1e4 * float(d.resid.std()), 1),
           "resid_bp_abs_p90": round(1e4 * float(d.resid.abs().quantile(0.9)), 1),
           "resid_dm_bp_std": round(1e4 * float(d.resid_dm.std()), 1),
           "resid_ar1": round(float(d.resid.autocorr(1)), 3),
           "resid_dm_ar1": round(float(d.resid_dm.autocorr(1)), 3)}
    split = pd.Timestamp("2013-01-01")
    for h in (1, 5, 20):
        y = fwd(daily["SPX"]["Close"], h).reindex(d.index)
        out[f"h{h}"] = {"resid": hac(y, d[["resid"]], h), "resid_dm": hac(y, d[["resid_dm"]], h),
                        "oos_resid_dm": oos_r2(y, d[["resid_dm"]], split)}
    # recent snapshot of basis for interpretation
    last = d.iloc[-1]
    out["latest"] = {"date": str(d.index[-1].date()), "basis_pts": round(float(last.f - last.s), 2),
                     "fair_pts": round(float(last.s * (math.exp(last.fair) - 1)), 2),
                     "resid_bp": round(1e4 * float(last.resid), 1), "days_to_expiry": int(round(last["T"] * 365))}
    return out, d


# ---------------------------------------------------------------- T5: intraday

def t5_intraday(bars: dict, label: str) -> dict:
    def rth(df):
        x = df[(df.index.time >= pd.Timestamp("09:30").time()) & (df.index.time < pd.Timestamp("16:00").time())]
        r = np.log(x.Close / x.Close.shift(1))
        first = x.index.normalize() != pd.Series(x.index.normalize(), index=x.index).shift(1)
        r[first.values] = np.nan          # no overnight returns
        return r
    es, spy, spx = rth(bars["ES"]), rth(bars["SPY"]), rth(bars["SPX"])
    out = {"bars": label, "n": int(pd.concat([es, spy], axis=1).dropna().shape[0]),
           "from": str(es.index.min()), "to": str(es.index.max())}
    for name, cash in (("SPY", spy), ("SPX", spx)):
        d = pd.concat([es.rename("f"), cash.rename("c")], axis=1).dropna()
        out[name] = {"xcorr": {str(k): round(float(d.f.shift(k).corr(d.c)), 3) for k in range(-3, 4)},
                     "reg_c_on_f_lag1": hac(d.c, pd.DataFrame({"c_lag1": d.c.shift(1), "f_lag1": d.f.shift(1)}), 5)}
    out["note"] = "xcorr[k] = corr(ES return at t-k, cash return at t); k>0 means futures lead."
    return out


# ---------------------------------------------------------------- T6: VIX term structure

def t6_vix(daily: dict) -> tuple[dict, pd.DataFrame]:
    spx = daily["SPX"]["Close"]
    d = pd.concat([daily["VIX"]["Close"].rename("vix"), daily["VIX3M"]["Close"].rename("vix3m"),
                   daily["VIX9D"]["Close"].rename("vix9d"), spx.rename("spx")], axis=1)
    d = d[d.index >= "2007-01-01"].dropna(subset=["vix", "vix3m", "spx"])
    d["ratio"] = d.vix / d.vix3m
    d["ratio9"] = d.vix9d / d.vix
    lr = np.log(spx / spx.shift(1))
    rv20 = lr[::-1].rolling(20).std()[::-1].shift(-1) * math.sqrt(252) * 100    # realised vol over t+1..t+20
    d["rv_fwd20"] = rv20.reindex(d.index)
    d["rv_past20"] = (lr.rolling(20).std() * math.sqrt(252) * 100).reindex(d.index)
    for h in (1, 5, 20, 60):
        d[f"fwd{h}"] = fwd(spx, h).reindex(d.index)
    split = pd.Timestamp("2017-01-01")
    out = {"from": str(d.index.min().date()), "to": str(d.index.max().date()), "split": str(split.date()),
           "pct_days_backwardation": round(100 * float((d.ratio >= 1).mean()), 1),
           "ratio_median": round(float(d.ratio.median()), 3)}
    for h in (1, 5, 20, 60):
        out[f"ret_h{h}"] = {"ratio": hac(d[f"fwd{h}"], d[["ratio"]], h),
                            "ratio_ctrl_vix": hac(d[f"fwd{h}"], d[["ratio", "vix"]], h),
                            "oos_ratio": oos_r2(d[f"fwd{h}"], d[["ratio"]], split)}
    out["rv20"] = {"ratio": hac(d.rv_fwd20, d[["ratio"]], 20),
                   "vix_only": hac(d.rv_fwd20, d[["vix"]], 20),
                   "vix_plus_ratio": hac(d.rv_fwd20, d[["vix", "ratio"]], 20),
                   "vix_plus_ratio_plus_past_rv": hac(d.rv_fwd20, d[["vix", "ratio", "rv_past20"]], 20),
                   "oos_vix_only": oos_r2(d.rv_fwd20, d[["vix"]], split),
                   "oos_vix_plus_ratio": oos_r2(d.rv_fwd20, d[["vix", "ratio"]], split)}
    bins = [0, 0.85, 0.90, 0.95, 1.0, 1.10, 9]
    labels = ["<0.85", "0.85-0.90", "0.90-0.95", "0.95-1.00", "1.00-1.10", ">=1.10"]
    d["bucket"] = pd.cut(d.ratio, bins=bins, labels=labels, right=False)
    rows = []
    for lab, g in d.groupby("bucket", observed=True):
        # episodes: count separate spells (gap > 20 trading days) for honest sample size
        pos = np.flatnonzero(d.index.isin(g.index))
        spells = int(1 + (np.diff(pos) > 20).sum()) if len(pos) else 0
        rows.append({"bucket": lab, "days": int(len(g)), "spells": spells, "pct_days": round(100 * len(g) / len(d), 1),
                     "vix_median": round(float(g.vix.median()), 1),
                     "fwd5_mean_pct": round(100 * float(g.fwd5.mean()), 2),
                     "fwd20_mean_pct": round(100 * float(g.fwd20.mean()), 2),
                     "fwd20_pos_pct": round(100 * float((g.fwd20 > 0).mean()), 1),
                     "fwd20_p10_pct": round(100 * float(g.fwd20.quantile(0.1)), 2),
                     "fwd60_mean_pct": round(100 * float(g.fwd60.mean()), 2),
                     "rv_fwd20_median": round(float(g.rv_fwd20.median()), 1)})
    out["buckets"] = rows
    out["base"] = {"fwd20_mean_pct": round(100 * float(d.fwd20.mean()), 2),
                   "fwd20_pos_pct": round(100 * float((d.fwd20 > 0).mean()), 1),
                   "rv_fwd20_median": round(float(d.rv_fwd20.median()), 1)}
    # flips into backwardation (first day ratio >= 1 after 20 days below)
    below = (d.ratio < 1).rolling(20).sum().shift(1) == 20
    flips = d[(d.ratio >= 1) & below]
    out["flips_into_backwardation"] = {"n": int(len(flips)),
                                       "fwd20_mean_pct": round(100 * float(flips.fwd20.mean()), 2),
                                       "fwd20_pos_pct": round(100 * float((flips.fwd20 > 0).mean()), 1),
                                       "fwd60_mean_pct": round(100 * float(flips.fwd60.mean()), 2),
                                       "rv_fwd20_median": round(float(flips.rv_fwd20.median()), 1)}
    return out, d


# ---------------------------------------------------------------- figures

def figures(es_on: pd.DataFrame, res: dict, vix: pd.DataFrame) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIGS.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
    ax[0].scatter(100 * es_on.x_pre, 100 * es_on.gap, s=7, alpha=.5, color="#2563eb")
    lim = np.nanmax(np.abs(100 * es_on[["x_pre", "gap"]].values)) * 1.05
    ax[0].plot([-lim, lim], [-lim, lim], color="#999", lw=.8, ls="--")
    r = res["T1_T2_hourly"]["ES"]
    ax[0].set(title=f"ES 16:00→09:00 ET vs SPY opening gap\nR² {r['gap_on_x_pre']['r2']:.2f}, n={r['n']}",
              xlabel="ES overnight move (%)", ylabel="SPY open vs prior close (%)")
    ax[1].scatter(100 * es_on.x_pre, 100 * es_on.intra, s=7, alpha=.5, color="#dc2626")
    a = r["after_open"]["intra"]["is"]
    ax[1].axhline(0, color="#999", lw=.8)
    ax[1].set(title=f"ES overnight move vs SPY open→close (same day)\nR² {a['r2']:.3f}, t {a['t']['x_pre']:+.2f}",
              xlabel="ES overnight move (%)", ylabel="SPY open→close (%)")
    fig.tight_layout()
    fig.savefig(FIGS / "fig1_overnight.png", dpi=130)
    plt.close(fig)

    # horizon summary: in-sample R2 of the best futures-based predictor at each horizon
    labs, vals = [], []
    t1 = res["T1_T2_hourly"]["ES"]
    labs += ["gap (open)\nvs ES overnight"]; vals += [t1["gap_on_x_pre"]["r2"]]
    labs += ["open→close\nvs ES overnight"]; vals += [t1["after_open"]["intra"]["is"]["r2"]]
    t3 = res["T3_daily"]["ES"]
    for h in (1, 5, 20):
        labs.append(f"next {h}d\nvs past ES−cash"); vals.append(t3[f"h{h}"]["both"]["r2"] - t3[f"h{h}"]["cash_only"]["r2"])
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    ax.bar(range(len(vals)), vals, color=["#2563eb"] + ["#9ca3af"] * (len(vals) - 1))
    for i, v in enumerate(vals):
        ax.text(i, v + 0.01, f"{v:.3f}", ha="center", fontsize=9)
    ax.set_xticks(range(len(vals)), labs, fontsize=8)
    ax.set(ylabel="R² (variance explained)", title="Futures information: explains the open, not what comes after",
           ylim=(0, 1.05))
    fig.tight_layout()
    fig.savefig(FIGS / "fig2_horizons.png", dpi=130)
    plt.close(fig)

    b = pd.DataFrame(res["T6_vix_term"]["buckets"])
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    ax[0].bar(b.bucket, b.rv_fwd20_median, color="#7c3aed")
    ax[0].set(title="Next-20-day realised vol by VIX/VIX3M", ylabel="annualised %", xlabel="VIX / VIX3M")
    ax[1].bar(b.bucket, b.fwd20_mean_pct, color=["#16a34a" if v > 0 else "#dc2626" for v in b.fwd20_mean_pct])
    ax[1].axhline(res["T6_vix_term"]["base"]["fwd20_mean_pct"], color="#999", ls="--", lw=.8)
    ax[1].set(title="Next-20-day S&P 500 return by VIX/VIX3M (overlapping)", ylabel="mean %", xlabel="VIX / VIX3M")
    for a_ in ax:
        a_.tick_params(axis="x", labelsize=8)
    fig.tight_layout()
    fig.savefig(FIGS / "fig3_vix_term.png", dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    daily = load_daily(a.refresh)
    hourly, m5, m1 = load_intraday(a.refresh)
    res = {"generated": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC")}
    t12 = t1_t2(hourly, daily)
    es_on = t12.pop("_es_table")
    res["T1_T2_hourly"] = t12
    res["T2_long_proxy"] = t2_long_proxy(daily)
    res["T3_daily"] = t3_daily(daily)
    res["T3b_close_dislocation"] = t3b_close_dislocation(daily)
    res["T4_basis"], _ = t4_basis(daily)
    res["T5_intraday"] = {"1m": t5_intraday(m1, "1m"), "5m": t5_intraday(m5, "5m")}
    res["T6_vix_term"], vix = t6_vix(daily)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str))
    es_on.to_csv(OUT / "es_overnight_daily.csv", float_format="%.6f")
    figures(es_on, res, vix)
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
