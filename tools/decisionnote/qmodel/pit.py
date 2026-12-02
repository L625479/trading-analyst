"""時點正確（point-in-time）資料層：SEC XBRL 原始事實（含申報日）、日線、FRED。

- 每個 XBRL 事實都帶 filed（申報日）。任何 as_of 只用 filed <= as_of 的數字，同一期間取最晚的申報（含重編）。
- 年度序列沿用 classifier.data_sec 的 tag 優先序；另外做季度（單季）序列，供營運動能使用。
- 快取在 qmodel/.cache/。
"""
from __future__ import annotations

import functools
import io
import json
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from classifier import data_sec as S

import os

# QMODEL_CACHE lets each forward-test round use its own fresh download directory
CACHE = Path(os.environ.get("QMODEL_CACHE") or Path(__file__).resolve().parent / ".cache")
CACHE.mkdir(exist_ok=True)

EXTRA_DURATION = {"inventory_chg": ["IncreaseDecreaseInInventories"]}
EXTRA_INSTANT = {"inventory": ["InventoryNet", "InventoryFinishedGoodsNetOfReserves"]}
DURATION = {**S.DURATION, **EXTRA_DURATION}
INSTANT = {**S.INSTANT, **EXTRA_INSTANT}
ALL_TAGS = sorted({t for v in list(DURATION.values()) + list(INSTANT.values()) for t in v})


# ---------------------------------------------------------------- raw facts
@functools.lru_cache(maxsize=None)
def raw_facts(cik: int) -> dict:
    p = CACHE / f"raw_{cik}.json"
    if p.exists():
        return json.loads(p.read_text())
    try:
        d = S._get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
    except requests.HTTPError:
        d = {}
    g = (d.get("facts") or {}).get("us-gaap") or {}
    slim = {}
    for tag in ALL_TAGS:
        node = g.get(tag)
        if not node:
            continue
        units = {}
        for u in ("USD", "shares"):
            if u in node["units"]:
                units[u] = [{k: f[k] for k in ("start", "end", "val", "filed", "form") if k in f}
                            for f in node["units"][u] if str(f.get("form", "")).startswith(("10-K", "10-Q"))]
        slim[tag] = {"units": units}
    p.write_text(json.dumps(slim))
    return slim


def _days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def annual(cik: int, as_of: str) -> dict:
    """與 classifier.data_sec.annual_facts 相同格式，但用本地原始事實在任意 as_of 重建。"""
    facts = raw_facts(cik)
    if not facts:
        return {"fy_ends": [], "series": {}, "taxonomy": None}
    series = {k: S._pick(facts, v, False, as_of) for k, v in DURATION.items()}
    ends = set()
    for k in ("revenue", "op_income", "ocf", "net_income"):
        ends |= set(series[k].keys())
    fy_ends = sorted(ends)
    for k, tags in INSTANT.items():
        vals = S._pick(facts, tags, True, as_of)
        mapped = {}
        for e in fy_ends:
            best = None
            for ie, v in vals.items():
                dd = abs(_days(ie, e))
                if dd <= 7 and (best is None or dd < best[0]):
                    best = (dd, v)
            if best:
                mapped[e] = best[1]
        series[k] = mapped
    return {"fy_ends": fy_ends, "series": series, "taxonomy": "us-gaap"}


def quarterly(cik: int, as_of: str, concept: str) -> pd.Series:
    """單季數字序列（index = 季末日）。來源：3 個月期間事實；缺的季用 年度 − 9 個月累計 或 累計差推出。"""
    facts = raw_facts(cik)
    tags = DURATION.get(concept, [])
    q3m, ytd, fy = {}, {}, {}
    for tag in tags:
        node = facts.get(tag)
        if not node:
            continue
        units = node["units"].get("USD") or node["units"].get("shares") or []
        best = {}
        for f in units:
            if f.get("filed", "9999") > as_of or "start" not in f:
                continue
            key = (f["start"], f["end"])
            if key not in best or f["filed"] > best[key][0]:
                best[key] = (f["filed"], float(f["val"]))
        for (s, e), (_, v) in best.items():
            n = _days(s, e)
            if 80 <= n <= 100:
                q3m.setdefault(e, v)
            elif 170 <= n <= 290:
                ytd.setdefault((s, e), v)
            elif 340 <= n <= 390:
                fy.setdefault((s, e), v)
    out = dict(q3m)
    # 第 4 季 = 年度 − 同一起始日的 9 個月累計
    for (s, e), v in fy.items():
        if e in out:
            continue
        nine = [(e2, v2) for (s2, e2), v2 in ytd.items() if s2 == s and 250 <= _days(s2, e2) <= 290]
        if nine:
            out[e] = v - nine[0][1]
    # 第 2、3 季 = 累計差
    for (s, e), v in ytd.items():
        if e in out:
            continue
        prev = [(e2, v2) for (s2, e2), v2 in ytd.items() if s2 == s and _days(e2, e) in range(80, 101)]
        if prev:
            out[e] = v - prev[0][1]
        elif 170 <= _days(s, e) <= 200:
            q1 = [v2 for e2, v2 in q3m.items() if 80 <= _days(s, e2) <= 100]
            if q1:
                out[e] = v - q1[0]
    if not out:
        return pd.Series(dtype=float)
    ser = pd.Series(out, dtype=float)
    ser.index = pd.to_datetime(ser.index)
    ser = ser.sort_index()
    ser = ser[~(ser.index.to_series().diff().dt.days.fillna(999) < 60)]
    return ser


