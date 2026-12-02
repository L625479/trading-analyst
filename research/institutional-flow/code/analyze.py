"""Backtest: do institutional positioning / flow signals lead the stock market?

For every signal we ask two questions, using only data available at the time:
  (a) Does it predict FUTURE index returns?           (leading indicator)
  (b) Is it explained by PAST index returns?          (lagging / trend-following)

Timing rules (to avoid look-ahead):
  * CFTC positions are as of Tuesday but published Friday 3:30pm ET -> entry at the
    close of the first trading day AFTER that Friday.
  * FINRA daily short volume is published the evening of the trade date -> entry next close.
  * FINRA ATS weekly data is published 2-4 weeks late -> entry 4 weeks after week start + 5 days.

Regressions use Newey-West (HAC) standard errors because forward returns overlap.
Usage:  python analyze.py      (writes output/backtest.json and output/backtest.md)
"""
import json

import numpy as np
import pandas as pd
import statsmodels.api as sm

from config import CFTC_CONTRACTS, DATA, DIX_UNIVERSE, OUT

INDEX_FOR = {"ES": "^GSPC", "NQ": "^NDX"}
HORIZONS_W = [1, 4, 13]          # weeks, for CFTC / ATS signals
HORIZONS_D = [5, 20, 60]         # trading days, for daily signals


def load_price(sym):
    df = pd.read_csv(DATA / "prices" / f"{sym.replace('^', '_')}.csv", parse_dates=["date"])
    return df.set_index("date")


