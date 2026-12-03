"""Institutional positioning and dark-pool flow ("籌碼") for the twice-daily report.

Ported from the user's local tool `institutional-flow-tracker` (see research/institutional-flow/).
Same sources, same formulas; this script only computes today's readings, while the backtest that
says how much they are worth lives in research/institutional-flow/ (code + output/backtest.json).

Sources (all free, no key):
  * CFTC Traders in Financial Futures (publicreporting.cftc.gov): net positions of asset managers,
    leveraged funds (hedge funds) and dealers in E-mini S&P 500 (ES) and Nasdaq-100 (NQ) futures.
    Positions as of Tuesday, published Friday.
  * FINRA Reg SHO daily short volume (cdn.finra.org): short share of off-exchange volume, per symbol.
    A large-cap, dollar-weighted version is the DIX-style "dark-pool short ratio".
  * FINRA OTC Transparency weekly ATS data (api.finra.org): dark-pool share of each stock's dollar
    volume. Published 2-4 weeks late.

Every fetch is incremental into data/cache/flow/ (committed with each run). When a host is blocked
or down, the last cached copy is used and the reading is flagged stale, the way scripts/macro.py does.
Adds `flow.*` metrics, a `flow` section and `series.flow` (charts) to data/latest.json.

Usage: python scripts/flow.py [--snapshot data/latest.json] [--no-refresh] [--no-snapshot]
  --no-snapshot   refresh the cache only (used by .github/workflows/institutional-flow.yml)
"""
from __future__ import annotations

import argparse
import io
import json
import runpy
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache" / "flow"
RESEARCH = ROOT / "research" / "institutional-flow"
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Settings shared with the research code (single source of truth: research/.../code/config.py)
_RCFG = runpy.run_path(str(RESEARCH / "code" / "config.py"))
CFTC_DATASET = _RCFG["CFTC_DATASET"]
CFTC_CONTRACTS = _RCFG["CFTC_CONTRACTS"]
DIX_UNIVERSE = _RCFG["DIX_UNIVERSE"]

CFTC_URL = f"https://publicreporting.cftc.gov/resource/{CFTC_DATASET}.csv"
SHORTVOL_URL = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d:%Y%m%d}.txt"
ATS_URL = "https://api.finra.org/data/group/otcMarket/name/weeklySummary"
CFTC_FIELDS = ["report_date_as_yyyy_mm_dd", "open_interest_all",
               "asset_mgr_positions_long", "asset_mgr_positions_short",
               "lev_money_positions_long", "lev_money_positions_short",
               "dealer_positions_long_all", "dealer_positions_short_all"]
GROUPS = {"am": ("asset_mgr_positions_long", "asset_mgr_positions_short"),
          "lev": ("lev_money_positions_long", "lev_money_positions_short"),
          "dealer": ("dealer_positions_long_all", "dealer_positions_short_all")}
GROUP_EN = {"am": "Asset managers", "lev": "Hedge funds (leveraged)", "dealer": "Dealers"}

SHORTVOL_KEEP_DAYS = 400      # business days kept in the cache (z-scores need 252)
SHORTVOL_BUDGET_S = 75        # time allowed per run for FINRA daily files
ATS_WEEKS = 26                # weeks of ATS history refreshed / backfilled per symbol
# Days a reading may age before it counts as stale (release lag + weekends/holidays)
MAX_AGE = {"cftc": 11, "shortvol": 5, "ats": 35}


# ------------------------------------------------------------------ config
def symbols(cfg: dict) -> list[str]:
    fc = cfg.get("flow") or {}
    syms = ["SPY", "QQQ"] + list(cfg.get("watchlist") or []) + list(fc.get("extra_symbols") or [])
    return list(dict.fromkeys(s.upper() for s in syms))


