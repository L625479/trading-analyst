"""Single-stock valuation score (SVS): how cheap is a stock vs its own recent history
and vs its sector peers, using only what was public at each month end.

  metrics (yields, so higher = cheaper):
     ey = trailing-12m net income / market cap
     sy = log(trailing-12m revenue / market cap)      works for loss-makers too
     by = book equity / market cap
  own z    : each metric vs its own rolling median over `own_months` (default 60 = 5 years),
             divided by its rolling std; averaged over the metrics available
  sector z : each metric vs the same month's sector median, divided by the sector's
             cross-sectional std (metrics winsorised 2/98 %), averaged
  score    : average of own z and sector z  (positive = cheap, like AFV)

Market cap = month-end close (split-adjusted) x latest filed diluted shares x splits since
that quarter, so pre/post-split data line up.  Fundamentals count from the month they
were first filed (restatements ignored).

Usage:  python stock_model.py AAPL NVDA JPM     -> current readings + last 24 months
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SD = ROOT / "data" / "stocks"
METRICS = ("ey", "sy", "by")


@dataclass(frozen=True)
class SParams:
    own_months: int = 60
    own_min: int = 36
    metrics: tuple = METRICS
    w_own: float = 0.5          # weight of own-history z in the score (rest = sector z)


def load():
    uni = pd.read_csv(SD / "universe.csv")
    fund = pd.read_csv(SD / "fundamentals.csv.gz", parse_dates=["end", "filed"])
    px = {}
    for k in ("close", "adj", "splits"):
        d = pd.read_csv(SD / f"prices_{k}.csv.gz", index_col=0, parse_dates=True)
        d.index = d.index.to_period("M")
        px[k] = d
    return uni, fund, px


def _asof(item: pd.DataFrame, months: pd.PeriodIndex):
    """Latest value (and its period end) filed by each month end."""
    item = item.sort_values("filed")
    item = item.assign(fm=item["filed"].dt.to_period("M"))
    # several values may be filed in one month: keep the one with the latest period end
    item = item.sort_values(["fm", "end"]).groupby("fm").last()
    v = item["val"].reindex(months.union(item.index)).ffill().reindex(months)
    e = item["end"].reindex(months.union(item.index)).ffill().reindex(months)
    # stale data (> 15 months since period end) is dropped
    age = (months.to_timestamp(how="end") - e).dt.days
    return v.where(age <= 460), e.where(age <= 460)


def panel(uni, fund, px) -> dict[str, pd.DataFrame]:
    """Monthly metric panels: dict metric -> DataFrame (months x tickers)."""
    close, splits = px["close"], px["splits"].fillna(0).replace(0, 1.0)
    months = close.index
    cum_after = splits[::-1].cumprod()[::-1].shift(-1).fillna(1.0)    # product of splits after month t
    out = {m: pd.DataFrame(index=months, columns=close.columns, dtype=float) for m in ("ey", "sy", "by", "mcap")}
    g = dict(tuple(fund.groupby("ticker")))
    for tk in close.columns:
        if tk not in g:
            continue
        f = g[tk]
        sh, sh_end = _asof(f[f["item"] == "shares"], months)
        if sh.isna().all():
            continue
        q = sh_end.dt.to_period("M")
        fac = pd.Series([cum_after[tk].get(p, np.nan) if pd.notna(p) else np.nan for p in q], index=months)
        mcap = close[tk] * sh * fac
        out["mcap"][tk] = mcap
        for item, m in (("ni", "ey"), ("rev", "sy"), ("equity", "by")):
            v, _ = _asof(f[f["item"] == item], months)
            out[m][tk] = v / mcap
    out["sy"] = np.log(out["sy"].where(out["sy"] > 0))
    return out


def own_z(x: pd.DataFrame, prm: SParams) -> pd.DataFrame:
    med = x.rolling(prm.own_months, min_periods=prm.own_min).median()
    sd = x.rolling(prm.own_months, min_periods=prm.own_min).std()
    return (x - med) / sd.where(sd > 0)


def sector_z(x: pd.DataFrame, sector: pd.Series) -> pd.DataFrame:
    lo, hi = x.quantile(0.02, axis=1), x.quantile(0.98, axis=1)
    xw = x.clip(lo, hi, axis=0)
    out = pd.DataFrame(index=x.index, columns=x.columns, dtype=float)
    for s, cols in sector.groupby(sector).groups.items():
        cols = [c for c in cols if c in x.columns]
        if len(cols) < 5:
            continue
        sub = xw[cols]
        med, sd = sub.median(axis=1), sub.std(axis=1)
        out[cols] = sub.sub(med, axis=0).div(sd.where(sd > 0), axis=0)
    return out


def scores(pan: dict, uni: pd.DataFrame, prm: SParams = SParams()) -> dict[str, pd.DataFrame]:
    sector = uni.set_index(uni["ticker"].str.replace("-", "."))["sector"]
    sector = sector[~sector.index.duplicated()]
    own = {m: own_z(pan[m], prm).clip(-4, 4) for m in prm.metrics}
    sec = {m: sector_z(pan[m], sector).clip(-4, 4) for m in prm.metrics}
    mean = lambda d: sum(v.fillna(0) for v in d.values()) / sum(v.notna().astype(int) for v in d.values()).replace(0, np.nan)  # noqa: E731
    z_own, z_sec = mean(own), mean(sec)
    has_core = pan["ey"].notna() | pan["sy"].notna()
    z = (prm.w_own * z_own + (1 - prm.w_own) * z_sec).where(z_own.notna() & z_sec.notna())
    z = z.fillna(z_own).fillna(z_sec).where(has_core)
    return {"z": z, "z_own": z_own.where(has_core), "z_sector": z_sec.where(has_core),
            **{f"own_{m}": v for m, v in own.items()}, **{f"sec_{m}": v for m, v in sec.items()}}


def verdict(z: float) -> str:
    if np.isnan(z):
        return "n/a"
    return "極貴" if z <= -1.5 else "偏貴" if z <= -0.75 else "合理" if z < 0.75 else "偏便宜" if z < 1.5 else "便宜"


def report(tickers, prm: SParams = SParams()):
    uni, fund, px = load()
    pan = panel(uni, fund, px)
    sc = scores(pan, uni, prm)
    t = sc["z"].dropna(how="all").index[-1]
    rows = []
    for tk in tickers:
        tk = tk.upper().replace("-", ".")
        if tk not in sc["z"].columns:
            rows.append({"ticker": tk, "note": "not in data: run python stock_data.py " + tk})
            continue
        rows.append({"ticker": tk, "month": str(t), "z": sc["z"].at[t, tk], "verdict": verdict(sc["z"].at[t, tk]),
                     "z_own": sc["z_own"].at[t, tk], "z_sector": sc["z_sector"].at[t, tk],
                     "pe": 1 / pan["ey"].at[t, tk] if pan["ey"].at[t, tk] > 0 else np.nan,
                     "ps": np.exp(-pan["sy"].at[t, tk]), "pb": 1 / pan["by"].at[t, tk] if pan["by"].at[t, tk] > 0 else np.nan,
                     "share_months_cheap_side_5y": (sc["z"][tk].iloc[-60:] > 0).mean()})
    return pd.DataFrame(rows), sc, pan


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    r, sc, _ = report(sys.argv[1:] or ["AAPL", "NVDA", "JPM"])
    print(r.round(2).to_string(index=False))
    print(sc["z"][[c for c in r["ticker"] if c in sc["z"]]].iloc[-24:].round(2).to_string())
