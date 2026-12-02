"""Fetch free market data and write a snapshot the analyst reads.

Sources (all free, no API key): Yahoo Finance via yfinance (prices, fundamentals,
ticker news), FRED CSV (macro), SEC EDGAR (recent filings), RSS (market news),
Wikipedia (S&P 500 constituents, cached in config/sp500.csv).

Output: data/latest.json and data/snapshots/<Taipei time>.json.gz (history for later review)
  - metrics: flat {"SPY.close": 600.1, "macro.DGS10": 4.1, ...}. Every number the
    report cites must be one of these keys (scripts/check_report.py enforces it).
  - everything else (news, filings, tables) is context for the analyst.

Usage: python scripts/fetch_market.py [--no-breadth] [--quick]
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from indicators import breadth, breadth_volume, movers, technicals, _num  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ET, TPE = ZoneInfo("America/New_York"), ZoneInfo("Asia/Taipei")
UA_BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
# SEC asks automated clients to identify themselves; set SEC_USER_AGENT to "Your Name you@example.com" if you like.
UA_SEC = {"User-Agent": os.environ.get("SEC_USER_AGENT", "trading-analyst personal research script admin@example.com")}

ERRORS: list[str] = []


def log(msg):
    print(msg, flush=True)


def guard(section):
    """Decorator: a failing section is recorded in ERRORS instead of killing the run."""
    def wrap(fn):
        def inner(*a, **k):
            t0 = time.time()
            try:
                out = fn(*a, **k)
                log(f"  ok   {section} ({time.time() - t0:.1f}s)")
                return out
            except Exception as e:  # noqa: BLE001
                ERRORS.append(f"{section}: {type(e).__name__}: {str(e)[:200]}")
                log(f"  FAIL {section}: {type(e).__name__}: {e}")
                traceback.print_exc(limit=2)
                return None
        return inner
    return wrap


def session_label(now_et: datetime) -> str:
    if now_et.weekday() >= 5:
        return "weekend"
    t = now_et.hour * 60 + now_et.minute
    if t < 9 * 60 + 30:
        return "pre-open"
    if t < 16 * 60:
        return "intraday"
    return "after-close"


def bar_in_progress(last_bar, now_et: datetime | None = None) -> bool:
    """True when the last daily bar is today's US session that has not finished yet.

    Its price is the latest quote (fine), but its volume covers only part of the day, so
    volume statistics must use the previous, complete session instead.
    """
    now_et = now_et or datetime.now(ET)
    if last_bar is None:
        return False
    if pd.Timestamp(last_bar).date() != now_et.date():
        return False
    return now_et.weekday() < 5 and now_et.hour * 60 + now_et.minute < 16 * 60 + 30


# ---------------------------------------------------------------- prices
def download(symbols: list[str], period="2y", chunk_size=40, pause=2.0, budget_s=360) -> dict[str, pd.DataFrame]:
    """Daily bars in small, throttled batches: Yahoo answers 429 when hit with 100+ symbols at once.

    Stops early (keeping what it has) once `budget_s` seconds are spent, so a slow Yahoo
    cannot push the whole run past the scheduler's timeout.
    """
    import yfinance as yf
    out = {}
    t0 = time.time()
    for i in range(0, len(symbols), chunk_size):
        if time.time() - t0 > budget_s:
            ERRORS.append(f"prices: time budget {budget_s}s used up after {i}/{len(symbols)} symbols")
            break
        chunk = symbols[i:i + chunk_size]
        raw = None
        for attempt in range(3):
            try:
                raw = yf.download(chunk, period=period, interval="1d", auto_adjust=True, group_by="ticker",
                                  progress=False, threads=4, timeout=20)
                if raw is not None and not raw.empty:
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(8 * (attempt + 1))  # back off on 429 / empty answers
        if raw is None or raw.empty:
            continue
        if i + chunk_size < len(symbols):
            time.sleep(pause)
        for s in chunk:
            try:
                df = raw[s] if isinstance(raw.columns, pd.MultiIndex) else raw
                df = df.dropna(how="all")
                if len(df):
                    df.index = [pd.Timestamp(x).tz_localize(None) if getattr(x, "tzinfo", None) else pd.Timestamp(x)
                                for x in df.index]
                    out[s] = df
            except KeyError:
                pass
    missing = [s for s in symbols if s not in out]
    if missing:
        ERRORS.append(f"prices: no data for {', '.join(missing[:30])}{' …' if len(missing) > 30 else ''}")
    return out


@guard("prices: market, sectors, watchlist")
def fetch_core_prices(cfg):
    alias = dict(cfg["market"])
    alias.update({s: s for s in cfg["sectors"]})
    alias.update({s: s for s in cfg.get("watchlist", [])})
    bars = download(sorted(set(alias.values())))
    tech = {}
    for name, sym in alias.items():
        if sym in bars:
            try:  # one bad symbol must not take down the whole price step
                df = bars[sym]
                # futures volume collapses around contract rolls, so relative volume would be noise
                t = technicals(df, partial_last=bar_in_progress(df.index[-1]), with_volume=not sym.endswith("=F"))
                if t:
                    tech[name] = t
            except Exception as e:  # noqa: BLE001
                ERRORS.append(f"technicals {name}: {type(e).__name__}: {str(e)[:160]}")
    return tech


@guard("breadth: S&P 500 constituents")
def fetch_breadth(cfg):
    members = sp500_members()
    syms = [m["yahoo"] for m in members]
    closes, volumes = sp500_bars(syms)
    b = breadth(closes)
    try:
        bv = breadth_volume(closes, volumes, partial_last=bar_in_progress(closes.index[-1]))
        b.update(bv)
        if not bv:
            ERRORS.append("breadth volume: no usable member volume")
    except Exception as e:  # noqa: BLE001
        ERRORS.append(f"breadth volume: {type(e).__name__}: {str(e)[:160]}")
    mv = movers(closes, cfg["breadth"].get("top_movers", 10))
    meta = {m["yahoo"]: m for m in members}
    for side in mv.values():
        for row in side:
            m = meta.get(row["ticker"], {})
            row.update(name=m.get("name"), sector=m.get("sector"))
    # sector-level breadth from GICS sector of each member
    sec = {}
    sma200 = closes.rolling(200, min_periods=200).mean().iloc[-1]
    last = closes.ffill().iloc[-1]
    r1 = closes.ffill().pct_change(fill_method=None).iloc[-1]
    for gics in sorted({m["sector"] for m in members if m.get("sector")}):
        cols = [m["yahoo"] for m in members if m.get("sector") == gics and m["yahoo"] in closes]
        v = sma200[cols].notna()
        sec[gics] = {
            "n": len(cols),
            "pct_above_200d": _num((last[cols][v] > sma200[cols][v]).mean(), 4) if v.any() else None,
            "median_ret_1d": _num(r1[cols].median(), 4),
        }
    return {"summary": b, "movers": mv, "by_sector": sec}


CLOSES_CACHE = ROOT / "data" / "cache" / "sp500_close.csv.gz"
VOLUME_CACHE = ROOT / "data" / "cache" / "sp500_volume.csv.gz"


def _read_cache(path):
    if not path.exists():
        return None
    try:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    except Exception as e:  # noqa: BLE001
        ERRORS.append(f"breadth cache {path.name} unreadable, rebuilding ({type(e).__name__})")
        return None


def _merge_cache(new: pd.DataFrame, cached, fresh: bool, syms: list[str]) -> pd.DataFrame:
    if cached is not None and fresh:
        df = new.combine_first(cached) if len(new) else cached
    else:
        df = new
    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]
    df = df.loc[df.index >= df.index.max() - pd.Timedelta(days=430)]
    return df[[s for s in syms if s in df.columns]]


def sp500_bars(syms: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Closes and volumes for all members. Keeps ~14 months in a committed cache and only
    downloads the last few sessions each run (500 symbols x 5 days instead of x 14 months).
    The newest downloaded rows always replace cached ones, so a partial intraday bar saved by
    an intraday run is overwritten by the complete bar on the next run."""
    cc, cv = _read_cache(CLOSES_CACHE), _read_cache(VOLUME_CACHE)
    fresh = (cc is not None and cv is not None and len(cc) > 200
             and (pd.Timestamp.now() - cc.index[-1]).days <= 10)
    need_full = [s for s in syms if not fresh or s not in cc.columns or s not in cv.columns]
    recent = [s for s in syms if s not in need_full]
    fc, fv = [], []
    for group, period, kw in ((recent, "10d", dict(chunk_size=100, pause=1.0, budget_s=180)),
                              (need_full, "14mo", dict(budget_s=420))):
        if not group:
            continue
        if period == "14mo":
            log(f"  breadth: full history for {len(group)} symbols")
        bars = download(group, period=period, **kw)
        fc.append(pd.DataFrame({s: df["Close"] for s, df in bars.items()}))
        fv.append(pd.DataFrame({s: df["Volume"] for s, df in bars.items() if "Volume" in df}))
    nc = pd.concat(fc, axis=1, sort=True) if fc else pd.DataFrame()
    nv = pd.concat(fv, axis=1, sort=True) if fv else pd.DataFrame()
    closes = _merge_cache(nc, cc, fresh, syms)
    volumes = _merge_cache(nv, cv, fresh, syms).reindex(closes.index)
    CLOSES_CACHE.parent.mkdir(parents=True, exist_ok=True)
    closes.round(4).to_csv(CLOSES_CACHE, compression="gzip")
    volumes.round(0).to_csv(VOLUME_CACHE, compression="gzip", float_format="%.0f")
    return closes, volumes


