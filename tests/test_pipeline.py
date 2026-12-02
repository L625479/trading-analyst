import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fixture  # noqa: E402
from check_report import check, value_matches  # noqa: E402
from indicators import rsi, technicals  # noqa: E402
from knowledge import Doc, Unknown, evaluate, load_all, parse, select  # noqa: E402
from render_report import render  # noqa: E402


# ---------------- indicators
def test_rsi_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert rsi(up).iloc[-1] == 100
    down = pd.Series(np.arange(60, 1, -1, dtype=float))
    assert rsi(down).iloc[-1] < 1


def test_technicals_basic():
    t = technicals(fixture.bars(1, 100))
    assert t["sma200"] > 0 and 0 <= t["rsi14"] <= 100
    assert t["dd_52w"] <= 0 and t["from_low_52w"] >= 0
    assert abs(t["dist_sma200"] - (t["close"] / t["sma200"] - 1)) < 1e-3


# ---------------- triggers
M = {"VIX.close": 32.0, "SPY.dd_52w": -0.08, "breadth.pct_above_200d": 0.4}


def test_trigger_true_false():
    assert evaluate("VIX.close > 30", M)[0]
    assert not evaluate("VIX.close > 30 and SPY.dd_52w < -0.15", M)[0]
    assert evaluate("VIX.close > 30 or SPY.dd_52w < -0.15", M)[0]
    assert evaluate("not breadth.pct_above_200d > 0.5", M)[0]
    assert evaluate("20 < VIX.close < 40", M)[0]
    assert evaluate("VIX.close * 2 > 60", M) == (True, {"VIX.close": 32.0})


def test_trigger_missing_and_unsafe():
    with pytest.raises(Unknown):
        evaluate("FOO.close > 1", M)
    with pytest.raises((ValueError, SyntaxError)):
        evaluate("__import__('os').system('ls')", M)


# ---------------- selection
def doc(**meta):
    d = Doc(Path(__file__), meta, "### R1 x\n### R2 y\n")
    d.rules = {"R1": "x", "R2": "y"}
    return d


def test_select_tiers():
    snap = {"metrics": M, "universe": {"watchlist": ["NVDA"], "sectors": {"XLK": ""}}}
    docs = [doc(id="c", tier="core", status="active"),
            doc(id="s1", tier="situational", status="active", trigger="VIX.close > 30"),
            doc(id="s2", tier="situational", status="active", trigger="VIX.close > 40"),
            doc(id="s3", tier="situational", status="draft", trigger="VIX.close > 1"),
            doc(id="s4", tier="situational", status="active", trigger="MISSING.x > 1"),
            doc(id="o1", tier="one-off", status="active", applies_to={"tickers": ["NVDA"]}, expires="2030-01-01"),
            doc(id="o2", tier="one-off", status="active", applies_to={"tickers": ["NVDA"]}, expires="2020-01-01"),
            doc(id="o3", tier="one-off", status="active", applies_to={"tickers": ["AAPL"]})]
    r = {x["id"]: x for x in select(docs, snap, today=date(2026, 11, 30))}
    assert r["c"]["use"]
    assert r["s1"]["use"] and not r["s2"]["load"] and not r["s3"]["load"] and not r["s4"]["load"]
    assert "缺少數據" in r["s4"]["reason"]
    assert r["o1"]["use"]
    assert r["o2"]["load"] and not r["o2"]["use"]
    assert not r["o3"]["load"]


def test_repo_knowledge_parses():
    docs, problems = load_all()
    assert not problems, problems
    core = [d for d in docs if d.id == "core-constitution"][0]
    assert {"R1", "R6"} <= set(core.rules)


# ---------------- citations
def _selection(snap):
    docs, problems = load_all()
    return {"decisions": select(docs, snap), "problems": problems}


def test_check_report_good_and_bad():
    snap = fixture.snapshot()
    sel = _selection(snap)
    c = snap["metrics"]["SPY.close"]
    good = f"- 立場：中性〔R:core-constitution#R1〕〔D:SPY.close={c}〕\n- 支撐 {c}〔D:SPY.close={c}〕"
    errors, warnings = check(good, snap, sel)
    assert errors == [] and warnings == []
    bad = ("- 立場：偏多〔R:core-constitution#R9〕〔D:SPY.close=1〕\n"
           "- 〔R:sit-panic-buy#R1〕〔D:NOPE.x=1〕\n- 支撐 500")
    errors, warnings = check(bad, snap, sel)
    text = "\n".join(errors)
    assert "沒有規則 R9" in text and "寫 1" in text and "沒有載入" in text and "不在這次的快照" in text
    assert any("沒有引用數據" in w for w in warnings)