def zscore(s, win):
    return (s - s.rolling(win, min_periods=win // 2).mean()) / s.rolling(win, min_periods=win // 2).std()


def hac_reg(y, X, lags):
    """OLS with HAC errors; X is a DataFrame of regressors (constant added)."""
    d = pd.concat([y, X], axis=1).dropna()
    if len(d) < 30:
        return None
    m = sm.OLS(d.iloc[:, 0], sm.add_constant(d.iloc[:, 1:])).fit(cov_type="HAC", cov_kwds={"maxlags": max(lags, 1)})
    return {
        "n": int(m.nobs), "r2": round(m.rsquared, 4),
        "coef": {k: round(v, 5) for k, v in m.params.items() if k != "const"},
        "t": {k: round(v, 2) for k, v in m.tvalues.items() if k != "const"},
    }


def quintiles(signal, fwd):
    d = pd.concat([signal.rename("s"), fwd.rename("r")], axis=1).dropna()
    d["q"] = pd.qcut(d["s"], 5, labels=[1, 2, 3, 4, 5])
    g = d.groupby("q", observed=True)["r"]
    return {int(k): {"mean": round(v.mean() * 100, 2), "hit": round((v > 0).mean() * 100, 1), "n": int(len(v))}
            for k, v in g}


# ---------------------------------------------------------------- CFTC
def cftc_frame(name):
    c = pd.read_csv(DATA / f"cftc_{name}.csv", parse_dates=["date"]).set_index("date")
    oi = c["open_interest_all"]
    f = pd.DataFrame(index=c.index)
    f["am_net"] = (c["asset_mgr_positions_long"] - c["asset_mgr_positions_short"]) / oi * 100
    f["lev_net"] = (c["lev_money_positions_long"] - c["lev_money_positions_short"]) / oi * 100
    f["dealer_net"] = (c["dealer_positions_long_all"] - c["dealer_positions_short_all"]) / oi * 100
    for col in ["am_net", "lev_net", "dealer_net"]:
        f[f"{col}_z"] = zscore(f[col], 52)
        f[f"{col}_d4"] = f[col].diff(4)

    px = load_price(INDEX_FOR[name])["close"]
    days = px.index
    # entry = first trading day strictly after the Friday release (Tue + 3 days)
    release = f.index + pd.Timedelta(days=3)
    entry_idx = days.searchsorted(release, side="right")
    tradable = entry_idx < len(days)       # the newest report may not be tradable yet
    e = np.minimum(entry_idx, len(days) - 1)
    for h in HORIZONS_W:
        j = np.minimum(e + 5 * h, len(days) - 1)
        fwd = px.values[j] / px.values[e] - 1
        fwd[(entry_idx + 5 * h >= len(days)) | ~tradable] = np.nan
        f[f"fwd_{h}w"] = fwd
    # past returns known at the report date (Tuesday close)
    rep_idx = days.searchsorted(f.index, side="right") - 1
    for h in [1, 4, 13]:
        k = np.maximum(rep_idx - 5 * h, 0)
        f[f"past_{h}w"] = px.values[rep_idx] / px.values[k] - 1
    return f


def test_cftc(name):
    f = cftc_frame(name)
    res = {"weeks": int(len(f)), "start": str(f.index.min().date()), "end": str(f.index.max().date()),
           "predict": {}, "explained_by_past": {}, "quintiles_13w": {}, "extremes": {}, "subsample": {}}
    signals = ["am_net_z", "lev_net_z", "dealer_net_z", "am_net_d4", "lev_net_d4"]
    for s in signals:
        x = f[[s]] / f[s].std()   # coefficient = return per 1 s.d. of signal
        for h in HORIZONS_W:
            r = hac_reg(f[f"fwd_{h}w"], x, lags=h)
            # does it add anything once past 13w momentum is controlled for?
            r2 = hac_reg(f[f"fwd_{h}w"], pd.concat([x, f[["past_13w"]] / f["past_13w"].std()], axis=1), lags=h)
            res["predict"][f"{s}|{h}w"] = {"alone": r, "with_momentum": r2}
        res["quintiles_13w"][s] = quintiles(f[s], f["fwd_13w"])
        # sub-periods
        for lab, sl in {"2006-2015": slice("2006", "2015"), "2016-2026": slice("2016", "2026")}.items():
            g = f.loc[sl]
            res["subsample"][f"{s}|13w|{lab}"] = hac_reg(g["fwd_13w"], g[[s]] / f[s].std(), lags=13)
    # reverse direction: weekly change in positioning vs the index return over the same / prior weeks
    for col in ["am_net", "lev_net", "dealer_net"]:
        dchg = f[col].diff(4)
        res["explained_by_past"][col] = hac_reg(dchg / dchg.std(), f[["past_4w"]] / f["past_4w"].std(), lags=4)
    # extremes: |z| > 2, non-overlapping 13-week windows
    base = f["fwd_13w"].dropna()
    for s in ["am_net_z", "lev_net_z"]:
        for side, mask in {"low(z<-2)": f[s] < -2, "high(z>2)": f[s] > 2}.items():
            ev, last = [], None
            for d, row in f[mask].iterrows():
                if last is None or (d - last).days > 91:
                    if not np.isnan(row["fwd_13w"]):
                        ev.append((str(d.date()), round(row["fwd_13w"] * 100, 1)))
                    last = d
            vals = [v for _, v in ev]
            res["extremes"][f"{s}|{side}"] = {
                "n": len(ev), "mean_fwd_13w": round(float(np.mean(vals)), 2) if vals else None,
                "hit": round(float(np.mean([v > 0 for v in vals])) * 100, 1) if vals else None,
                "base_mean": round(base.mean() * 100, 2), "base_hit": round((base > 0).mean() * 100, 1),
                "events": ev,
            }
    return f, res


# ---------------------------------------------------------------- FINRA short volume (DIX-style)
def dix_frame():
    sv = pd.read_csv(DATA / "shortvol.csv", parse_dates=["date"])
    closes = {}
    for s in DIX_UNIVERSE + ["SPY", "QQQ"]:
        p = DATA / "prices" / f"{s.replace('.', '-')}.csv"
        if p.exists():
            closes[s] = pd.read_csv(p, parse_dates=["date"]).set_index("date")["close"]
    px = pd.DataFrame(closes)
    sv = sv[sv["symbol"].isin(px.columns)]
    sv["price"] = [px.at[d, s] if d in px.index else np.nan for d, s in zip(sv["date"], sv["symbol"])]
    sv = sv.dropna(subset=["price"])
    stocks = sv[sv["symbol"].isin(DIX_UNIVERSE)]
    dix = (stocks["short_volume"] * stocks["price"]).groupby(stocks["date"]).sum() / \
          (stocks["total_volume"] * stocks["price"]).groupby(stocks["date"]).sum()
    f = pd.DataFrame({"dix": dix * 100})
    for etf in ["SPY", "QQQ"]:
        e = sv[sv["symbol"] == etf].set_index("date")
        f[f"{etf.lower()}_short_ratio"] = e["short_volume"] / e["total_volume"] * 100
    f["dix_ma5"] = f["dix"].rolling(5).mean()
    f["dix_z"] = zscore(f["dix_ma5"], 252)
    return f


def test_dix():
    f = dix_frame()
    res = {"days": int(len(f)), "start": str(f.index.min().date()), "end": str(f.index.max().date()),
           "predict": {}, "quintiles_20d": {}, "explained_by_past": {}}
    for idx in ["^GSPC", "^NDX"]:
        px = load_price(idx)["close"].reindex(f.index).ffill()
        g = f.copy()
        # signal known after today's close -> trade at next close
        for h in HORIZONS_D:
            g[f"fwd_{h}d"] = px.shift(-(h + 1)) / px.shift(-1) - 1
        g["past_20d"] = px / px.shift(20) - 1
        for s in ["dix_ma5", "dix_z", "spy_short_ratio", "qqq_short_ratio"]:
            x = g[[s]] / g[s].std()
            for h in HORIZONS_D:
                r = hac_reg(g[f"fwd_{h}d"], x, lags=h)
                r2 = hac_reg(g[f"fwd_{h}d"], pd.concat([x, g[["past_20d"]] / g["past_20d"].std()], axis=1), lags=h)
                res["predict"][f"{idx}|{s}|{h}d"] = {"alone": r, "with_momentum": r2}
            res["quintiles_20d"][f"{idx}|{s}"] = quintiles(g[s], g["fwd_20d"])
        res["explained_by_past"][idx] = hac_reg(g["dix_ma5"] / g["dix_ma5"].std(),
                                               g[["past_20d"]] / g["past_20d"].std(), lags=20)
    return f, res


# ---------------------------------------------------------------- FINRA ATS weekly (dark-pool share of volume)
def ats_frame():
    a = pd.read_csv(DATA / "ats_weekly.csv", parse_dates=["week"])
    out = {}
    for sym in a["symbol"].unique():
        px = load_price(sym)
        # dollar volume, not shares: Yahoo split-adjusts share counts, FINRA does not
        wk_dollars = (px["close"] * px["volume"]).resample("W-MON", label="left", closed="left").sum()
        s = a[a["symbol"] == sym].set_index("week")["ats_notional"]
        out[sym] = (s / wk_dollars.reindex(s.index)) * 100
    return pd.DataFrame(out).sort_index()


def test_ats(share):
    res = {"weeks": int(len(share)), "start": str(share.index.min().date()), "end": str(share.index.max().date()),
           "predict": {}}
    for sym, idx in {"SPY": "^GSPC", "QQQ": "^NDX"}.items():
        if sym not in share:
            continue
        px = load_price(idx)["close"]
        days = px.index
        entry = days.searchsorted(share.index + pd.Timedelta(weeks=4, days=5), side="left")
        ok = entry + 20 < len(days)
        s = share[sym][ok]
        e = entry[ok]
        fwd4 = pd.Series(px.values[e + 20] / px.values[e] - 1, index=s.index)
        chg = s.diff(4)
        res["predict"][f"{sym}|share_level|4w"] = hac_reg(fwd4, (s / s.std()).to_frame("x"), lags=4)
        res["predict"][f"{sym}|share_chg4|4w"] = hac_reg(fwd4, (chg / chg.std()).to_frame("x"), lags=4)
    return res


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    results, series = {}, {}
    for name in CFTC_CONTRACTS:
        f, r = test_cftc(name)
        results[f"cftc_{name}"] = r
        series[f"cftc_{name}"] = f
        f.to_csv(OUT / f"signals_cftc_{name}.csv")
    if (DATA / "shortvol.csv").exists():
        f, r = test_dix()
        results["dix"] = r
        f.to_csv(OUT / "signals_dix.csv")
    if (DATA / "ats_weekly.csv").exists():
        share = ats_frame()
        results["ats"] = test_ats(share)
        share.to_csv(OUT / "signals_ats_share.csv")
    (OUT / "backtest.json").write_text(json.dumps(results, indent=1, default=str))
    print("wrote", OUT / "backtest.json")