def sp500_closes(syms: list[str]) -> pd.DataFrame:
    return sp500_bars(syms)[0]


def sp500_members() -> list[dict]:
    cache = ROOT / "config" / "sp500.csv"
    try:
        r = requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=UA_BROWSER, timeout=30)
        r.raise_for_status()
        t = pd.read_html(io.StringIO(r.text), attrs={"id": "constituents"})[0]
        df = pd.DataFrame({"symbol": t["Symbol"], "name": t["Security"], "sector": t["GICS Sector"],
                           "industry": t["GICS Sub-Industry"]})
        if len(df) > 400:
            df.to_csv(cache, index=False)
    except Exception as e:  # noqa: BLE001
        if not cache.exists():
            raise
        ERRORS.append(f"sp500 list: using cached {cache.name} ({type(e).__name__})")
        df = pd.read_csv(cache)
    df["yahoo"] = df["symbol"].str.replace(".", "-", regex=False)
    return df.to_dict("records")


# ---------------------------------------------------------------- fundamentals
INFO_FIELDS = {
    "shortName": "name", "sector": "sector", "industry": "industry", "marketCap": "market_cap",
    "trailingPE": "pe_ttm", "forwardPE": "pe_fwd", "trailingPegRatio": "peg", "priceToSalesTrailing12Months": "ps_ttm",
    "priceToBook": "pb", "enterpriseToEbitda": "ev_ebitda", "trailingEps": "eps_ttm", "forwardEps": "eps_fwd",
    "revenueGrowth": "rev_growth_yoy", "earningsGrowth": "eps_growth_yoy", "grossMargins": "gross_margin",
    "operatingMargins": "op_margin", "profitMargins": "net_margin", "returnOnEquity": "roe",
    "debtToEquity": "debt_to_equity", "freeCashflow": "fcf", "dividendYield": "div_yield", "beta": "beta",
    "targetMeanPrice": "target_mean", "targetLowPrice": "target_low", "targetHighPrice": "target_high",
    "recommendationMean": "rec_mean", "numberOfAnalystOpinions": "n_analysts", "shortPercentOfFloat": "short_pct_float",
    "preMarketPrice": "premarket_price", "preMarketChangePercent": "premarket_chg_pct",
}


