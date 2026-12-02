"""Point-in-time fundamentals and prices for single stocks (free sources only).

  * SEC EDGAR XBRL company facts (data.sec.gov): net income, revenue, book equity,
    diluted shares, each with the date it was first filed -> no look-ahead.
  * Yahoo (yfinance): monthly close (split-adjusted), adjusted close (total return)
    and split events.
  * S&P 500 list with GICS sector and CIK: Wikipedia (today's members only ->
    survivorship bias in any backtest; stated in the report).

Run:  python stock_data.py            -> ../data/stocks/{universe,fundamentals,prices_*}.csv
      python stock_data.py NVDA PLTR  -> adds / refreshes these tickers only
"""
from __future__ import annotations

import gzip
import io
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SD = ROOT / "data" / "stocks"
RAW = ROOT / ".raw" / "sec"
UA = {"User-Agent": "TradingAnalystResearch research@example.com", "Accept-Encoding": "gzip"}

NI_TAGS = ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"]
REV_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
            "RevenuesNetOfInterestExpense", "InterestAndDividendIncomeOperating"]
EQ_TAGS = ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]
SH_TAGS = ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"]


def _get(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    b = gzip.decompress(b)
                return b
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(url)


def sp500_universe() -> pd.DataFrame:
    html = _get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies").decode()
    t = pd.read_html(io.StringIO(html))[0]
    t = t.rename(columns={"Symbol": "ticker", "Security": "name", "GICS Sector": "sector",
                          "GICS Sub-Industry": "industry", "CIK": "cik"})
    return t[["ticker", "name", "sector", "industry", "cik"]]


def cik_lookup(tickers) -> dict:
    d = json.loads(_get("https://www.sec.gov/files/company_tickers.json"))
    m = {v["ticker"].upper(): int(v["cik_str"]) for v in d.values()}
    return {t: m.get(t.upper().replace("-", "."), m.get(t.upper().replace(".", "-"))) for t in tickers}


# ------------------------------------------------------------------ XBRL -> quarterly
def _facts(g: dict, tags: list[str], unit: str) -> pd.DataFrame:
    """All entries of the first tags that exist, merged by priority (earlier tag wins per period)."""
    out = []
    for pr, tag in enumerate(tags):
        if tag in g and unit in g[tag]["units"]:
            d = pd.DataFrame(g[tag]["units"][unit])
            d["prio"] = pr
            out.append(d)
    if not out:
        return pd.DataFrame()
    d = pd.concat(out, ignore_index=True)
    d["end"] = pd.to_datetime(d["end"])
    d["filed"] = pd.to_datetime(d["filed"])
    if "start" in d:
        d["start"] = pd.to_datetime(d["start"])
    return d


def _first_filed(d: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Value as first filed for each period (later restatements ignored = point in time)."""
    d = d.sort_values(["prio", "filed"])
    return d.groupby(keys, as_index=False).first()


def quarterly_avg(d: pd.DataFrame) -> pd.DataFrame:
    """Share counts are averages, not flows: use the 3-month figure, else the annual one."""
    if d.empty:
        return pd.DataFrame(columns=["end", "val", "filed"])
    d = d.dropna(subset=["start"]).copy()
    d["days"] = (d["end"] - d["start"]).dt.days
    d = _first_filed(d, ["start", "end"])
    d = d[((d["days"] >= 80) & (d["days"] <= 100)) | ((d["days"] >= 350) & (d["days"] <= 380))]
    d = d.sort_values(["end", "days"])          # prefer the 3-month figure at a shared end date
    return d.drop_duplicates("end", keep="first")[["end", "val", "filed"]]


def quarterly_flow(d: pd.DataFrame) -> pd.DataFrame:
    """3-month values (end, val, filed); Q4 derived from the annual figure when not tagged."""
    if d.empty:
        return pd.DataFrame(columns=["end", "val", "filed"])
    d = d.dropna(subset=["start"]).copy()
    d["days"] = (d["end"] - d["start"]).dt.days
    d = _first_filed(d, ["start", "end"])
    q = d[(d["days"] >= 80) & (d["days"] <= 100)][["start", "end", "val", "filed"]]
    ytd = d[(d["days"] >= 170) & (d["days"] <= 285)]
    ann = d[(d["days"] >= 350) & (d["days"] <= 380)]
    have = set(q["end"])
    add = []
    for _, a in ann.iterrows():
        if a["end"] in have:
            continue
        inside = q[(q["start"] >= a["start"] - pd.Timedelta(days=7)) & (q["end"] < a["end"])]
        if len(inside) == 3:
            add.append({"start": inside["end"].max() + pd.Timedelta(days=1), "end": a["end"],
                        "val": a["val"] - inside["val"].sum(), "filed": a["filed"]})
            continue
        # annual minus 9-month YTD from the same fiscal start
        y9 = ytd[(abs((ytd["start"] - a["start"]).dt.days) <= 7) & (ytd["days"] >= 255)]
        if len(y9):
            y = y9.sort_values("end").iloc[-1]
            add.append({"start": y["end"] + pd.Timedelta(days=1), "end": a["end"],
                        "val": a["val"] - y["val"], "filed": a["filed"]})
    if add:
        q = pd.concat([q, pd.DataFrame(add)], ignore_index=True)
    return q.sort_values("end").drop_duplicates("end", keep="first")[["end", "val", "filed"]]


def ttm(q: pd.DataFrame) -> pd.DataFrame:
    """Trailing 4 quarters; known once the last of the four was filed."""
    q = q.sort_values("end").reset_index(drop=True)
    rows = []
    for i in range(3, len(q)):
        w = q.iloc[i - 3 : i + 1]
        span = (w["end"].iloc[-1] - w["end"].iloc[0]).days
        if 250 <= span <= 300:
            rows.append({"end": w["end"].iloc[-1], "val": w["val"].sum(), "filed": w["filed"].max()})
    return pd.DataFrame(rows, columns=["end", "val", "filed"])


def parse_company(js: dict) -> pd.DataFrame:
    g = js.get("facts", {}).get("us-gaap", {})
    dei = js.get("facts", {}).get("dei", {})
    out = []
    for name, tags, unit in (("ni", NI_TAGS, "USD"), ("rev", REV_TAGS, "USD")):
        t = ttm(quarterly_flow(_facts(g, tags, unit)))
        t["item"] = name
        out.append(t)
    eq = _facts(g, EQ_TAGS, "USD")
    if not eq.empty:
        eq = _first_filed(eq, ["end"])[["end", "val", "filed"]]
        eq["item"] = "equity"
        out.append(eq)
    sh = quarterly_avg(_facts(g, SH_TAGS, "shares"))
    if sh.empty and "EntityCommonStockSharesOutstanding" in dei:
        sh = _first_filed(_facts(dei, ["EntityCommonStockSharesOutstanding"], "shares"), ["end"])[["end", "val", "filed"]]
    sh["item"] = "shares"
    out.append(sh)
    return pd.concat(out, ignore_index=True)


def fetch_fundamentals(ciks: dict) -> pd.DataFrame:
    RAW.mkdir(parents=True, exist_ok=True)

    def one(item):
        tk, cik = item
        if not cik:
            return None
        fp = RAW / f"CIK{int(cik):010d}.json.gz"
        try:
            if not fp.exists():
                b = _get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json")
                fp.write_bytes(gzip.compress(b))
                time.sleep(0.15)
            d = parse_company(json.loads(gzip.decompress(fp.read_bytes())))
            d.insert(0, "ticker", tk)
            return d
        except Exception as e:  # noqa: BLE001
            print("fail", tk, e)
            return None

    with ThreadPoolExecutor(5) as ex:
        res = [r for r in ex.map(one, ciks.items()) if r is not None]
    return pd.concat(res, ignore_index=True)


def fetch_prices(tickers: list[str], start="2004-01-01") -> dict:
    import yfinance as yf
    close, adj, splits = [], [], []
    for i in range(0, len(tickers), 80):
        b = [t.replace(".", "-") for t in tickers[i : i + 80]]
        for k in range(4):
            try:
                d = yf.download(b, start=start, interval="1mo", actions=True, auto_adjust=False,
                                progress=False, group_by="column", threads=True)
                break
            except Exception:  # noqa: BLE001
                time.sleep(5 * (k + 1))
        close.append(d["Close"]), adj.append(d["Adj Close"]), splits.append(d["Stock Splits"])
        time.sleep(2)
    f = lambda xs: pd.concat(xs, axis=1).rename(columns=lambda c: c.replace("-", "."))  # noqa: E731
    return {"close": f(close), "adj": f(adj), "splits": f(splits)}


def main(args):
    SD.mkdir(parents=True, exist_ok=True)
    if args:
        uni = pd.read_csv(SD / "universe.csv") if (SD / "universe.csv").exists() else pd.DataFrame()
        new = pd.DataFrame({"ticker": [a.upper() for a in args]})
        cl = cik_lookup(new["ticker"])
        new["cik"] = new["ticker"].map(cl)
        new["sector"] = "n/a"
        uni = pd.concat([uni, new[~new["ticker"].isin(uni.get("ticker", []))]], ignore_index=True)
        todo = new
    else:
        uni = sp500_universe()
        todo = uni
    uni.to_csv(SD / "universe.csv", index=False)
    fund = fetch_fundamentals(dict(zip(todo["ticker"], todo["cik"])))
    fp = SD / "fundamentals.csv.gz"
    if args and fp.exists():
        old = pd.read_csv(fp)
        fund = pd.concat([old[~old["ticker"].isin(todo["ticker"])], fund], ignore_index=True)
    fund.to_csv(fp, index=False)
    px = fetch_prices(list(todo["ticker"]))
    for k, v in px.items():
        f2 = SD / f"prices_{k}.csv.gz"
        if args and f2.exists():
            old = pd.read_csv(f2, index_col=0, parse_dates=True)
            v = pd.concat([old.drop(columns=[c for c in v.columns if c in old.columns]), v], axis=1)
        v.to_csv(f2)
    print(len(uni), "tickers;", fund["ticker"].nunique(), "with fundamentals")


if __name__ == "__main__":
    main(sys.argv[1:])
