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
from indicators import breadth_volume, rsi, technicals, volume_stats  # noqa: E402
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


def test_select_flat():
    """No tiers: every active rule is loaded; condition is only a hint; draft/expired/retired as before."""
    snap = {"metrics": M, "universe": {"watchlist": ["NVDA"], "sectors": {"XLK": ""}}}
    docs = [doc(id="a", status="active", scope=["all"], applies_when="always"),
            doc(id="c1", status="active", scope=["market"], condition="VIX.close > 30"),
            doc(id="c2", status="active", scope=["market"], condition="VIX.close > 40"),
            doc(id="c3", status="active", scope=["market"], condition="MISSING.x > 1"),
            doc(id="legacy", tier="situational", status="active", trigger="VIX.close > 40"),
            doc(id="d", status="draft", scope=["market"], condition="VIX.close > 1"),
            doc(id="r", status="retired", scope=["market"]),
            doc(id="s1", status="active", scope=["stock"], tickers=["NVDA"], expires="2030-01-01"),
            doc(id="s2", status="active", scope=["stock"], applies_to={"tickers": ["AAPL"]}, expires="2020-01-01")]
    r = {x["id"]: x for x in select(docs, snap, today=date(2026, 11, 30))}
    for i in ("a", "c1", "c2", "c3", "legacy", "s1"):
        assert r[i]["load"] and r[i]["use"], i
    assert r["c1"]["condition_met"] is True and r["c2"]["condition_met"] is False
    assert r["c3"]["condition_met"] is None and "missing data" in r["c3"]["condition_note"]
    assert r["legacy"]["condition"] == "VIX.close > 40" and r["legacy"]["condition_met"] is False
    assert not r["d"]["load"] and not r["r"]["load"] and "draft" in r["d"]["reason"]
    assert r["s2"]["load"] and not r["s2"]["use"] and r["s2"]["tickers"] == ["AAPL"]
    assert r["s1"]["tickers"] == ["NVDA"]
    assert "tier" not in r["a"]


def test_briefing_has_every_active_rule():
    from knowledge import briefing
    docs, problems = load_all()
    snap = fixture.snapshot()
    dec = select(docs, snap)
    text = briefing(docs, dec, problems)
    assert "| tier" not in text.lower() and "| core" not in text and "| situational" not in text
    for r in dec:
        assert f"`{r['id']}`" in text                      # every rule is in the table
        assert (f"## 〔{r['id']}〕" in text) == (r["status"] == "active")   # active ones in full, drafts not


def test_format_problems_flag_old_files(tmp_path):
    from knowledge import format_problems
    old = doc(id="x", tier="core", status="active", trigger="always")
    p = format_problems(old, Path("knowledge/core/x.md"))
    text = " ".join(p)
    assert "no `scope`" in text and "applies_when" in text and "old fields" in text and "outside knowledge/rules/" in text


def test_repo_knowledge_parses():
    docs, problems = load_all()
    assert not problems, problems
    core = [d for d in docs if d.id == "core-constitution"][0]
    assert {"R1", "R6"} <= set(core.rules)
    for d in docs:
        assert d.scope and d.applies_when and "tier" not in d.meta, d.id
        assert d.path.parent.name == "rules", d.path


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
    assert "has no rule R9" in text and "written as 1" in text and "was not loaded" in text and "not in this run's snapshot" in text
    assert any("without a data citation" in w for w in warnings)


