"""Synthetic (fake) snapshot for offline tests and the demo page. Not market data."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fetch_market import flatten  # noqa: E402
from indicators import breadth, breadth_volume, movers, technicals  # noqa: E402

SECTORS = {"XLK": "資訊科技", "XLF": "金融", "XLE": "能源", "XLV": "醫療保健", "XLU": "公用事業"}


def bars(seed, start=100.0, drift=0.0004, vol=0.012, n=520, volume=True):
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, vol, n)
    close = start * np.exp(np.cumsum(r))
    idx = pd.bdate_range(end="2026-11-27", periods=n)
    hi = close * (1 + np.abs(rng.normal(0, vol / 2, n)))
    lo = close * (1 - np.abs(rng.normal(0, vol / 2, n)))
    op = np.r_[close[0], close[:-1]]
    return pd.DataFrame({"Open": op, "High": np.maximum(hi, np.maximum(op, close)),
                         "Low": np.minimum(lo, np.minimum(op, close)), "Close": close,
                         "Volume": rng.integers(1e6, 5e6, n).astype(float) if volume else 0.0}, index=idx)


def snapshot(vix=16.0):
    tech = {"SPY": technicals(bars(1, 500)), "QQQ": technicals(bars(2, 420)), "ES": technicals(bars(1, 5020)),
            "VIX": technicals(bars(3, vix, 0, 0.0001, volume=False)), "TNX": technicals(bars(4, 42, 0, 0.002, volume=False)),
            "DXY": technicals(bars(5, 104, 0, 0.003, volume=False)), "RSP": technicals(bars(6, 170)), "IWM": technicals(bars(7, 210))}
    for i, s in enumerate(SECTORS):
        tech[s] = technicals(bars(10 + i, 80, 0.0002 * (i - 2)))
    tech["JPM"] = technicals(bars(30, 230))
    members = {f"S{i}": bars(100 + i, 50) for i in range(60)}
    closes = pd.DataFrame({s: b["Close"] for s, b in members.items()})
    volumes = pd.DataFrame({s: b["Volume"] for s, b in members.items()})
    br = {"summary": {**breadth(closes), **breadth_volume(closes, volumes)}, "movers": movers(closes, 3), "by_sector": {}}
    fundamentals = {"JPM": {"name": "JPMorgan (示範)", "pe_fwd": 13.2, "pe_ttm": 14.1, "rev_growth_yoy": 0.06,
                            "roe": 0.17, "next_earnings": "2027-01-14"}}
    macro_metrics = {"DGS10": 4.2, "T10Y2Y": 0.35, "CPI_YOY": 0.027, "UNRATE": 4.3, "BAMLH0A0HYM2": 3.1}
    return {
        "generated_at_utc": "2026-11-30T11:00:00+00:00", "generated_at_taipei": "2026-11-30 19:00",
        "generated_at_et": "2026-11-30 06:00", "session": "pre-open",
        "universe": {"market": ["SPY", "QQQ", "ES", "VIX", "TNX", "DXY", "RSP", "IWM"], "sectors": SECTORS,
                     "watchlist": ["JPM"]},
        "metrics": flatten(tech, fundamentals, macro_metrics, br),
        "technicals": tech, "fundamentals": fundamentals, "macro": {}, "breadth": br,
        "filings": {}, "news": {"market": [], "tickers": {}}, "errors": [],
    }
