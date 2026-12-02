"""Macro series (rates, inflation, jobs, credit, financial conditions) with fallbacks and freshness flags.

Why FRED failed before (diagnosed 2026-12-02): requests to fred.stlouisfed.org that send a browser
User-Agent (or any custom one) are stalled or reset on the way out of the cloud environment, so every
series timed out. The same URL answers in ~0.3 s with the default python-requests User-Agent. So FRED
is fetched with the library's own User-Agent; never set a browser UA here.

Order tried for each series:
  1. FRED graph CSV (fred.stlouisfed.org/graph/fredgraph.csv, free, no key)
  2. Treasury yields only: the Federal Reserve's H.15 release (federalreserve.gov), which carries the
     same constant-maturity yields as FRED's DGS* series; T10Y2Y / T10Y3M are rebuilt from them
  3. The last good copy saved in data/cache/macro/<id>.csv (committed with each run)
Every series records its source and observation date, and is flagged stale when its latest
observation is older than its release schedule allows (see MAX_AGE_DAYS).
"""
from __future__ import annotations

import io
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "cache" / "macro"

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
# H.15 "Treasury constant maturities, business day" preformatted package (all CMT tenors in one CSV).
# Use lastobs=N: a from= date makes it return an empty body.
H15_CSV = ("https://www.federalreserve.gov/datadownload/Output.aspx?rel=H15"
           "&series=bf17364827e38702b42a58cf8eaa3f78&lastobs={n}&from=&to=&filetype=csv"
           "&label=include&layout=seriescolumn")
H15_COLUMNS = {"DGS1MO": "RIFLGFCM01_N.B", "DGS3MO": "RIFLGFCM03_N.B", "DGS6MO": "RIFLGFCM06_N.B",
               "DGS1": "RIFLGFCY01_N.B", "DGS2": "RIFLGFCY02_N.B", "DGS5": "RIFLGFCY05_N.B",
               "DGS10": "RIFLGFCY10_N.B", "DGS30": "RIFLGFCY30_N.B"}
H15_SPREADS = {"T10Y2Y": ("DGS10", "DGS2"), "T10Y3M": ("DGS10", "DGS3MO")}

# Days between a series' latest observation date and today before it counts as stale. FRED dates a
# monthly value at the 1st of its month and it is released ~2 weeks after the month ends, so October CPI
# (dated 10-01) is still the newest number until mid-December: ~75 days old is normal for monthly data.
MAX_AGE_DAYS = {"daily": 6, "weekly": 14, "monthly": 80, "quarterly": 200}


def frequency(dates: pd.Series) -> str:
    d = pd.to_datetime(dates).sort_values().diff().dt.days.dropna()
    gap = d.tail(20).median() if len(d) else 1
    return "daily" if gap <= 4 else "weekly" if gap <= 10 else "monthly" if gap <= 45 else "quarterly"


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.iloc[:, :2].copy()
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df.dropna().sort_values("date").reset_index(drop=True)


# ---------------------------------------------------------------- sources
class Fred:
    """FRED graph CSV with a short timeout, one retry, and a breaker so a dead FRED costs < 1 minute."""

    def __init__(self, start: str, errors: list[str]):
        self.start, self.errors = start, errors
        self.ok = self.failed = 0

    @property
    def down(self) -> bool:
        return self.failed >= 2 and self.ok == 0

    def get(self, sid: str) -> pd.DataFrame | None:
        if self.down:
            self.errors.append(f"FRED {sid}: skipped, FRED unreachable this run")
            return None
        last = None
        for attempt in range(2):
            try:
                # no headers=: the default python-requests User-Agent is the one that gets through
                r = requests.get(FRED_CSV, params={"id": sid, "cosd": self.start}, timeout=(5, 20))
                r.raise_for_status()
                if not r.text.startswith(("observation_date", "DATE")):
                    raise ValueError("not a FRED CSV (got HTML?)")
                df = _clean(pd.read_csv(io.StringIO(r.text)))
                if df.empty:
                    raise ValueError("no observations")
                self.ok += 1
                return df
            except (requests.RequestException, ValueError, pd.errors.ParserError) as e:
                last = e
                if attempt == 0:
                    time.sleep(2)
        self.failed += 1
        self.errors.append(f"FRED {sid}: {type(last).__name__}: {str(last)[:140]}")
        return None


def fetch_h15(lookback_days: int, errors: list[str]) -> pd.DataFrame | None:
    """Treasury constant-maturity yields from the Fed's H.15 release, columns named like FRED's DGS*."""
    try:
        for attempt in range(3):   # the Fed's server sometimes answers 200 with an empty body; retry
            r = requests.get(H15_CSV.format(n=int(lookback_days * 5 / 7) + 10), timeout=(5, 30))
            r.raise_for_status()
            lines = r.text.splitlines()
            head = next((i for i, ln in enumerate(lines) if ln.startswith('"Time Period"')), None)
            if head is not None:
                break
            time.sleep(2 * (attempt + 1))
        else:
            raise ValueError(f"unexpected H.15 response ({len(r.text)} bytes)")
        df = pd.read_csv(io.StringIO("\n".join(lines[head:])), na_values=["ND", "NC", "NA"])
        df = df.rename(columns={"Time Period": "date", **{v: k for k, v in H15_COLUMNS.items()}})
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"]).set_index("date").sort_index()
        return df[[c for c in H15_COLUMNS if c in df.columns]].apply(pd.to_numeric, errors="coerce")
    except Exception as e:  # noqa: BLE001
        errors.append(f"Fed H.15 fallback: {type(e).__name__}: {str(e)[:140]}")
        return None


