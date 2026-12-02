"""Point-in-time archetypes: run the v0.3 classifier with only data available as of each date.

Monkeypatches the classifier's data layer:
- S.annual_facts → pit.annual (only filings with filed <= as_of)
- S.tenk_signals → historical 10-K text not loaded (unavailable; customer concentration and going concern are unknown)
- M.info → keeps today's quoteType/industry, swaps marketCap for the PIT value and drops holdings/short/analyst data
- M.history → 3-year price slice ending at as_of
Classified once a year on 4/30 (most 10-Ks are filed by then); the label applies to formation dates from that May through the following April.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import pandas as pd

from classifier import data_market as M
from classifier import data_sec as S
from classifier import metrics as MT
from classifier import run as RUN
from . import pit

warnings.filterwarnings("ignore")
OUT = pit.CACHE / "archetypes.json"

_ctx = {"as_of": None, "mcap": None}
_info_orig = M.info
_hist_orig = M.history


def _info(ticker, refresh=False):
    d = dict(_info_orig(ticker))
    d["marketCap"] = _ctx["mcap"]
    for k in ("heldPercentInstitutions", "heldPercentInsiders", "shortPercentOfFloat", "shortRatio",
              "numberOfAnalystOpinions", "floatShares", "trailingAnnualDividendYield"):
        d[k] = None
    return d


def _hist(ticker, period="3y", refresh=False):
    px = pit.prices(ticker)
    end = pd.Timestamp(_ctx["as_of"])
    return px[(px.index <= end) & (px.index > end - pd.Timedelta(days=1100))]


def _patch():
    S.annual_facts = lambda cik, as_of=None, refresh=False: pit.annual(cik, as_of)
    S.tenk_signals = lambda cik, as_of=None, refresh=False: {"available": False}
    M.info = _info
    M.history = _hist
    MT.M.info = _info
    MT.M.history = _hist
    MT.S.annual_facts = S.annual_facts
    MT.S.tenk_signals = S.tenk_signals


def macro_pit(as_of: str) -> pd.DataFrame:
    cols = {}
    for name, sym in M.MACRO.items():
        h = pit.prices(sym)
        if h.empty:
            continue
        h = h[h.index <= pd.Timestamp(as_of)]
        cols[name] = h["Close"].resample("W-FRI").last()
    return pd.DataFrame(cols)


_P = None


def classify(t, as_of):
    """Classify one stock as of a given date (PIT)."""
    global _P
    from . import factors as F
    if _P is None:
        _patch()
        _P = RUN.load_params("calibrated")
    try:
        cik = S.ticker_to_cik(t)
        _ctx["as_of"] = as_of
        _ctx["mcap"] = F.mcap_pit(t, cik, as_of) if cik else None
        m = MT.build(t, as_of, False, macro_pit(as_of))
        c = RUN.classify(m, _P)
        a = c.get("archetype") or {}
        return {"arch": a.get("id"), "why": a.get("why"), "mode": (c.get("mode") or {}).get("id"),
                "overlays": [o.get("id") for o in (c.get("overlays") or [])]}
    except Exception as e:  # noqa: BLE001
        return {"arch": None, "err": str(e)[:200]}


def _one(t):
    return {f"{t}|{y}-04-30": classify(t, f"{y}-04-30") for y in range(2013, 2026)}


def _one_at(args):
    t, as_of = args
    return t, classify(t, as_of)


def classify_many(tickers, as_of, workers: int = 6) -> dict:
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(workers) as ex:
        return dict(ex.map(_one_at, [(t, as_of) for t in tickers], chunksize=4))


def run(workers: int = 6):
    from concurrent.futures import ProcessPoolExecutor
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    U = [t for t, _ in pit.universe() if f"{t}|2025-04-30" not in res]
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(_one, U, chunksize=2)):
            res.update(r)
            if i % 25 == 0:
                print("arch", i, flush=True)
                OUT.write_text(json.dumps(res))
    OUT.write_text(json.dumps(res))
    return res


if __name__ == "__main__":
    run()
