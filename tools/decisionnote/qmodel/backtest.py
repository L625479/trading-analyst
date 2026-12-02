"""Backtest panel: PIT snapshot for each (stock, quarter-end) + forward 6/12-month returns in excess of SPY.

python3 -m qmodel.backtest build   # build the panel (slow; written to .cache/panel.pkl)
python3 -m qmodel.backtest eval    # score v0.1 against the baselines (fast)
"""
from __future__ import annotations

import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from classifier import data_sec as S
from . import factors as F
from . import pit

warnings.filterwarnings("ignore")
PANEL = pit.CACHE / "panel.pkl"
DATES = [d.strftime("%Y-%m-%d") for d in pd.date_range("2014-03-31", "2025-09-30", freq="QE")]


def arch_key(t: str, d: str) -> str:
    ts = pd.Timestamp(d)
    y = ts.year if ts.month >= 5 else ts.year - 1
    return f"{t}|{y}-04-30"


def _fwd(px: pd.Series, d: str, days: int):
    t0 = pd.Timestamp(d)
    t1 = t0 + pd.Timedelta(days=days)
    a = px[px.index <= t0]
    b = px[px.index <= t1]
    if a.empty or b.empty or (t0 - a.index[-1]).days > 7 or b.index[-1] <= a.index[-1] or (t1 - b.index[-1]).days > 7:
        return None
    return float(b.iloc[-1] / a.iloc[-1] - 1)


def _one(args):
    t, arches = args
    rows = []
    try:
        cik = S.ticker_to_cik(t)
        if not cik:
            return rows
        px = pit.prices(t)["Close"]
        spy = pit.prices("SPY")["Close"]
        for d in DATES:
            a = arches.get(arch_key(t, d)) or {}
            if not a.get("arch"):
                continue
            if px.empty or px.index[0] > pd.Timestamp(d) - pd.Timedelta(days=380):
                continue
            try:
                m = F.snapshot(t, cik, d)
            except Exception as e:  # noqa: BLE001
                m = {"ticker": t, "as_of": d, "err": str(e)[:120]}
            m["arch"], m["mode"], m["overlays"] = a["arch"], a.get("mode"), a.get("overlays") or []
            for h, days in (("6m", 182), ("12m", 365)):
                r, rs = _fwd(px, d, days), _fwd(spy, d, days)
                m[f"ret_{h}"] = r
                m[f"xret_{h}"] = (r - rs) if r is not None and rs is not None else None
            rows.append(m)
    except Exception as e:  # noqa: BLE001
        print("ERR", t, e, file=sys.stderr)
    return rows


def build(workers: int = 6):
    arches = json.loads((pit.CACHE / "archetypes.json").read_text())
    U = [t for t, _ in pit.universe()]
    by_t = {t: {k: v for k, v in arches.items() if k.startswith(t + "|")} for t in U}
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(_one, [(t, by_t[t]) for t in U], chunksize=4)):
            rows.extend(r)
            if i % 50 == 0:
                print(i, len(rows), flush=True)
    df = pd.DataFrame(rows)
    # cross-sectional momentum percentile (full universe at each date)
    df["mom_pctl"] = df.groupby("as_of")["mom"].rank(pct=True) * 100
    df.to_pickle(PANEL)
    print("panel", df.shape)
    return df


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        build()