def test_value_matches_percent():
    assert value_matches("2.13%", 0.0213)
    assert value_matches("0.0213", 0.0213)
    assert value_matches("601.2", 601.23)
    assert not value_matches("610", 601.23)


def test_render():
    snap = fixture.snapshot()
    sel = _selection(snap)
    page = render("# 標題\n\n> 結論〔R:core-constitution#R1〕\n\n## 一、市場\n- x〔D:SPY.close=1〕", snap, sel)
    assert "<h1>標題</h1>" in page and 'class="c r"' in page and "XLK" in page


def test_technicals_survive_zero_high_low():
    # Yahoo sent ^VIX 2026-11-30 with High = Low = 0; that used to divide by zero.
    df = fixture.bars(3, 16, 0, 0.01)
    df.iloc[-1, df.columns.get_loc("High")] = 0.0
    df.iloc[-1, df.columns.get_loc("Low")] = 0.0
    df.iloc[-5, df.columns.get_loc("Close")] = 0.0   # a zero close is dropped
    t = technicals(df)
    assert t["low_52w"] > 0 and t["from_low_52w"] is not None and t["from_low_52w"] >= 0
    assert t["high_52w"] >= t["close"] >= t["low_52w"]
    assert t["atr14"] > 0


def test_sp500_closes_cache(tmp_path, monkeypatch):
    import fetch_market as fm
    calls = []

    def fake_download(symbols, period="2y", **kw):
        calls.append((period, len(symbols)))
        n = 300 if period == "14mo" else 7
        return {s: fixture.bars(hash(s) % 1000, 50, n=n) for s in symbols}

    monkeypatch.setattr(fm, "download", fake_download)
    monkeypatch.setattr(fm, "CLOSES_CACHE", tmp_path / "c.csv.gz")
    a = fm.sp500_closes(["AAA", "BBB"])
    assert calls == [("14mo", 2)] and len(a) == 300
    calls.clear()
    b = fm.sp500_closes(["AAA", "BBB", "CCC"])        # cache fresh: recent for old names, full for new
    assert ("10d", 2) in calls and ("14mo", 1) in calls
    assert list(b.columns) == ["AAA", "BBB", "CCC"] and len(b) >= 300


def test_fred_gives_up_fast_when_unreachable(monkeypatch, tmp_path):
    import requests
    import fetch_market as fm
    import macro
    monkeypatch.setattr(macro, "CACHE_DIR", tmp_path / "macro")
    calls = []

    def dead(*a, **k):
        calls.append(1)
        raise requests.exceptions.ProxyError("Unable to connect to proxy")

    monkeypatch.setattr(fm.requests, "get", dead)
    monkeypatch.setattr(fm.time, "sleep", lambda s: None)
    fm.ERRORS.clear()
    out, metrics = fm.fetch_fred({"fred": {f"S{i}": "x" for i in range(9)}})
    assert out == {} and metrics == {"MACRO_STALE_COUNT": 0, "MACRO_FALLBACK_COUNT": 0}
    assert len(calls) == 4                      # 2 series x 2 attempts, then the rest are skipped
    assert sum("skipped" in e for e in fm.ERRORS) == 7


def test_research_reports_sections_and_triggers():
    docs = {d.id: d for d in load_all()[0]}
    crash, bottom = docs["sit-crash-precursors"], docs["sit-bottoming"]
    assert {"§0", "§5", "§6", "§7.1"} <= set(crash.rules)
    assert {"§0", "§9", "§11"} <= set(bottom.rules)
    calm = {"metrics": {"SPY.dd_52w": -0.06}, "universe": {}}
    deep = {"metrics": {"SPY.dd_52w": -0.22}, "universe": {}}
    r = {x["id"]: x for x in select([crash, bottom], calm)}
    assert r["sit-crash-precursors"]["use"] and not r["sit-bottoming"]["load"]
    r = {x["id"]: x for x in select([crash, bottom], deep)}
    assert r["sit-bottoming"]["use"] and not r["sit-crash-precursors"]["load"]