def test_check_report_rules_consulted():
    snap = fixture.snapshot()
    sel = _selection(snap)
    c = snap["metrics"]["SPY.close"]
    active = [d["id"] for d in sel["decisions"] if d["load"]]
    body = f"## 2. Market view\n- **Stance:** neutral〔R:core-constitution#R1〕〔D:SPY.close={c}〕\n\n## 7. Rule conflicts and rule gaps\n"
    _, warnings = check(body + "- Rules consulted: `core-constitution`.\n", snap, sel)
    missing = [w for w in warnings if "section 7 does not say" in w]
    assert missing and "core-exposure" in missing[0] and "core-constitution," not in missing[0]
    listed = "- Rules consulted: " + ", ".join(f"`{i}`" for i in active) + ".\n"
    _, warnings = check(body + listed, snap, sel)
    assert not [w for w in warnings if "section 7 does not say" in w]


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
    monkeypatch.setattr(fm, "VOLUME_CACHE", tmp_path / "v.csv.gz")
    a = fm.sp500_closes(["AAA", "BBB"])
    assert calls == [("14mo", 2)] and len(a) == 300
    calls.clear()
    b, vol = fm.sp500_bars(["AAA", "BBB", "CCC"])        # cache fresh: recent for old names, full for new
    assert ("10d", 2) in calls and ("14mo", 1) in calls
    assert list(b.columns) == ["AAA", "BBB", "CCC"] and len(b) >= 300
    assert list(vol.columns) == ["AAA", "BBB", "CCC"] and vol.index.equals(b.index)
    assert (vol.iloc[-1] > 0).all()
    # an older close-only cache (before volume was added) forces one full rebuild
    (tmp_path / "v.csv.gz").unlink()
    calls.clear()
    fm.sp500_bars(["AAA"])
    assert calls == [("14mo", 1)]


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


def test_research_reports_sections_and_conditions():
    docs = {d.id: d for d in load_all()[0]}
    crash, bottom = docs["sit-crash-precursors"], docs["sit-bottoming"]
    assert {"§0", "§5", "§6", "§7.1"} <= set(crash.rules)
    assert {"§0", "§9", "§11"} <= set(bottom.rules)
    calm = {"metrics": {"SPY.dd_52w": -0.06}, "universe": {}}
    deep = {"metrics": {"SPY.dd_52w": -0.22}, "universe": {}}
    # both are always loaded; the drawdown condition tells the analyst which one fits today
    r = {x["id"]: x for x in select([crash, bottom], calm)}
    assert r["sit-crash-precursors"]["use"] and r["sit-bottoming"]["use"]
    assert r["sit-crash-precursors"]["condition_met"] and r["sit-bottoming"]["condition_met"] is False
    r = {x["id"]: x for x in select([crash, bottom], deep)}
    assert r["sit-bottoming"]["condition_met"] and r["sit-crash-precursors"]["condition_met"] is False


# ---------------- price-volume
def _flat_bars(n=300, vol=1e6):
    idx = pd.bdate_range(end="2026-11-27", periods=n)
    close = pd.Series(100.0, index=idx) * np.exp(np.linspace(0, 0.05, n))
    return pd.DataFrame({"Open": close, "High": close * 1.005, "Low": close * 0.995, "Close": close,
                         "Volume": vol}, index=idx)


def test_volume_capitulation_day():
    df = _flat_bars()
    df.iloc[-1, df.columns.get_loc("Close")] = df["Close"].iloc[-2] * 0.97     # -3% ...
    df.iloc[-1, df.columns.get_loc("Volume")] = 3e6                            # ... on 3x volume
    t = volume_stats(df)
    assert t["vol_rel_1y"] == 3.0 and t["vol_rel_50d"] == 3.0
    assert t["vol_spike_63d"] == 1 and t["vol_spike_days_ago"] == 0
    assert t["climax_today"] == 1 and t["climax_63d"] == 1
    assert t["low63_days_ago"] == 0 and t["low63_vol_rel"] == 3.0
    assert t["dist_days_25"] == 1
    assert t["obv_net_20d"] > 0.5        # 19 up days at 1x vs one down day at 3x


