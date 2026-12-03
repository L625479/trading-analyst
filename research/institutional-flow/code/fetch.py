"""Download / refresh every data source the tracker uses.

Sources (all free and public):
  1. CFTC Traders in Financial Futures: weekly positions of asset managers,
     leveraged funds and dealers in S&P 500 and Nasdaq-100 E-mini futures.
  2. Yahoo Finance daily prices and volume.
  3. FINRA Reg SHO daily short-sale volume (off-exchange, i.e. dark pool / internalizer prints).
  4. FINRA OTC Transparency weekly ATS (dark pool) volume per symbol.

Each fetcher is incremental: rerunning only downloads what is missing.
Usage:  python fetch.py [cftc|prices|shortvol|ats|all]
"""
import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import pandas as pd
import requests

from config import (ATS_WEEKS, CFTC_CONTRACTS, CFTC_DATASET, DATA, DIX_UNIVERSE, INDEXES,
                    RAW, SHORTVOL_START, UA, WATCHLIST)

CFTC_FIELDS = [
    "report_date_as_yyyy_mm_dd", "open_interest_all",
    "asset_mgr_positions_long", "asset_mgr_positions_short",
    "lev_money_positions_long", "lev_money_positions_short",
    "dealer_positions_long_all", "dealer_positions_short_all",
]


def fetch_cftc():
    for name, code in CFTC_CONTRACTS.items():
        url = f"https://publicreporting.cftc.gov/resource/{CFTC_DATASET}.csv"
        params = {
            "$select": ",".join(CFTC_FIELDS),
            "$where": f"cftc_contract_market_code='{code}'",
            "$order": "report_date_as_yyyy_mm_dd",
            "$limit": 50000,
        }
        r = requests.get(url, params=params, headers=UA, timeout=60)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df["date"] = pd.to_datetime(df.pop("report_date_as_yyyy_mm_dd")).dt.normalize()
        df = df.sort_values("date").drop_duplicates("date")
        df.to_csv(DATA / f"cftc_{name}.csv", index=False)
        print(f"cftc {name}: {len(df)} weeks, last {df.date.max().date()}")


def _yahoo(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    # range=max silently returns quarterly bars, so ask for explicit epoch bounds
    params = {"period1": 0, "period2": int(time.time()), "interval": "1d"}
    r = requests.get(url, params=params, headers=UA, timeout=60)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose", q["close"])
    df = pd.DataFrame({
        "date": pd.to_datetime(res["timestamp"], unit="s").normalize(),
        "close": q["close"], "adjclose": adj, "volume": q["volume"],
    }).dropna(subset=["close"])
    return df.drop_duplicates("date", keep="last")


def fetch_prices():
    (DATA / "prices").mkdir(exist_ok=True)
    symbols = sorted(set(WATCHLIST + INDEXES + [s.replace(".", "-") for s in DIX_UNIVERSE]))
    for s in symbols:
        try:
            df = _yahoo(s)
            df.to_csv(DATA / "prices" / f"{s.replace('^', '_')}.csv", index=False)
        except Exception as e:  # keep going; one bad ticker should not stop the refresh
            print(f"prices {s}: failed ({e})")
        time.sleep(0.3)
    print(f"prices: {len(symbols)} symbols refreshed")


def _shortvol_day(d):
    url = f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d:%Y%m%d}.txt"
    try:
        r = requests.get(url, headers=UA, timeout=60)
    except requests.RequestException:
        return d, None
    if r.status_code != 200:
        return d, "missing"
    keep = set(WATCHLIST) | set(DIX_UNIVERSE)
    rows = []
    for line in r.text.splitlines()[1:]:
        p = line.split("|")
        if len(p) >= 5 and p[1] in keep:
            rows.append((d, p[1], float(p[2]), float(p[4])))
    return d, rows


def fetch_shortvol():
    path = DATA / "shortvol.csv"
    have = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame()
    done = set(have["date"].dt.date) if len(have) else set()
    miss_path = DATA / "shortvol_missing.txt"
    missing = set(miss_path.read_text().split()) if miss_path.exists() else set()
    days = [d.date() for d in pd.bdate_range(SHORTVOL_START, date.today())]
    todo = [d for d in days if d not in done and d.isoformat() not in missing]
    print(f"shortvol: {len(todo)} days to download")
    new = []
    with ThreadPoolExecutor(max_workers=12) as ex:
        for i, (d, rows) in enumerate(ex.map(_shortvol_day, todo)):
            if rows == "missing":
                if d < date.today() - timedelta(days=5):   # holidays; recent days may just be late
                    missing.add(d.isoformat())
            elif rows:
                new.extend(rows)
            if i % 250 == 0:
                print(f"  ...{i}/{len(todo)}")
    miss_path.write_text("\n".join(sorted(missing)))
    df = pd.DataFrame(new, columns=["date", "symbol", "short_volume", "total_volume"])
    if len(df):
        df["date"] = pd.to_datetime(df["date"])
    out = pd.concat([have, df]).drop_duplicates(["date", "symbol"]).sort_values(["date", "symbol"])
    out.to_csv(path, index=False)
    print(f"shortvol: {out.date.nunique()} days, last {out.date.max().date()}")


def _ats_week(week):
    url = "https://api.finra.org/data/group/otcMarket/name/weeklySummary"
    rows = []
    for tier in ("T1", "NMS"):   # FINRA renamed the tier code; try both
        body = {
            "limit": 1000,
            "compareFilters": [
                {"compareType": "EQUAL", "fieldName": "weekStartDate", "fieldValue": week},
                {"compareType": "EQUAL", "fieldName": "tierIdentifier", "fieldValue": tier},
                {"compareType": "EQUAL", "fieldName": "summaryTypeCode", "fieldValue": "ATS_W_SMBL"},
            ],
            "domainFilters": [{"fieldName": "issueSymbolIdentifier", "values": WATCHLIST}],
        }
        try:
            r = requests.post(url, json=body, headers={**UA, "Accept": "application/json"}, timeout=60)
        except requests.RequestException:
            continue
        if r.status_code == 200 and r.text.strip():
            for x in r.json():
                rows.append((week, x["issueSymbolIdentifier"], x["totalWeeklyShareQuantity"],
                             x["totalNotionalSum"], x["totalWeeklyTradeCount"]))
        if rows:
            break
    return rows


def fetch_ats():
    path = DATA / "ats_weekly.csv"
    have = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["week"])
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    weeks = [(monday - timedelta(weeks=k)).isoformat() for k in range(2, ATS_WEEKS + 2)]
    # FINRA publishes with a 2-4 week lag, so always re-pull the 4 newest weeks
    recent = set(weeks[:4])
    todo = [w for w in weeks if w in recent or w not in set(have["week"].astype(str))]
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = [r for rs in ex.map(_ats_week, todo) for r in rs]
    df = pd.DataFrame(rows, columns=["week", "symbol", "ats_shares", "ats_notional", "ats_trades"])
    out = pd.concat([have[~have["week"].astype(str).isin(todo)], df])
    out = out.drop_duplicates(["week", "symbol"]).sort_values(["week", "symbol"])
    out.to_csv(path, index=False)
    print(f"ats: {out.week.nunique()} weeks, last {out.week.max()}")


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    RAW.mkdir(exist_ok=True)
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    jobs = {"cftc": fetch_cftc, "prices": fetch_prices, "shortvol": fetch_shortvol, "ats": fetch_ats}
    for k, fn in jobs.items():
        if what in (k, "all"):
            t = time.time()
            fn()
            print(f"[{k}] {time.time() - t:.0f}s  ({datetime.now():%H:%M})")
