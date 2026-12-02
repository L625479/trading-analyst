"""Re-run the doc-06 backtest after the share-count unit repair in qmodel/factors.py, from the local cache.

quant/run.sh -m quant.rerun06 before   # 06's evaluation scripts on the existing panel  -> results/rerun06/before_<script>.txt
quant/run.sh -m quant.rerun06 build    # rebuild panel.pkl (the old one is kept as panel_before_mcapfix.pkl)
quant/run.sh -m quant.rerun06 after    # the same scripts on the new panel             -> results/rerun06/after_<script>.txt
quant/run.sh -m quant.rerun06 diff     # what changed in the panel

Types (archetypes.json) are NOT re-classified here: the labels used by docs 06 and 07 stay as they were.
"""
from __future__ import annotations

import contextlib
import io
import json
import runpy
import shutil
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from qmodel import pit
from . import universe as U

warnings.filterwarnings("ignore")
OUT = U.HERE / "results" / "rerun06"
PANEL = pit.CACHE / "panel.pkl"
BEFORE = pit.CACHE / "panel_before_mcapfix.pkl"
SCRIPTS = ["evaluate", "v02c", "v02_final", "events", "cases"]


def _one(args):
    from qmodel import backtest as B
    from qmodel import factors as F
    rows = B._one(args)
    for fn in (pit.raw_facts, pit.prices, pit.raw_close, F.splits, F.filings_full, F._dvol, F._lt_ref):
        try:
            fn.cache_clear()
        except AttributeError:
            pass
    return rows


def build(workers: int = 3):
    if PANEL.exists() and not BEFORE.exists():
        shutil.copy2(PANEL, BEFORE)
    arches = json.loads((pit.CACHE / "archetypes.json").read_text())
    tickers = [t for t, _ in pit.universe()]
    by_t = {t: {k: v for k, v in arches.items() if k.startswith(t + "|")} for t in tickers}
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(_one, [(t, by_t[t]) for t in tickers], chunksize=2)):
            rows.extend(r)
            if i % 50 == 0:
                print(i, len(rows), flush=True)
    df = pd.DataFrame(rows)
    df["mom_pctl"] = df.groupby("as_of")["mom"].rank(pct=True) * 100
    df.to_pickle(PANEL)
    print("panel", df.shape)


def run_scripts(tag: str):
    OUT.mkdir(parents=True, exist_ok=True)
    for s in SCRIPTS:
        buf = io.StringIO()
        sys.argv = [f"qmodel.{s}"]          # the 06 scripts read their own arguments from sys.argv
        try:
            with contextlib.redirect_stdout(buf):
                runpy.run_module(f"qmodel.{s}", run_name="__main__")
            status = "ok"
        except BaseException as e:  # noqa: BLE001
            status = f"ERROR {type(e).__name__}: {e}"
        (OUT / f"{tag}_{s}.txt").write_text(buf.getvalue())
        print(s, status, len(buf.getvalue()), "chars")


def diff():
    a, b = pd.read_pickle(BEFORE), pd.read_pickle(PANEL)
    print("rows before / after:", len(a), len(b))
    j = a.merge(b, on=["ticker", "as_of"], suffixes=("_a", "_b"))
    print("matched rows:", len(j))
    rows = []
    for c in ("mcap", "ep", "fcf_yield", "div_yield", "evs", "ev_norm_ebit", "sh_chg", "pb", "altman", "g", "mom", "ear", "roic_5y_xgw", "accruals", "nd_ebitda"):
        if c + "_a" not in j:
            continue
        x, y = pd.to_numeric(j[c + "_a"], errors="coerce"), pd.to_numeric(j[c + "_b"], errors="coerce")
        both = x.notna() & y.notna()
        ch = both & ((x - y).abs() > 1e-9 * (x.abs() + y.abs() + 1e-12))
        rows.append({"field": c, "changed": int(ch.sum()), "became_missing": int((x.notna() & y.isna()).sum()),
                     "became_available": int((x.isna() & y.notna()).sum()), "rows": len(j)})
    t = pd.DataFrame(rows).set_index("field")
    t["share_touched_%"] = ((t["changed"] + t["became_missing"] + t["became_available"]) / t["rows"] * 100).round(2)
    print(t.to_string())
    OUT.mkdir(parents=True, exist_ok=True)
    t.to_csv(OUT / "panel_diff.csv")
    x, y = pd.to_numeric(j["mcap_a"], errors="coerce"), pd.to_numeric(j["mcap_b"], errors="coerce")
    ch = j[(x.notna() & y.notna() & ((x / y - 1).abs() > 1e-6)) | (x.notna() & y.isna())]
    print("tickers with a market-cap change:", ch["ticker"].nunique(), "| stock-quarters:", len(ch))
    print(ch.groupby("ticker").size().sort_values(ascending=False).to_string())


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "diff"
    if cmd == "build":
        build()
    elif cmd in ("before", "after"):
        run_scripts(cmd)
    else:
        diff()