@guard("fundamentals + ticker news (yfinance)")
def fetch_fundamentals(cfg):
    import yfinance as yf
    out, news = {}, {}
    for sym in cfg.get("watchlist", []):
        t = yf.Ticker(sym)
        row = {}
        try:
            info = t.info or {}
            for k, v in INFO_FIELDS.items():
                if info.get(k) is not None:
                    row[v] = info[k]
            if row.get("fcf") and row.get("market_cap"):
                row["fcf_yield"] = _num(row["fcf"] / row["market_cap"], 4)
        except Exception as e:  # noqa: BLE001
            ERRORS.append(f"info {sym}: {type(e).__name__}: {e}")
        try:
            cal = t.calendar or {}
            ed = cal.get("Earnings Date") if isinstance(cal, dict) else None
            if ed:
                row["next_earnings"] = str(ed[0])
        except Exception:  # noqa: BLE001
            pass
        try:
            q = t.quarterly_income_stmt
            if q is not None and not q.empty and "Total Revenue" in q.index:
                rev = q.loc["Total Revenue"].dropna()
                row["rev_last_q"] = float(rev.iloc[0])
                row["rev_last_q_date"] = str(pd.Timestamp(rev.index[0]).date())
                if len(rev) >= 5:
                    row["rev_growth_q_yoy"] = _num(rev.iloc[0] / rev.iloc[4] - 1, 4)
        except Exception:  # noqa: BLE001
            pass
        out[sym] = row
        try:
            items = []
            for n in (t.news or [])[:6]:
                c = n.get("content", n)
                url = (c.get("canonicalUrl") or {}).get("url") if isinstance(c.get("canonicalUrl"), dict) else c.get("link")
                items.append({"title": c.get("title"), "published": c.get("pubDate") or c.get("providerPublishTime"),
                              "source": (c.get("provider") or {}).get("displayName") if isinstance(c.get("provider"), dict) else c.get("publisher"),
                              "url": url})
            news[sym] = items
        except Exception as e:  # noqa: BLE001
            ERRORS.append(f"news {sym}: {type(e).__name__}: {e}")
    return out, news