def instant_series(cik: int, as_of: str, concept: str) -> pd.Series:
    """時點序列（index = 期末日），tag 依優先序補位，同一期末取最晚申報。"""
    facts = raw_facts(cik)
    out = {}
    for tag in INSTANT[concept]:
        node = facts.get(tag)
        if not node:
            continue
        best = {}
        for f in node["units"].get("USD", []):
            if f.get("filed", "9999") > as_of or "start" in f:
                continue
            if f["end"] not in best or f["filed"] > best[f["end"]][0]:
                best[f["end"]] = (f["filed"], float(f["val"]))
        for e, v in best.items():
            out.setdefault(e, v[1])
    ser = pd.Series(out, dtype=float)
    if ser.empty:
        return ser
    ser.index = pd.to_datetime(ser.index)
    return ser.sort_index()


# ---------------------------------------------------------------- prices
@functools.lru_cache(maxsize=None)
def prices(ticker: str) -> pd.DataFrame:
    p = CACHE / f"px_{ticker.replace('^', '_')}.csv"
    if p.exists():
        df = pd.read_csv(p, index_col=0, parse_dates=True)
        return df
    import yfinance as yf
    for attempt in range(3):
        try:
            df = yf.Ticker(ticker).history(start="2011-01-01", auto_adjust=True)[["Close", "Volume"]]
            df.index = pd.to_datetime(df.index, utc=True).tz_convert(None).normalize()
            break
        except Exception:  # noqa: BLE001
            time.sleep(2)
            df = pd.DataFrame(columns=["Close", "Volume"])
    df.to_csv(p)
    return df


@functools.lru_cache(maxsize=None)
def raw_close(ticker: str) -> pd.Series:
    """未調整收盤價（算市值用：股數 × 未調整價）。"""
    p = CACHE / f"pxraw_{ticker.replace('^', '_')}.csv"
    if p.exists():
        return pd.read_csv(p, index_col=0, parse_dates=True)["Close"]
    import yfinance as yf
    try:
        df = yf.Ticker(ticker).history(start="2011-01-01", auto_adjust=False)[["Close"]]
        df.index = pd.to_datetime(df.index, utc=True).tz_convert(None).normalize()
    except Exception:  # noqa: BLE001
        df = pd.DataFrame(columns=["Close"])
    df.to_csv(p)
    return df["Close"]


# ---------------------------------------------------------------- FRED
@functools.lru_cache(maxsize=None)
def fred(series_id: str) -> pd.Series:
    p = CACHE / f"fred_{series_id}.csv"
    if not p.exists():
        txt = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}", timeout=60).text
        p.write_text(txt)
    df = pd.read_csv(p)
    df.columns = ["date", "v"]
    s = pd.to_numeric(df["v"], errors="coerce")
    s.index = pd.to_datetime(df["date"])
    return s.dropna()


def universe() -> list[tuple[str, str]]:
    """S&P 500 現有成分（去掉金融與不動產）＋ classifier 三份標註樣本中的普通股。回傳 [(ticker, 來源)]。"""
    import yaml
    sp = pd.read_csv(CACHE / "sp500.csv")
    out = {}
    for _, r in sp.iterrows():
        if r["Sector"] in ("Financials", "Real Estate"):
            continue
        out[r["Symbol"].replace(".", "-")] = "sp500"
    root = Path(__file__).resolve().parent.parent / "classifier"
    for s in ("golden", "holdout", "holdout2"):
        d = yaml.safe_load((root / f"{s}_set.yaml").read_text())["tickers"]
        for t, lab in d.items():
            t = str(t)
            if (lab or {}).get("instrument") not in (None, "stock"):
                continue
            if (lab or {}).get("gate_financial"):
                continue
            out.setdefault(t, s)
    return sorted(out.items())


if __name__ == "__main__":
    import sys
    U = universe()
    print(len(U), "tickers")
    for x in ("DFII10", "DGS10", "INDPRO", "BAA10Y"):
        fred(x)
    t0 = time.time()
    for i, (t, src) in enumerate(U):
        try:
            cik = S.ticker_to_cik(t)
            if cik:
                raw_facts(cik)
            prices(t)
            raw_close(t)
        except Exception as e:  # noqa: BLE001
            print("ERR", t, e, file=sys.stderr)
        if i % 25 == 0:
            print(i, t, round(time.time() - t0), flush=True)
    for t in ("SPY",):
        prices(t)
    print("done", round(time.time() - t0))