# ------------------------------------------------------------------ math (same as the research code)
def zscore(s: pd.Series, win: int) -> pd.Series:
    r = s.rolling(win, min_periods=win // 2)
    return (s - r.mean()) / r.std()


def cftc_frame(c: pd.DataFrame) -> pd.DataFrame:
    """Net position as % of open interest, its 52-week z-score and 4-week change (analyze.cftc_frame)."""
    c = c.sort_values("date").set_index("date")
    oi = c["open_interest_all"]
    f = pd.DataFrame(index=c.index)
    for g, (lo, sh) in GROUPS.items():
        f[f"{g}_net"] = (c[lo] - c[sh]) / oi * 100
        f[f"{g}_z"] = zscore(f[f"{g}_net"], 52)
        f[f"{g}_d4"] = f[f"{g}_net"].diff(4)
    return f


def dix_frame(sv: pd.DataFrame, closes: pd.DataFrame | None) -> pd.DataFrame:
    """Dollar-weighted short share of off-exchange volume across DIX_UNIVERSE (analyze.dix_frame).

    `closes`: wide daily closes (columns = Yahoo tickers, BRK-B style). Without prices the ratio
    is share-weighted, which the section reports as a method change."""
    st = sv[sv["symbol"].isin(DIX_UNIVERSE)].copy()
    if closes is not None and len(closes):
        px = closes.rename(columns=lambda c: c.replace("-", ".")).sort_index().ffill()
        px = px.reindex(sorted(set(px.index) | set(st["date"]))).ffill()
        st["price"] = [px.at[d, s] if s in px.columns else np.nan for d, s in zip(st["date"], st["symbol"])]
        st = st.dropna(subset=["price"])
    else:
        st["price"] = 1.0
    g = st.groupby("date")
    dix = (st["short_volume"] * st["price"]).groupby(st["date"]).sum() / \
          (st["total_volume"] * st["price"]).groupby(st["date"]).sum()
    f = pd.DataFrame({"dix": dix * 100, "n": g.size()})
    f["dix_5d"] = f["dix"].rolling(5).mean()
    f["dix_z"] = zscore(f["dix_5d"], 252)
    return f


def short_ratio(sv: pd.DataFrame, sym: str) -> pd.DataFrame:
    s = sv[sv["symbol"] == sym].set_index("date").sort_index()
    r = s["short_volume"] / s["total_volume"] * 100
    out = pd.DataFrame({"ratio": r})
    out["ratio_5d"] = r.rolling(5).mean()
    out["z"] = zscore(out["ratio_5d"], 252)
    return out


def weekly_dollar_volume(bars: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Daily bars -> weekly dollar volume (weeks start Monday, like FINRA's weekStartDate)."""
    out = {}
    for sym, df in bars.items():
        if df is None or df.empty or "Close" not in df or "Volume" not in df:
            continue
        dv = (df["Close"] * df["Volume"]).astype(float)
        dv.index = pd.to_datetime(dv.index).tz_localize(None).normalize()
        out[sym] = dv.resample("W-MON", label="left", closed="left").sum()
    w = pd.DataFrame(out)
    w.index.name = "week"
    return w


def ats_share(ats: pd.DataFrame, wdv: pd.DataFrame) -> pd.DataFrame:
    """Weekly ATS dollar volume / all dollar volume, in % (analyze.ats_frame).

    Dollar volume, not shares: Yahoo split-adjusts share counts, FINRA does not."""
    out = {}
    if wdv is None or wdv.empty:
        return pd.DataFrame()
    for sym in wdv.columns:
        s = ats[ats["symbol"] == sym].set_index("week")["ats_notional"]
        if s.empty:
            continue
        s.index = pd.to_datetime(s.index)
        share = s / wdv[sym].reindex(s.index) * 100
        out[sym] = share.replace([np.inf, -np.inf, 0], np.nan)
    return pd.DataFrame(out).sort_index()


# ------------------------------------------------------------------ cache I/O
def load_cache() -> dict:
    c = {}
    for name in CFTC_CONTRACTS:
        p = CACHE / f"cftc_{name}.csv"
        c[f"cftc_{name}"] = pd.read_csv(p, parse_dates=["date"]) if p.exists() else pd.DataFrame()
    p = CACHE / "shortvol.csv.gz"
    c["shortvol"] = (pd.read_csv(p, parse_dates=["date"]) if p.exists()
                     else pd.DataFrame(columns=["date", "symbol", "short_volume", "total_volume"]))
    p = CACHE / "ats_weekly.csv"
    c["ats"] = (pd.read_csv(p, parse_dates=["week"]) if p.exists()
                else pd.DataFrame(columns=["week", "symbol", "ats_shares", "ats_notional", "ats_trades"]))
    p = CACHE / "shortvol_missing.txt"
    c["missing"] = set(p.read_text().split()) if p.exists() else set()
    return c


def save_cache(c: dict):
    CACHE.mkdir(parents=True, exist_ok=True)
    for name in CFTC_CONTRACTS:
        df = c[f"cftc_{name}"]
        if len(df):
            df.assign(date=df["date"].dt.strftime("%Y-%m-%d")).to_csv(CACHE / f"cftc_{name}.csv", index=False)
    sv = c["shortvol"].copy()
    if len(sv):
        keep_from = pd.Timestamp(date.today()) - pd.offsets.BDay(SHORTVOL_KEEP_DAYS)
        sv = sv[sv["date"] >= keep_from]
        sv["date"] = sv["date"].dt.strftime("%Y-%m-%d")
        for col in ("short_volume", "total_volume"):
            sv[col] = sv[col].round(0).astype("int64")
        sv.to_csv(CACHE / "shortvol.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    a = c["ats"].copy()
    if len(a):
        a["week"] = pd.to_datetime(a["week"]).dt.strftime("%Y-%m-%d")
        a.to_csv(CACHE / "ats_weekly.csv", index=False)
    (CACHE / "shortvol_missing.txt").write_text("\n".join(sorted(c["missing"])))


# ------------------------------------------------------------------ refresh (network)
class Net:
    """requests session that gives up on a host after its first connection failure."""

    def __init__(self, errors: list[str]):
        import threading

        import requests
        self.requests = requests
        self.lock = threading.Lock()
        self.s = requests.Session()   # default python-requests UA (custom UAs get stalled from the cloud env)
        self.dead: set[str] = set()
        self.errors = errors

    def call(self, host: str, method: str, url: str, **kw):
        if host in self.dead:
            return None
        try:
            r = self.s.request(method, url, timeout=kw.pop("timeout", 30), **kw)
        except self.requests.RequestException as e:
            self._down(host, f"unreachable ({type(e).__name__})")
            return None
        # An HTTP status is the server's answer (cdn.finra.org answers 403 for a day with no file, e.g. a
        # holiday); a blocked host shows up as an exception above (proxy CONNECT refused).
        return r

    def _down(self, host: str, why: str):
        with self.lock:
            if host not in self.dead:
                self.dead.add(host)
                self.errors.append(f"flow: {host} {why}; using cached data")


def refresh_cftc(net: Net, c: dict) -> str:
    src = "cache"
    for name, code in CFTC_CONTRACTS.items():
        have = c[f"cftc_{name}"]
        since = (have["date"].max() - pd.Timedelta(days=35)).strftime("%Y-%m-%dT00:00:00") if len(have) else "2006-01-01T00:00:00"
        params = {"$select": ",".join(CFTC_FIELDS), "$order": "report_date_as_yyyy_mm_dd", "$limit": 50000,
                  "$where": f"cftc_contract_market_code='{code}' AND report_date_as_yyyy_mm_dd > '{since}'"}
        r = net.call("publicreporting.cftc.gov", "GET", CFTC_URL, params=params, timeout=40)
        if r is None or r.status_code != 200:
            if r is not None:
                net.errors.append(f"flow: CFTC {name} HTTP {r.status_code}; using cached data")
            continue
        new = pd.read_csv(io.StringIO(r.text))
        if new.empty:
            src = "live"
            continue
        new["date"] = pd.to_datetime(new.pop("report_date_as_yyyy_mm_dd")).dt.tz_localize(None).dt.normalize()
        c[f"cftc_{name}"] = pd.concat([have, new]).drop_duplicates("date", keep="last").sort_values("date")
        src = "live"
    return src


def _shortvol_day(net: Net, d: date, keep: set[str]):
    r = net.call("cdn.finra.org", "GET", SHORTVOL_URL.format(d=d), timeout=30)
    if r is None:
        return d, None
    if r.status_code != 200:
        return d, "missing"
    rows = []
    for line in r.text.splitlines()[1:]:
        p = line.split("|")
        if len(p) >= 5 and p[1] in keep:
            try:
                rows.append((pd.Timestamp(d), p[1], float(p[2]), float(p[4])))
            except ValueError:
                continue
    return d, rows


def refresh_shortvol(net: Net, c: dict, syms: list[str]) -> str:
    """Newest days first; also backfills symbols that were added to the watchlist, within a time budget."""
    keep = set(syms) | set(DIX_UNIVERSE)
    sv = c["shortvol"]
    have = {s: set(g["date"].dt.date) for s, g in sv.groupby("symbol")} if len(sv) else {}
    today = date.today()
    days = [d.date() for d in pd.bdate_range(today - timedelta(days=int(SHORTVOL_KEEP_DAYS * 1.45)), today)][::-1]
    core = have.get("SPY", set())
    todo = [d for d in days if d.isoformat() not in c["missing"]
            and (d not in core or any(d not in have.get(s, set()) for s in syms))]
    if not todo:
        return "live"
    t0, new, got = time.time(), [], 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        for i in range(0, len(todo), 16):
            if time.time() - t0 > SHORTVOL_BUDGET_S or "cdn.finra.org" in net.dead:
                break
            for d, rows in ex.map(lambda d: _shortvol_day(net, d, keep), todo[i:i + 16]):
                if rows == "missing":
                    if d < today - timedelta(days=5):   # holidays; recent days may just be late
                        c["missing"].add(d.isoformat())
                elif rows:
                    new.extend(rows)
                    got += 1
    left = len(todo) - got
    if left > 20 and "cdn.finra.org" not in net.dead:
        net.errors.append(f"flow: FINRA short volume backfill incomplete ({left} days left); continues next run")
    if new:
        df = pd.DataFrame(new, columns=["date", "symbol", "short_volume", "total_volume"])
        c["shortvol"] = pd.concat([sv, df]).drop_duplicates(["date", "symbol"], keep="last").sort_values(["date", "symbol"])
    return "live" if got else "cache"


def _ats_week(net: Net, week: str, syms: list[str]):
    rows = []
    for tier in ("T1", "NMS"):   # FINRA renamed the tier code; try both
        body = {"limit": 1000, "compareFilters": [
            {"compareType": "EQUAL", "fieldName": "weekStartDate", "fieldValue": week},
            {"compareType": "EQUAL", "fieldName": "tierIdentifier", "fieldValue": tier},
            {"compareType": "EQUAL", "fieldName": "summaryTypeCode", "fieldValue": "ATS_W_SMBL"}],
            "domainFilters": [{"fieldName": "issueSymbolIdentifier", "values": syms}]}
        r = net.call("api.finra.org", "POST", ATS_URL, json=body, headers={"Accept": "application/json"}, timeout=40)
        if r is None:
            return rows
        if r.status_code == 200 and r.text.strip():
            for x in r.json():
                rows.append((pd.Timestamp(week), x["issueSymbolIdentifier"], x["totalWeeklyShareQuantity"],
                             x["totalNotionalSum"], x["totalWeeklyTradeCount"]))
        if rows:
            break
    return rows


def refresh_ats(net: Net, c: dict, syms: list[str]) -> str:
    a = c["ats"]
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    weeks = [(monday - timedelta(weeks=k)) for k in range(2, ATS_WEEKS + 2)]
    have = {(pd.Timestamp(w).date(), s) for w, s in zip(a["week"], a["symbol"])} if len(a) else set()
    recent = set(weeks[:4])   # FINRA publishes 2-4 weeks late: always re-pull the newest 4 weeks
    todo = [w for w in weeks if w in recent or any((w, s) not in have for s in syms)]
    rows = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        for rs in ex.map(lambda w: _ats_week(net, w.isoformat(), syms), todo):
            rows.extend(rs)
    if not rows:
        return "cache"
    df = pd.DataFrame(rows, columns=["week", "symbol", "ats_shares", "ats_notional", "ats_trades"])
    keys = set(zip(df["week"], df["symbol"]))
    a = a[[(w, s) not in keys for w, s in zip(pd.to_datetime(a["week"]), a["symbol"])]] if len(a) else a
    c["ats"] = pd.concat([a, df]).sort_values(["week", "symbol"])
    return "live"


WDV_CACHE = CACHE / "weekly_dollar_volume.csv"


def weekly_dv(syms: list[str], ats: pd.DataFrame, errors: list[str], refresh: bool) -> pd.DataFrame:
    """Weekly dollar volume per symbol, the dark-pool share's denominator.

    Cached in data/cache/flow/weekly_dollar_volume.csv. ATS data is weekly and 2-4 weeks late, so Yahoo
    is only asked again when the cache lacks a symbol or the newest published ATS week."""
    have = pd.read_csv(WDV_CACHE, index_col="week", parse_dates=["week"]) if WDV_CACHE.exists() else pd.DataFrame()
    if not refresh or not len(ats):
        return have
    newest = pd.to_datetime(ats["week"]).max()
    need = [s for s in syms if s not in have.columns or newest not in have.index or pd.isna(have.at[newest, s])]
    if not need:
        return have
    try:
        from fetch_market import download
        bars = download(sorted(set(syms)), period="2y", budget_s=90)
    except Exception as e:  # noqa: BLE001
        bars = {}
        errors.append(f"flow: Yahoo bars for dark-pool share failed ({type(e).__name__})")
    new = weekly_dollar_volume(bars)
    if new.empty:
        errors.append("flow: no Yahoo bars for the dark-pool share denominator; using the cached weekly volumes")
        return have
    # drop the current, incomplete week
    new = new[new.index < pd.Timestamp(date.today() - timedelta(days=date.today().weekday()))]
    out = new.combine_first(have) if len(have) else new
    out.round(0).to_csv(WDV_CACHE, index_label="week", date_format="%Y-%m-%d")
    return out


def sp500_closes() -> pd.DataFrame | None:
    p = ROOT / "data" / "cache" / "sp500_close.csv.gz"
    if not p.exists():
        return None
    df = pd.read_csv(p, index_col=0)
    df.index = pd.to_datetime(df.index)
    return df


# ------------------------------------------------------------------ readings
def _r(x, nd=2):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def _age(last, today: date) -> int | None:
    return None if last is None else (today - pd.Timestamp(last).date()).days


def backtest_summary() -> dict:
    """What the user's backtest says each signal is worth (research/institutional-flow/output)."""
    p = RESEARCH / "output" / "dash_backtest.csv"
    if not p.exists():
        return {}
    bt = pd.read_csv(p, keep_default_na=False)  # "None" is a verdict here, not a missing value
    hits = bt[bt["predictive"] != "None"]
    return {
        "tests": int(len(bt)),
        "weak_or_strong": int(len(hits)),
        "strong": int((bt["predictive"] == "Strong").sum()),
        "passing": [{"signal": r.signal, "market": r.market, "horizon": r.horizon, "t": r.t_stat,
                     "effect_per_sd_pct": r.effect_per_sd_pct} for r in hits.itertuples()],
        "source": "research/institutional-flow/output/dash_backtest.csv",
    }


def compute(c: dict, syms: list[str], wdv: pd.DataFrame, closes: pd.DataFrame | None, today: date | None = None):
    today = today or date.today()
    metrics, section, series = {}, {"sources": {}, "cftc": {}, "symbols": []}, {}

    # CFTC futures positioning
    cftc_last = []
    for name in CFTC_CONTRACTS:
        raw = c.get(f"cftc_{name}")
        if raw is None or raw.empty:
            continue
        f = cftc_frame(raw)
        last = f.iloc[-1]
        cftc_last.append(f.index[-1])
        row = {"date": str(f.index[-1].date())}
        for g in GROUPS:
            for k, nd in (("net", 2), ("z", 2), ("d4", 2)):
                v = _r(last[f"{g}_{k}"], nd)
                row[f"{g}_{k}"] = v
                if v is not None:
                    metrics[f"flow.{name}.{g}_{'net_pct' if k == 'net' else k}"] = v
        section["cftc"][name] = row
        h = f.loc[f.index >= f.index[-1] - pd.Timedelta(weeks=156)]
        series[f"cftc_{name}"] = {"d": [str(x.date()) for x in h.index],
                                  **{g: [_r(x) for x in h[f"{g}_net"]] for g in GROUPS},
                                  **{f"{g}_z": [_r(x) for x in h[f"{g}_z"]] for g in GROUPS}}
    if cftc_last:
        last = max(cftc_last)
        age = _age(last, today)
        section["sources"]["cftc"] = {"as_of": str(last.date()), "age_days": age, "stale": age > MAX_AGE["cftc"],
                                      "note": "positions as of Tuesday, released Friday 3:30pm ET"}
        metrics["flow.cftc_age_days"] = age

    # FINRA short volume: DIX-style index + per-symbol short ratio
    sv = c.get("shortvol")
    if sv is not None and len(sv):
        d = dix_frame(sv, closes)
        d = d[d["n"] >= len(DIX_UNIVERSE) * 0.8]   # skip days with too few names
        if len(d):
            metrics["flow.dix_5d_pct"] = _r(d["dix_5d"].iloc[-1], 1)
            metrics["flow.dix_z"] = _r(d["dix_z"].iloc[-1])
            h = d.iloc[-260:]
            series["dix"] = {"d": [str(x.date()) for x in h.index], "dix_5d": [_r(x, 1) for x in h["dix_5d"]],
                             "dix_z": [_r(x) for x in h["dix_z"]]}
            age = _age(d.index[-1], today)
            section["sources"]["shortvol"] = {"as_of": str(d.index[-1].date()), "age_days": age, "stale": age > MAX_AGE["shortvol"],
                                              "weighting": "dollar" if closes is not None else "shares (no prices)",
                                              "note": "off-exchange (TRF) volume only; published the same evening"}
            metrics["flow.shortvol_age_days"] = age
    share = ats_share(c["ats"], wdv) if len(c.get("ats", [])) else pd.DataFrame()
    if len(c.get("ats", [])):
        wk = pd.to_datetime(c["ats"]["week"]).max()
        age = _age(wk, today)
        section["sources"]["ats"] = {"as_of": str(wk.date()), "age_days": age, "stale": age > MAX_AGE["ats"] + 7,
                                     "note": "week starting this date; FINRA publishes 2-4 weeks late",
                                     "share_available": bool(len(share))}
        metrics["flow.ats_age_days"] = age
    for s in syms:
        row = {"symbol": s}
        if sv is not None and len(sv) and (sv["symbol"] == s).any():
            r = short_ratio(sv, s)
            row.update(short_5d=_r(r["ratio_5d"].iloc[-1], 1), short_z=_r(r["z"].iloc[-1]), short_date=str(r.index[-1].date()),
                       short_days=int(r["ratio"].notna().sum()))
            for k, mk in (("short_5d", "short_pct_5d"), ("short_z", "short_z")):
                if row[k] is not None:
                    metrics[f"flow.{s}.{mk}"] = row[k]
        if s in share and share[s].notna().any():
            x = share[s].dropna()
            row.update(ats_share=_r(x.iloc[-1], 1), ats_share_avg=_r(x.mean(), 1), ats_week=str(x.index[-1].date()))
            metrics[f"flow.{s}.ats_share_pct"] = row["ats_share"]
            metrics[f"flow.{s}.ats_share_avg_pct"] = row["ats_share_avg"]
        if len(row) > 1:
            section["symbols"].append(row)
    section["backtest"] = backtest_summary()
    return metrics, section, series


def main():
    import yaml

    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "latest.json"))
    ap.add_argument("--no-refresh", action="store_true")
    ap.add_argument("--no-snapshot", action="store_true", help="refresh data/cache/flow/ only; leave latest.json alone")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8"))
    if (cfg.get("flow") or {}).get("enabled") is False:
        print("== flow: disabled in config/universe.yaml")
        return
    syms = symbols(cfg)
    errors: list[str] = []
    c = load_cache()
    src = {}
    if not a.no_refresh:
        net = Net(errors)
        t0 = time.time()
        src = {"cftc": refresh_cftc(net, c), "shortvol": refresh_shortvol(net, c, syms), "ats": refresh_ats(net, c, syms)}
        save_cache(c)
        print(f"   fetched in {time.time() - t0:.0f}s: " + ", ".join(f"{k} {v}" for k, v in src.items()))
    wdv = weekly_dv(syms, c["ats"], errors, refresh=not a.no_refresh)
    metrics, section, series = compute(c, syms, wdv, sp500_closes())
    for k, v in section["sources"].items():
        v["source"] = src.get(k, "cache")
        if v.get("stale"):
            errors.append(f"flow: {k} data is stale (latest {v['as_of']}, {v['age_days']} days old)")
    section["errors"] = errors
    section["generated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    snap_p = Path(a.snapshot)
    if snap_p.exists() and not a.no_snapshot:
        snap = json.loads(snap_p.read_text(encoding="utf-8"))
        snap.setdefault("metrics", {}).update(metrics)
        snap["flow"] = section
        snap.setdefault("series", {})["flow"] = series
        snap.setdefault("errors", []).extend(errors)
        snap_p.write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    cf = section["cftc"]
    for name, row in cf.items():
        print(f"== flow {name} ({row['date']}): asset managers z {row['am_z']}, hedge funds z {row['lev_z']}, dealers z {row['dealer_z']}")
    if "flow.dix_5d_pct" in metrics:
        print(f"== flow dark-pool short ratio (5d) {metrics['flow.dix_5d_pct']}%, z {metrics.get('flow.dix_z')}")
    print(f"== flow: {len(metrics)} metrics, {len(section['symbols'])} symbols")
    for e in errors:
        print(f"WARNING: {e}")


if __name__ == "__main__":
    main()