# ---------------------------------------------------------------- macro
@guard("macro (FRED)")
def fetch_fred(cfg):
    start = (datetime.now() - timedelta(days=800)).strftime("%Y-%m-%d")
    out, metrics = {}, {}
    failures = 0
    for sid, label in cfg["fred"].items():
        if failures >= 2 and not out:
            # FRED unreachable from this network (seen 2026-12-01: every series timed out through the
            # proxy, costing ~15 min). Stop after two dead series instead of trying all of them.
            ERRORS.append(f"FRED {sid}: skipped, FRED unreachable this run")
            continue
        try:
            for attempt in range(2):
                try:
                    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv",
                                     params={"id": sid, "cosd": start}, headers=UA_BROWSER, timeout=(10, 25))
                    r.raise_for_status()
                    break
                except requests.RequestException:
                    if attempt == 1:
                        raise
                    time.sleep(3)
            df = pd.read_csv(io.StringIO(r.text))
            df.columns = ["date", "value"]
            df["value"] = pd.to_numeric(df["value"], errors="coerce")
            df = df.dropna()
            last, prev = df.iloc[-1], df.iloc[-2]
            out[sid] = {"label": label, "date": last["date"], "value": float(last["value"]),
                        "prev_date": prev["date"], "prev": float(prev["value"])}
            metrics[sid] = float(last["value"])
            if sid == "CPIAUCSL" and len(df) >= 13:
                metrics["CPI_YOY"] = _num(df["value"].iloc[-1] / df["value"].iloc[-13] - 1, 4)
                out[sid]["yoy"] = metrics["CPI_YOY"]
            if sid == "UNRATE" and len(df) >= 4:
                metrics["UNRATE_CHG_3M"] = _num(df["value"].iloc[-1] - df["value"].iloc[-4], 2)
                # Sahm-style: 3m avg vs min of prior 12m 3m-avgs
                ma3 = df["value"].rolling(3).mean()
                if len(ma3.dropna()) >= 13:
                    metrics["SAHM"] = _num(ma3.iloc[-1] - ma3.iloc[-13:-1].min(), 2)
            if sid == "ICSA" and len(df) >= 4:
                metrics["ICSA_4WK"] = _num(df["value"].iloc[-4:].mean(), 0)
        except Exception as e:  # noqa: BLE001
            failures += 1
            ERRORS.append(f"FRED {sid}: {type(e).__name__}: {str(e)[:160]}")
    return out, metrics


# ---------------------------------------------------------------- SEC filings
@guard("SEC EDGAR filings")
def fetch_filings(cfg, days=21):
    r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA_SEC, timeout=30)
    r.raise_for_status()
    cik = {v["ticker"].upper(): int(v["cik_str"]) for v in r.json().values()}
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    out = {}
    for sym in cfg.get("watchlist", []):
        c = cik.get(sym.upper().replace("-", "."), cik.get(sym.upper()))
        if not c:
            continue
        time.sleep(0.15)  # SEC fair-access: <10 req/s
        s = requests.get(f"https://data.sec.gov/submissions/CIK{c:010d}.json", headers=UA_SEC, timeout=30)
        s.raise_for_status()
        rec = s.json()["filings"]["recent"]
        rows = []
        for form, date, acc, doc, items in zip(rec["form"], rec["filingDate"], rec["accessionNumber"],
                                               rec["primaryDocument"], rec.get("items", [""] * len(rec["form"]))):
            if date < since:
                break
            if form in ("10-K", "10-Q", "8-K", "6-K", "20-F", "S-1", "DEF 14A", "SC 13D", "4"):
                if form == "4" and len(rows) > 15:
                    continue
                rows.append({"form": form, "date": date, "items": items,
                             "url": f"https://www.sec.gov/Archives/edgar/data/{c}/{acc.replace('-', '')}/{doc}"})
        out[sym] = rows[:20]
    return out