def test_volume_retest_dryup_v6():
    df = _flat_bars()
    c, v = df.columns.get_loc("Close"), df.columns.get_loc("Volume")
    base = df["Close"].iloc[-41]
    df.iloc[-40, c] = base * 0.90           # capitulation low 40 sessions ago on 2.5x volume
    df.iloc[-40, v] = 2.5e6
    df.iloc[-39:-12, c] = base               # bounce
    df.iloc[-12:, c] = base * 0.91           # back within 3% of the low ...
    df.iloc[-12:, v] = 0.7e6                 # ... on dried-up volume
    t = volume_stats(df)
    assert t["vol_spike_63d"] == 1 and t["vol_spike_days_ago"] == 39
    assert t["vol_avg10_rel_1y"] <= 0.9
    assert t["v6_retest_dryup"] == 1
    assert t["low63_vol_rel"] == 2.5 and t["vol_rel_1y"] < 0.8 * t["low63_vol_rel"]


def test_volume_bad_data():
    vix = _flat_bars(vol=0.0)                        # ^VIX / ^TNX report zero volume
    assert volume_stats(vix) == {}
    t = technicals(vix)
    assert "vol_rel_1y" not in t and t["close"] > 0
    df = _flat_bars()
    df.iloc[-1, df.columns.get_loc("Volume")] = 0.0  # latest bar came back with volume 0
    df.iloc[-50, df.columns.get_loc("Volume")] = float("nan")
    t = volume_stats(df)
    assert t["vol_asof"] == str(df.index[-2].date()) and t["vol_rel_1y"] == 1.0
    assert volume_stats(_flat_bars(n=40)) == {}      # too little history


def test_volume_skips_bar_in_progress():
    df = _flat_bars()
    df.iloc[-1, df.columns.get_loc("Volume")] = 1e5   # 10:00 ET: only a fraction of the day traded
    t = technicals(df, partial_last=True)
    assert t["vol_asof"] == str(df.index[-2].date()) and t["vol_rel_1y"] == 1.0
    assert t["close"] == round(df["Close"].iloc[-1], 2)  # price still uses the latest quote
    assert technicals(df)["vol_rel_1y"] == 0.1


def test_bar_in_progress():
    from datetime import datetime
    import fetch_market as fm
    d = pd.Timestamp("2026-12-01")
    assert fm.bar_in_progress(d, datetime(2026, 12, 1, 9, 37, tzinfo=fm.ET))
    assert not fm.bar_in_progress(d, datetime(2026, 12, 1, 17, 0, tzinfo=fm.ET))
    assert not fm.bar_in_progress(d, datetime(2026, 12, 2, 5, 37, tzinfo=fm.ET))


def test_breadth_volume():
    n = 300
    idx = pd.bdate_range(end="2026-11-27", periods=n)
    closes = pd.DataFrame({f"S{i}": fixture.bars(200 + i, 50, n=n)["Close"].values for i in range(60)}, index=idx)
    vols = pd.DataFrame(1e6, index=idx, columns=closes.columns)
    closes.iloc[-1] = closes.iloc[-2] * 0.97           # every member down on the last day
    vols.iloc[-1] = 2.5e6                              # on 2.5x volume
    vols.iloc[-1, 0] = np.nan                           # one member missing volume
    b = breadth_volume(closes, vols)
    assert b["up_vol_pct_1d"] == 0.0 and b["pct_vol_spike"] == 1.0 and b["median_vol_rel_50d"] == 2.5
    assert 2.3 < b["agg_vol_rel_1y"] < 2.5
    assert b["vol_asof"] == "2026-11-27"
    b2 = breadth_volume(closes, vols, partial_last=True)
    assert b2["vol_asof"] == str(idx[-2].date()) and b2["pct_vol_spike"] == 0.0


def test_volume_metrics_in_snapshot():
    snap = fixture.snapshot()
    m = snap["metrics"]
    for k in ("SPY.vol_rel_1y", "SPY.vol_avg20_rel_1y", "SPY.updown_vol_20d", "SPY.v6_retest_dryup",
              "SPY.amihud_rel_1y", "breadth.up_vol_pct_1d", "breadth.agg_vol_rel_1y"):
        assert k in m, k
    assert "VIX.vol_rel_1y" not in m                       # no volume for the index
    assert all(isinstance(v, (int, float)) for v in m.values())   # vol_asof stays out of metrics
