"""Institutional flow (scripts/flow.py): formulas, cache-only readings, and the page section (offline)."""
import ast
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))

import fixture  # noqa: E402
import flow  # noqa: E402
from knowledge import load_all, select  # noqa: E402
from render_report import render  # noqa: E402


def _cftc(n=120, seed=1):
    rng = np.random.default_rng(seed)
    d = pd.date_range("2024-01-02", periods=n, freq="7D")
    oi = np.full(n, 2_000_000.0)
    return pd.DataFrame({"date": d, "open_interest_all": oi,
                         "asset_mgr_positions_long": 900_000 + rng.normal(0, 30_000, n).cumsum(),
                         "asset_mgr_positions_short": np.full(n, 100_000.0),
                         "lev_money_positions_long": np.full(n, 200_000.0),
                         "lev_money_positions_short": 400_000 + rng.normal(0, 20_000, n),
                         "dealer_positions_long_all": np.full(n, 300_000.0),
                         "dealer_positions_short_all": np.full(n, 700_000.0)})


def _shortvol(days=300, syms=("SPY", "QQQ", "JPM")):
    idx = pd.bdate_range(end="2026-11-27", periods=days)
    rows = []
    for i, d in enumerate(idx):
        for s in dict.fromkeys(list(syms) + flow.DIX_UNIVERSE):
            rows.append((d, s, 40.0 + (i % 7), 100.0))
    return pd.DataFrame(rows, columns=["date", "symbol", "short_volume", "total_volume"])


def test_cftc_formulas():
    c = _cftc()
    f = flow.cftc_frame(c)
    last = c.iloc[-1]
    exp = (last.asset_mgr_positions_long - last.asset_mgr_positions_short) / last.open_interest_all * 100
    assert abs(f["am_net"].iloc[-1] - exp) < 1e-9
    assert abs(f["dealer_net"].iloc[-1] - (-20.0)) < 1e-9
    w = f["am_net"].iloc[-52:]
    assert abs(f["am_z"].iloc[-1] - (w.iloc[-1] - w.mean()) / w.std()) < 1e-9
    assert abs(f["am_d4"].iloc[-1] - (f["am_net"].iloc[-1] - f["am_net"].iloc[-5])) < 1e-9


def test_short_ratio_and_dix():
    sv = _shortvol()
    r = flow.short_ratio(sv, "SPY")
    assert abs(r["ratio"].iloc[-1] - sv[sv.symbol == "SPY"]["short_volume"].iloc[-1]) < 1e-9  # total is 100
    d = flow.dix_frame(sv, None)          # equal prices -> same as share weighting
    assert abs(d["dix"].iloc[-1] - r["ratio"].iloc[-1]) < 1e-9
    assert d["n"].iloc[-1] == len(flow.DIX_UNIVERSE)


def test_ats_share_uses_dollar_volume():
    wdv = pd.DataFrame({"SPY": [1000.0, 2000.0]}, index=pd.to_datetime(["2026-11-02", "2026-11-09"]))
    ats = pd.DataFrame({"week": pd.to_datetime(["2026-11-02", "2026-11-09"]), "symbol": ["SPY", "SPY"],
                        "ats_shares": [1, 1], "ats_notional": [100.0, 500.0], "ats_trades": [1, 1]})
    s = flow.ats_share(ats, wdv)
    assert s["SPY"].round(6).tolist() == [10.0, 25.0]


def test_dix_universe_matches_research_config():
    tree = ast.parse((ROOT / "research" / "institutional-flow" / "code" / "config.py").read_text())
    lists = {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
             for t in n.targets if isinstance(t, ast.Name) and t.id == "DIX_UNIVERSE"}
    assert flow.DIX_UNIVERSE == lists["DIX_UNIVERSE"]


def test_compute_from_cache_flags_stale_and_backtest():
    c = {"cftc_ES": _cftc(), "cftc_NQ": _cftc(seed=2), "shortvol": _shortvol(),
         "ats": pd.DataFrame(columns=["week", "symbol", "ats_shares", "ats_notional", "ats_trades"]), "missing": set()}
    m, sec, ser = flow.compute(c, ["SPY", "QQQ", "JPM"], pd.DataFrame(), None, today=date(2026, 12, 2))
    assert "flow.ES.am_z" in m and "flow.NQ.dealer_net_pct" in m and "flow.SPY.short_pct_5d" in m
    assert "flow.dix_5d_pct" in m
    assert sec["sources"]["cftc"]["stale"] is True          # synthetic CFTC ends in 2026-04
    assert sec["sources"]["shortvol"]["stale"] is False
    bt = sec["backtest"]
    assert bt["tests"] == 58 and bt["strong"] == 0 and 0 < bt["weak_or_strong"] < 10
    assert ser["cftc_ES"]["d"] and len(ser["cftc_ES"]["am"]) == len(ser["cftc_ES"]["d"])
    json.dumps(m)                                            # all metrics serialisable numbers
    assert all(isinstance(v, (int, float)) for v in m.values())


def test_seed_cache_loads():
    c = flow.load_cache()
    assert len(c["cftc_ES"]) > 1000 and len(c["shortvol"]) > 10000
    assert {"date", "symbol", "short_volume", "total_volume"} <= set(c["shortvol"].columns)


def test_page_shows_flow_section():
    snap = fixture.snapshot()
    c = {"cftc_ES": _cftc(), "cftc_NQ": _cftc(seed=2), "shortvol": _shortvol(),
         "ats": pd.DataFrame(columns=["week", "symbol", "ats_shares", "ats_notional", "ats_trades"]), "missing": set()}
    m, sec, ser = flow.compute(c, ["SPY", "JPM"], pd.DataFrame(), None, today=date(2026, 12, 2))
    snap["metrics"].update(m)
    snap["flow"] = sec
    snap.setdefault("series", {})["flow"] = ser
    docs, problems = load_all()
    page = render("# t\n\n> x\n\n## 1. Market state\n- y\n", snap, {"decisions": select(docs, snap), "problems": problems})
    assert "Institutional positioning and dark-pool flow" in page
    assert 'data-chart="flow_ES"' in page and '"flow_dix"' in page
    assert "old copy" in page                                   # stale CFTC is tagged
    # without flow data the section is simply absent
    snap.pop("flow")
    page = render("# t\n\n> x\n", snap, {"decisions": select(docs, snap), "problems": problems})
    assert "Institutional positioning" not in page