# ---------------------------------------------------------------- news
@guard("news RSS")
def fetch_news(cfg):
    import feedparser
    out = []
    n = cfg.get("news_max_items", 12)
    for src in cfg.get("news", []):
        try:
            r = requests.get(src["url"], headers=UA_BROWSER, timeout=20)
            r.raise_for_status()
            feed = feedparser.parse(r.content)
            for e in feed.entries[:n]:
                out.append({"source": src["name"], "title": e.get("title"), "published": e.get("published"),
                            "summary": (e.get("summary") or "")[:300], "url": e.get("link")})
        except Exception as e:  # noqa: BLE001
            ERRORS.append(f"news {src['name']}: {type(e).__name__}: {e}")
    return out


# ---------------------------------------------------------------- main
def flatten(tech, fundamentals, macro_metrics, br):
    m = {}
    for name, d in (tech or {}).items():
        for k, v in d.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                m[f"{name}.{k}"] = v
    for sym, d in (fundamentals or {}).items():
        for k, v in d.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                m[f"{sym}.{k}"] = v
    for k, v in (macro_metrics or {}).items():
        if v is not None:
            m[f"macro.{k}"] = v
    if br:
        for k, v in br["summary"].items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                m[f"breadth.{k}"] = v
    # handy derived cross-asset numbers
    if "RSP.ret_1m" in m and "SPY.ret_1m" in m:
        m["derived.rsp_minus_spy_1m"] = round(m["RSP.ret_1m"] - m["SPY.ret_1m"], 4)
    if "IWM.ret_1m" in m and "SPY.ret_1m" in m:
        m["derived.iwm_minus_spy_1m"] = round(m["IWM.ret_1m"] - m["SPY.ret_1m"], 4)
    if "TNX.close" in m and "IRX.close" in m:   # Yahoo quotes: ^TNX is 10y yield x10, ^IRX is 13-week bill yield
        m["derived.curve_10y_3m"] = round(m["TNX.close"] / 10 - m["IRX.close"], 3)
    if "HYG.ret_1m" in m and "LQD.ret_1m" in m:
        m["derived.hyg_minus_lqd_1m"] = round(m["HYG.ret_1m"] - m["LQD.ret_1m"], 4)
    if "macro.DGS10" in m and "macro.CPI_YOY" in m:
        m["derived.real_10y_approx"] = round(m["macro.DGS10"] - 100 * m["macro.CPI_YOY"], 2)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-breadth", action="store_true", help="skip the 500-stock scan (faster)")
    ap.add_argument("--quick", action="store_true", help="prices + macro only")
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    log(f"== fetch {now.astimezone(TPE):%Y-%m-%d %H:%M} Taipei | {session_label(now.astimezone(ET))}")

    tech = fetch_core_prices(cfg)
    br = None if (args.no_breadth or args.quick or not cfg.get("breadth", {}).get("enabled")) else fetch_breadth(cfg)
    fund_news = None if args.quick else fetch_fundamentals(cfg)
    fundamentals, ticker_news = fund_news if fund_news else ({}, {})
    fred = fetch_fred(cfg)
    macro, macro_metrics = fred if fred else ({}, {})
    filings = None if args.quick else fetch_filings(cfg)
    news = None if args.quick else fetch_news(cfg)

    snap = {
        "generated_at_utc": now.isoformat(timespec="seconds"),
        "generated_at_taipei": now.astimezone(TPE).strftime("%Y-%m-%d %H:%M"),
        "generated_at_et": now.astimezone(ET).strftime("%Y-%m-%d %H:%M"),
        "session": session_label(now.astimezone(ET)),
        "universe": {"market": list(cfg["market"]), "sectors": cfg["sectors"], "watchlist": cfg.get("watchlist", [])},
        "metrics": flatten(tech, fundamentals, macro_metrics, br),
        "technicals": tech or {},
        "fundamentals": fundamentals,
        "macro": macro,
        "breadth": br,
        "filings": filings or {},
        "news": {"market": news or [], "tickers": ticker_news},
        "errors": ERRORS,
    }
    (ROOT / "data" / "snapshots").mkdir(parents=True, exist_ok=True)
    body = json.dumps(snap, ensure_ascii=False, indent=1, default=str)
    (ROOT / "data" / "latest.json").write_text(body, encoding="utf-8")
    stamp = now.astimezone(TPE).strftime("%Y-%m-%d_%H%M")
    with gzip.open(ROOT / "data" / "snapshots" / f"{stamp}.json.gz", "wt", encoding="utf-8") as f:
        f.write(body)
    log(f"== wrote data/latest.json: {len(snap['metrics'])} metrics, {len(ERRORS)} errors")
    for e in ERRORS:
        log(f"WARNING: {e}")
    if not tech:
        log("ERROR: no price data at all")
        sys.exit(2)


if __name__ == "__main__":
    main()
