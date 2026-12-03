"""Long histories behind the report page's clickable tiles (click a tile -> its trend chart).

Writes data/history.json, which render_report.py embeds in the page. It is for drawing only:
the report never cites numbers from here (citations come from data/latest.json "metrics").

Each series is kept compact so the page stays small:
  - the newest year at its own frequency (daily stays daily),
  - one to five years back: the last observation of each week,
  - older than five years (back to START): the last observation of each month,
  - and never more than MAX_POINTS points (the oldest part is thinned further if needed).

Sources, all free: Yahoo Finance (prices, VIX, yields), FRED graph CSV (macro, NBER recessions),
the committed S&P 500 closes cache (breadth) and this repo's research files (AFV valuation,
exposure backtest). A saved copy of every series lives in data/cache/history/<key>.csv, so:
  - a run only re-downloads the last two years (REFRESH_DAYS) once a copy exists;
  - when a source fails, the chart uses the saved copy and says so ("stale");
  - series whose source keeps only a short window (FRED's ICE BofA spreads: 3 years;
    breadth: about 14 months) grow longer run by run instead of resetting.

Usage: python scripts/history.py            (run.sh calls it after fetch_market.py)
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache" / "history"
OUT = ROOT / "data" / "history.json"

START = "1990-01-01"
DAILY_DAYS = 366
WEEKLY_DAYS = 5 * 366
MAX_POINTS = 850
REFRESH_DAYS = 730
EPOCH = date(1970, 1, 1)

# NBER US recessions (peak month -> trough month); used when FRED's USREC can't be fetched.
RECESSIONS = [("1990-07-01", "1991-03-31"), ("2001-03-01", "2001-11-30"), ("2007-12-01", "2009-06-30"),
              ("2020-02-01", "2020-04-30")]

# fmt: how the page prints a value (num, int, yld = "4.93%", pp = "0.19", pct0/pct1 = fraction as %, z = "+0.12")
# chg: how the page prints a change over the selected range
#      bp = basis points, pp = percentage points of a fraction, pct = relative %, pt = plain difference
# nd:  decimals stored (negative rounds to tens, thousands, ...)
YAHOO = [  # key, Yahoo symbol, label, fmt, chg, nd
    ("SPY", "SPY", "S&P 500 ETF (SPY)", "num", "pct", 2),
    ("QQQ", "QQQ", "Nasdaq 100 ETF (QQQ)", "num", "pct", 2),
    ("ES", "ES=F", "S&P 500 futures (front month)", "num", "pct", 0),
    ("VIX", "^VIX", "VIX (30-day implied volatility)", "num", "pt", 2),
    ("VIX3M", "^VIX3M", "VIX3M (3-month implied volatility)", "num", "pt", 2),
    ("TNX", "^TNX", "10-year Treasury yield (Yahoo)", "yld", "bp", 2),
    ("DXY", "DX-Y.NYB", "US dollar index", "num", "pct", 2),
    ("OIL", "CL=F", "WTI crude oil (front month)", "num", "pct", 2),
]
# derived from a Yahoo series: key, Yahoo symbol, label, fmt, chg, nd, transform
DERIVED = [("trend", "^GSPC", "S&P 500 index vs its 200-day average", "pct1", "pp", 4, "dist200")]

FRED = {  # FRED id -> (label, fmt, chg, nd, transform)
    "DGS10": ("10-year Treasury", "yld", "bp", 2, None),
    "DGS2": ("2-year Treasury", "yld", "bp", 2, None),
    "DGS3MO": ("3-month bill", "yld", "bp", 2, None),
    "T10Y2Y": ("10y minus 2y", "pp", "bp", 2, None),
    "T10Y3M": ("10y minus 3m", "pp", "bp", 2, None),
    "DFF": ("Fed funds rate", "yld", "bp", 2, None),
    "CPIAUCSL": ("CPI inflation, y/y", "pct1", "pp", 4, "yoy"),
    "CPILFESL": ("Core CPI inflation, y/y", "pct1", "pp", 4, "yoy"),
    "UNRATE": ("Unemployment rate", "yld", "pt", 1, None),
    "ICSA": ("Initial jobless claims", "int", "pct", -3, None),   # stored in thousands
    "BAMLH0A0HYM2": ("High-yield spread", "yld", "bp", 2, None),
    "BAMLC0A0CM": ("Investment-grade spread", "yld", "bp", 2, None),
    "NFCI": ("Financial conditions (NFCI)", "num", "pt", 3, None),
}
NOTES = {
    "BAMLH0A0HYM2": "FRED publishes only the last three years of ICE BofA spreads; the saved copy grows from here.",
    "BAMLC0A0CM": "FRED publishes only the last three years of ICE BofA spreads; the saved copy grows from here.",
    "breadth": "Built from the S&P 500 closes cache (about 14 months); the saved copy grows by one day each run.",
    "NFCI": "Above zero = tighter than average financial conditions.",
    "AFV": "Monthly AFV score from the valuation research; below zero = more expensive than the 30-year norm.",
    "exposure": "Month-end backtest of the core-exposure rule (research), not a live record.",
    "trend": "Daily ^GSPC close against its own 200-day average.",
}
# extra lines drawn with a series: key -> [(other key, legend name)]
OVERLAY = {"VIX": [("VIX3M", "VIX3M")], "breadth": [("breadth50", "Above 50-day")]}
# dashed reference lines: key -> [[value, label], ...]
REFS = {"VIX": [[20, "20"], [30, "30"]], "breadth": [[0.5, "50%"]], "trend": [[0, "200-day"]], "AFV": [[0, "30-year norm"]],
        "macro.T10Y2Y": [[0, "inverted below"]], "macro.T10Y3M": [[0, "inverted below"]], "macro.NFCI": [[0, "average"]]}
STEP = {"exposure"}   # drawn as steps (a level that holds until the next change)


# ---------------------------------------------------------------- pure helpers (unit-tested)
def clean(s: pd.Series) -> pd.Series:
    """Float series on a sorted, de-duplicated date index with no NaN/inf."""
    if s is None or len(s) == 0:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    s = pd.to_numeric(pd.Series(s), errors="coerce")
    s.index = pd.to_datetime(s.index)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s[s.map(lambda x: x is not None and math.isfinite(x))].astype(float)


def transform(s: pd.Series, how: str | None) -> pd.Series:
    s = clean(s)
    if how == "yoy":    # monthly index level -> change over the same month a year earlier
        m = s.groupby(s.index.to_period("M")).last()
        y = m / m.shift(12) - 1
        y.index = y.index.to_timestamp()
        return clean(y)
    if how == "dist200":
        return clean(s / s.rolling(200, min_periods=200).mean() - 1)
    return s


def merge(cached: pd.Series | None, new: pd.Series | None) -> pd.Series:
    """New observations replace the saved copy from the first new date on; older saved points stay."""
    cached, new = clean(cached), clean(new)
    if new.empty:
        return cached
    if cached.empty:
        return new
    return clean(pd.concat([cached[cached.index < new.index[0]], new]))


def downsample(s: pd.Series, max_points: int = MAX_POINTS) -> pd.Series:
    """Native frequency for the newest year, one point a week to five years, one a month before; <= max_points.

    Each weekly or monthly point is the observation in that period farthest from the point kept just
    before it, not simply the period's last value, so spikes (VIX 80 in November 2008, 6 million jobless
    claims in April 2020) stay on the chart. Re-running on its own output changes nothing."""
    s = clean(s)
    if s.empty:
        return s
    end = s.index[-1]
    recent = s[s.index > end - pd.Timedelta(days=DAILY_DAYS)]
    mid = s[(s.index <= end - pd.Timedelta(days=DAILY_DAYS)) & (s.index > end - pd.Timedelta(days=WEEKLY_DAYS))]
    old = s[s.index <= end - pd.Timedelta(days=WEEKLY_DAYS)]

    kept_i, kept_v = [], []
    prev = None
    for part, rule in ((old, "M"), (mid, "W")):
        if part.empty:
            continue
        for _, g in part.groupby(part.index.to_period(rule), sort=True):
            if prev is None:
                ts, v = g.index[-1], g.iloc[-1]
            else:
                dev = (g - prev).abs()
                j = int(dev.values.argmax()) if dev.max() > abs(g.iloc[-1] - prev) else len(g) - 1
                ts, v = g.index[j], g.iloc[j]
            kept_i.append(ts)
            kept_v.append(v)
            prev = v
    out = clean(pd.concat([pd.Series(kept_v, index=pd.DatetimeIndex(kept_i), dtype=float), recent]))
    if len(out) > max_points:      # thin the oldest part evenly, keep the newest points as they are
        keep_new = min(len(out), max_points * 2 // 3)
        head, tail = out.iloc[:-keep_new], out.iloc[-keep_new:]
        room = max_points - keep_new
        if room <= 0 or head.empty:
            out = tail.iloc[-max_points:]
        else:
            step = math.ceil(len(head) / room)
            out = pd.concat([head.iloc[::-1].iloc[::step].iloc[::-1], tail])
    return out


def encode(s: pd.Series, nd: int) -> dict:
    """Compact JSON: {"t0": day number (since 1970-01-01) of the first point, "dt": gaps in days,
    "v": first value then changes, all as integers x 10^nd, "nd": nd}. Small integers keep the page small."""
    s = clean(s)
    days = [(ts.date() - EPOCH).days for ts in s.index]
    scale = 10 ** nd
    ints = [int(round(x * scale)) for x in s.values]
    return {"t0": days[0] if days else 0, "dt": [b - a for a, b in zip(days, days[1:])],
            "v": ints[:1] + [b - a for a, b in zip(ints, ints[1:])], "nd": nd}


def decode(e: dict) -> pd.Series:
    """Inverse of encode (tests and debugging)."""
    days, vals, t, x = [], [], e["t0"], 0
    for i, dv in enumerate(e["v"]):
        if i:
            t += e["dt"][i - 1]
        x += dv
        days.append(t)
        vals.append(x / 10 ** e["nd"])
    idx = pd.to_datetime([pd.Timestamp(EPOCH) + pd.Timedelta(days=d) for d in days])
    return pd.Series(vals, index=idx, dtype=float)


def recession_periods(usrec: pd.Series) -> list[list[str]]:
    """FRED USREC (monthly 1/0) -> [[first day of first month, last day of last month], ...]."""
    s = clean(usrec)
    out, start, prev = [], None, None
    for ts, v in s.items():
        if v >= 0.5 and start is None:
            start = ts
        if v < 0.5 and start is not None:
            out.append([start.strftime("%Y-%m-%d"), (prev + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")])
            start = None
        prev = ts
    if start is not None:
        out.append([start.strftime("%Y-%m-%d"), (prev + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")])
    return out


def breadth_share(closes: pd.DataFrame, n: int) -> pd.Series:
    closes = closes.dropna(axis=1, how="all").sort_index()
    last = closes.ffill()
    sma = closes.rolling(n, min_periods=n).mean()
    valid = sma.notna() & last.notna()
    share = (last > sma).where(valid).sum(axis=1) / valid.sum(axis=1).replace(0, float("nan"))
    return clean(share)


# ---------------------------------------------------------------- saved copies
def load_cache(key: str, cache_dir: Path = CACHE) -> pd.Series | None:
    f = cache_dir / f"{key}.csv"
    if not f.exists():
        return None
    try:
        df = pd.read_csv(f)
        return clean(pd.Series(df["value"].values, index=pd.to_datetime(df["date"])))
    except Exception:  # noqa: BLE001
        return None


def save_cache(key: str, s: pd.Series, nd: int, cache_dir: Path = CACHE):
    cache_dir.mkdir(parents=True, exist_ok=True)
    s = clean(s)
    pd.DataFrame({"date": s.index.strftime("%Y-%m-%d"), "value": s.round(max(nd, 2)).values}).to_csv(
        cache_dir / f"{key}.csv", index=False)


def _csv_series(paths: list[Path], date_keys: tuple, value_key: str, since: str = START) -> tuple[pd.Series | None, Path | None]:
    for p in paths:
        if not p.exists():
            continue
        try:
            with p.open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            if not rows:
                continue
            dk = next((k for k in date_keys if k in rows[0]), next(iter(rows[0])))
            pts = {}
            for r in rows:
                try:
                    pts[pd.Timestamp(r[dk][:10] if len(r[dk]) > 7 else r[dk][:7] + "-01")] = float(r[value_key])
                except (KeyError, TypeError, ValueError):
                    continue
            s = clean(pd.Series(pts))
            s = s[s.index >= since]
            if len(s):
                return s, p
        except Exception:  # noqa: BLE001
            continue
    return None, None


# ---------------------------------------------------------------- build
class Builder:
    """Collects series. Fetchers are injected so tests run offline:
       yahoo(symbols, full: bool) -> {symbol: Series of closes}
       fred(series_id, start: str) -> Series or None
    """

    def __init__(self, yahoo, fred, root: Path = ROOT, cache_dir: Path | None = None, today: date | None = None):
        self.yahoo, self.fred, self.root = yahoo, fred, root
        self.cache_dir = cache_dir or root / "data" / "cache" / "history"
        self.today = today or datetime.now(timezone.utc).date()
        self.series: dict = {}
        self.errors: list[str] = []

    def _start(self, cached: pd.Series | None) -> str:
        if cached is None or cached.empty:
            return START
        return max(pd.Timestamp(START), cached.index[-1] - pd.Timedelta(days=REFRESH_DAYS)).strftime("%Y-%m-%d")

    def put(self, key: str, label: str, fmt: str, chg: str, nd: int, new: pd.Series | None, source: str,
            cache: bool = True, fetch_failed: bool = False):
        cached = load_cache(key, self.cache_dir) if cache else None
        s = merge(cached, new)
        s = s[s.index >= START]
        if s.empty:
            self.errors.append(f"history {key}: no data from {source} and no saved copy")
            return
        s = downsample(s)
        if cache and new is not None and not clean(new).empty:
            save_cache(key, s, nd, self.cache_dir)
        stale = bool(fetch_failed or new is None or clean(new).empty)
        if stale and cache:
            self.errors.append(f"history {key}: {source} failed, chart uses the saved copy to {s.index[-1].date()}")
        e = encode(s, nd)
        e.update(label=label, fmt=fmt, chg=chg, src=source, stale=stale and cache,
                 first=s.index[0].strftime("%Y-%m-%d"), last=s.index[-1].strftime("%Y-%m-%d"))
        if key in NOTES or key.split(".")[-1] in NOTES:
            e["note"] = NOTES.get(key) or NOTES[key.split(".")[-1]]
        if key in REFS:
            e["refs"] = REFS[key]
        if key in STEP:
            e["step"] = True
        self.series[key] = e

    def build_yahoo(self):
        specs = [(k, sym, lab, fmt, chg, nd, None) for k, sym, lab, fmt, chg, nd in YAHOO] + DERIVED
        cached = {k: load_cache(k, self.cache_dir) for k, *_ in specs}
        full = sorted({sym for k, sym, *_ in specs if cached[k] is None or cached[k].empty})
        part = sorted({sym for k, sym, *_ in specs} - set(full))
        got = {}
        for syms, is_full in ((full, True), (part, False)):
            if not syms:
                continue
            try:
                got.update(self.yahoo(syms, is_full) or {})
            except Exception as e:  # noqa: BLE001
                self.errors.append(f"history Yahoo ({len(syms)} symbols): {type(e).__name__}: {str(e)[:140]}")
        for k, sym, lab, fmt, chg, nd, how in specs:
            raw = got.get(sym)
            new = transform(raw, how) if raw is not None else None
            if new is not None and how is None and k == "TNX":   # ^TNX used to be quoted x10
                new = new.where(new < 20, new / 10)
            self.put(k, lab, fmt, chg, nd, new, f"Yahoo {sym}" + (" (vs 200-day)" if how == "dist200" else ""))

    def build_fred(self, ids: list[str]):
        for sid in ids:
            label, fmt, chg, nd, how = FRED.get(sid, (sid, "num", "pt", 3, None))
            key = f"macro.{sid}"
            cached = load_cache(key, self.cache_dir)
            start = self._start(cached)
            if how == "yoy":   # a year of warm-up for the y/y change
                start = (pd.Timestamp(start) - pd.Timedelta(days=400)).strftime("%Y-%m-%d")
            try:
                raw = self.fred(sid, start)
            except Exception as e:  # noqa: BLE001
                self.errors.append(f"history FRED {sid}: {type(e).__name__}: {str(e)[:140]}")
                raw = None
            new = transform(raw, how) if raw is not None else None
            self.put(key, label, fmt, chg, nd, new, f"FRED {sid}" + (" (y/y)" if how == "yoy" else ""))

    def build_breadth(self, closes_path: Path):
        closes = None
        if closes_path.exists():
            try:
                closes = pd.read_csv(closes_path, index_col=0, parse_dates=True)
            except Exception as e:  # noqa: BLE001
                self.errors.append(f"history breadth: closes cache unreadable ({type(e).__name__})")
        for key, n, lab in (("breadth", 200, "S&P 500 members above their 200-day average"),
                            ("breadth50", 50, "S&P 500 members above their 50-day average")):
            new = breadth_share(closes, n) if closes is not None and len(closes) else None
            self.put(key, lab, "pct0", "pp", 3, new, "S&P 500 closes cache")

    def build_files(self):
        r = self.root
        s, p = _csv_series([r / "data" / "cache" / "regime" / "afv_monthly.csv",
                            r / "research" / "valuation" / "output" / "afv_monthly.csv",
                            r / "research" / "exposure-regime" / "data" / "afv_monthly.csv"], ("month", "date"), "z")
        if s is not None:
            self.put("AFV", "Valuation (AFV z-score)", "z", "pt", 2, s, str(p.relative_to(r)), cache=False)
        s, p = _csv_series([r / "research" / "exposure-regime" / "output" / "exposure_history.csv"], ("date",), "exposure")
        if s is not None:
            self.put("exposure", "Total stock exposure cap (core-exposure)", "pct0", "pp", 2, s,
                     str(p.relative_to(r)), cache=False)

    def recessions(self) -> list[list[str]]:
        key = "USREC"
        cached = load_cache(key, self.cache_dir)
        try:
            raw = self.fred(key, START)
        except Exception:  # noqa: BLE001
            raw = None
        s = merge(cached, raw)
        if raw is not None and not clean(raw).empty:
            save_cache(key, s, 0, self.cache_dir)
        per = recession_periods(s) if not s.empty else []
        return per or [list(x) for x in RECESSIONS]

    def result(self, recessions: list) -> dict:
        return {"generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "start": START,
                "recessions": recessions, "overlay": OVERLAY, "series": self.series, "errors": self.errors}


# ---------------------------------------------------------------- live fetchers
def yahoo_closes(symbols: list[str], full: bool) -> dict[str, pd.Series]:
    import yfinance as yf
    out = {}
    for attempt in range(3):
        try:
            raw = yf.download(symbols, period="max" if full else "2y", interval="1d", auto_adjust=True,
                              group_by="ticker", progress=False, threads=4, timeout=30)
        except Exception:  # noqa: BLE001
            raw = None
        if raw is not None and not raw.empty:
            break
        import time
        time.sleep(8 * (attempt + 1))
    else:
        return out
    for s in symbols:
        try:
            df = raw[s] if isinstance(raw.columns, pd.MultiIndex) else raw
            c = df["Close"].dropna()
            c.index = [pd.Timestamp(x).tz_localize(None) if getattr(x, "tzinfo", None) else pd.Timestamp(x) for x in c.index]
            c = c[c > 0]
            if len(c):
                out[s] = c[c.index >= START]
        except KeyError:
            pass
    return out


def fred_series(errors: list[str]):
    from macro import Fred
    f = Fred(START, errors)

    def get(sid: str, start: str):
        f.start = start
        df = f.get(sid)
        return None if df is None else pd.Series(df["value"].values, index=df["date"])
    return get


def main():
    cfg = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8"))
    errs: list[str] = []
    b = Builder(yahoo_closes, fred_series(errs))
    b.build_yahoo()
    ids = list(cfg.get("fred", {}))
    b.build_fred(ids)
    b.build_breadth(ROOT / "data" / "cache" / "sp500_close.csv.gz")
    b.build_files()
    rec = b.recessions()
    b.errors.extend(e for e in errs if "skipped" not in e)
    res = b.result(rec)
    body = json.dumps(res, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(body, encoding="utf-8")
    pts = sum(len(v["v"]) for v in res["series"].values())
    print(f"== wrote {OUT.relative_to(ROOT)}: {len(res['series'])} series, {pts} points, {len(body) / 1024:.0f} KB, "
          f"{len(res['errors'])} problems")
    for e in res["errors"]:
        print(f"WARNING: {e}")


if __name__ == "__main__":
    main()