def from_h15(h15: pd.DataFrame | None, sid: str) -> pd.DataFrame | None:
    if h15 is None:
        return None
    if sid in h15.columns:
        s = h15[sid]
    elif sid in H15_SPREADS and set(H15_SPREADS[sid]) <= set(h15.columns):
        a, b = H15_SPREADS[sid]
        s = (h15[a] - h15[b]).round(2)
    else:
        return None
    df = _clean(s.dropna().reset_index())
    return df if len(df) else None


def load_cache(sid: str) -> pd.DataFrame | None:
    f = CACHE_DIR / f"{sid}.csv"
    if not f.exists():
        return None
    try:
        df = _clean(pd.read_csv(f))
        return df if len(df) else None
    except Exception:  # noqa: BLE001
        return None


def save_cache(sid: str, df: pd.DataFrame, keep_days: int = 800):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cut = df["date"].max() - pd.Timedelta(days=keep_days)
    out = df[df["date"] >= cut].copy()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    out.to_csv(CACHE_DIR / f"{sid}.csv", index=False)


# ---------------------------------------------------------------- derived numbers
def derived(sid: str, df: pd.DataFrame) -> dict:
    v, m = df["value"], {}
    if sid in ("CPIAUCSL", "CPILFESL") and len(v) >= 13:
        key = "CPI_YOY" if sid == "CPIAUCSL" else "CORE_CPI_YOY"
        m[key] = round(float(v.iloc[-1] / v.iloc[-13] - 1), 4)
    if sid == "UNRATE" and len(v) >= 4:
        m["UNRATE_CHG_3M"] = round(float(v.iloc[-1] - v.iloc[-4]), 2)
        ma3 = v.rolling(3).mean()           # Sahm-style: 3m avg vs min of the prior 12 3m-avgs
        if len(ma3.dropna()) >= 13:
            m["SAHM"] = round(float(ma3.iloc[-1] - ma3.iloc[-13:-1].min()), 2)
    if sid == "ICSA" and len(v) >= 4:
        m["ICSA_4WK"] = round(float(v.iloc[-4:].mean()), 0)
    return m


# ---------------------------------------------------------------- main entry
def fetch_macro(series: dict[str, str], errors: list[str], today: date | None = None,
                lookback_days: int = 800) -> tuple[dict, dict]:
    """Return (macro, metrics).

    macro[sid] = {label, date, value, prev_date, prev, source, freq, age_days, max_age_days, stale}
    metrics    = flat numbers for the report (macro.<sid>, CPI_YOY, SAHM, ...) plus
                 MACRO_STALE_COUNT and MACRO_FALLBACK_COUNT.
    Problems (fallback used, stale, missing) are appended to `errors` so the report can say so.
    """
    today = today or datetime.now().date()
    start = (today - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    fred = Fred(start, errors)
    h15 = None
    h15_tried = False
    out, metrics = {}, {}

    for sid, label in series.items():
        df, source = fred.get(sid), "FRED"
        if df is not None:
            save_cache(sid, df, lookback_days)
        if df is None and (sid in H15_COLUMNS or sid in H15_SPREADS):
            if not h15_tried:
                h15, h15_tried = fetch_h15(lookback_days, errors), True
            df = from_h15(h15, sid)
            source = "Fed H.15" + (" (10y minus 2y)" if sid == "T10Y2Y" else
                                   " (10y minus 3m)" if sid == "T10Y3M" else "")
            if df is not None:
                save_cache(sid, df, lookback_days)
        if df is None:
            df = load_cache(sid)
            source = "cache (last good copy)"
        if df is None:
            errors.append(f"macro {sid} ({label}): no data from any source")
            continue

        last = df.iloc[-1]
        prev = df.iloc[-2] if len(df) >= 2 else last
        freq = frequency(df["date"])
        age = (pd.Timestamp(today) - last["date"]).days
        stale = age > MAX_AGE_DAYS[freq]
        out[sid] = {"label": label, "date": last["date"].strftime("%Y-%m-%d"), "value": float(last["value"]),
                    "prev_date": prev["date"].strftime("%Y-%m-%d"), "prev": float(prev["value"]),
                    "source": source, "freq": freq, "age_days": int(age),
                    "max_age_days": MAX_AGE_DAYS[freq], "stale": bool(stale)}
        metrics[sid] = float(last["value"])
        d = derived(sid, df)
        metrics.update(d)
        out[sid].update({k.lower(): v for k, v in d.items()})
        if source != "FRED":
            errors.append(f"macro {sid}: FRED failed, using {source}, as of {out[sid]['date']}")
        if stale:
            errors.append(f"STALE macro {sid} ({label}): latest observation {out[sid]['date']} is {age} days old "
                          f"(a {freq} series should be ≤ {MAX_AGE_DAYS[freq]}); source {source}")

    metrics["MACRO_STALE_COUNT"] = sum(v["stale"] for v in out.values())
    metrics["MACRO_FALLBACK_COUNT"] = sum(v["source"] != "FRED" for v in out.values())
    return out, metrics
