"""Long histories behind the clickable tiles (scripts/history.py) and the page's history dialog. Offline."""
import json
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fixture  # noqa: E402
import history as H  # noqa: E402
from render_report import render  # noqa: E402
from test_dashboard import REPORT, _sel, _snap_with_series  # noqa: E402


def daily(start="1990-01-01", end="2026-11-27", seed=0, level=4.0):
    idx = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    return pd.Series(level + np.cumsum(rng.normal(0, 0.03, len(idx))), index=idx)


def monthly(start="1989-01-01", end="2026-10-01", base=120.0, growth=0.0025):
    idx = pd.date_range(start, end, freq="MS")
    return pd.Series(base * (1 + growth) ** np.arange(len(idx)), index=idx)


# ---------------------------------------------------------------- pure helpers
def test_downsample_tiers_and_cap():
    s = daily()
    out = H.downsample(s)
    end = s.index[-1]
    assert out.index[-1] == end and out.iloc[-1] == s.iloc[-1]          # newest point kept exactly
    recent = out[out.index > end - pd.Timedelta(days=H.DAILY_DAYS)]
    assert len(recent) == len(s[s.index > end - pd.Timedelta(days=H.DAILY_DAYS)])   # every day in the last year
    mid = out[(out.index <= end - pd.Timedelta(days=H.DAILY_DAYS)) & (out.index > end - pd.Timedelta(days=H.WEEKLY_DAYS))]
    assert 190 <= len(mid) <= 215                                         # ~ one point a week for four years
    assert len(out) <= H.MAX_POINTS and out.index.is_monotonic_increasing
    assert out.index[0] < pd.Timestamp("1991-01-01")                       # still reaches back to the start
    assert set(out.index) <= set(s.index)                                  # only real observations, no made-up dates
    # idempotent: downsampling an already downsampled series changes nothing
    pd.testing.assert_series_equal(H.downsample(out), out, check_freq=False, check_names=False)


def test_downsample_hard_cap_keeps_newest():
    s = daily(start="1960-01-01")
    out = H.downsample(s, max_points=300)
    assert len(out) <= 300 and out.index[-1] == s.index[-1]
    assert out.index[-2] == s.index[-2]


def test_encode_decode_roundtrip():
    s = H.downsample(daily()).round(2)
    e = H.encode(s, 2)
    assert set(e) == {"t0", "dt", "v", "nd"} and len(e["dt"]) == len(e["v"]) - 1
    assert all(isinstance(x, int) for x in e["v"]) and min(e["dt"]) > 0
    back = H.decode(e)
    assert (back.index == s.index).all() and np.allclose(back.values, s.values)
    json.dumps(e)   # plain JSON


def test_merge_new_data_replaces_saved_copy_from_its_first_date():
    old = pd.Series([1.0, 2.0, 3.0, 4.0], index=pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31", "2020-04-30"]))
    new = pd.Series([30.0, 40.0, 50.0], index=pd.to_datetime(["2020-03-15", "2020-04-30", "2020-05-29"]))
    m = H.merge(old, new)
    assert list(m.values) == [1.0, 2.0, 30.0, 40.0, 50.0]
    assert H.merge(None, new).equals(H.clean(new)) and H.merge(old, None).equals(H.clean(old))


def test_transforms():
    cpi = monthly()
    y = H.transform(cpi, "yoy")
    assert y.index[0] == pd.Timestamp("1990-01-01")
    assert abs(y.iloc[-1] - (1.0025 ** 12 - 1)) < 1e-9
    px = pd.Series(np.r_[np.full(200, 100.0), [110.0]], index=pd.bdate_range("2020-01-01", periods=201))
    d = H.transform(px, "dist200")
    assert len(d) == 2 and abs(d.iloc[-1] - (110 / (100 * 199 / 200 + 110 / 200) - 1)) < 1e-12
    assert H.transform(px, None).equals(H.clean(px))


def test_recession_periods_from_usrec():
    idx = pd.date_range("2007-09-01", "2009-09-01", freq="MS")
    usrec = pd.Series([1.0 if pd.Timestamp("2007-12-01") <= d <= pd.Timestamp("2009-06-01") else 0.0 for d in idx], index=idx)
    assert H.recession_periods(usrec) == [["2007-12-01", "2009-06-30"]]
    still = pd.Series([0.0, 1.0, 1.0], index=pd.date_range("2020-01-01", periods=3, freq="MS"))
    assert H.recession_periods(still) == [["2020-02-01", "2020-03-31"]]


def test_breadth_share():
    idx = pd.bdate_range("2025-01-01", periods=260)
    up = pd.Series(np.linspace(10, 20, 260), index=idx)
    closes = pd.DataFrame({"A": up, "B": up[::-1].values, "C": up})
    s = H.breadth_share(closes, 200)
    assert len(s) == 61 and abs(s.iloc[-1] - 2 / 3) < 1e-12


# ---------------------------------------------------------------- builder (fake sources, temp cache)
class FakeSources:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def yahoo(self, syms, full):
        self.calls.append(("yahoo", tuple(syms), full))
        if self.fail:
            raise ConnectionError("offline")
        out = {}
        for i, s in enumerate(syms):
            x = daily(start="1990-01-01" if full else "2024-11-27", seed=i, level=50 + i)
            out[s] = x
        return out

    def fred(self, sid, start):
        self.calls.append(("fred", sid, start))
        if self.fail:
            return None
        if sid == "USREC":
            idx = pd.date_range("1990-01-01", "2026-10-01", freq="MS")
            return pd.Series([1.0 if pd.Timestamp("2020-02-01") <= d <= pd.Timestamp("2020-04-01") else 0.0 for d in idx], index=idx)
        if sid == "CPIAUCSL":
            return monthly(start=start[:8] + "01")
        if sid == "BAMLH0A0HYM2":   # FRED keeps only three years of ICE BofA spreads
            return daily(start="2023-12-01", seed=7, level=3.5)
        return daily(start=start, seed=sum(map(ord, sid)))


def test_builder_writes_compact_series_and_cache(tmp_path):
    src = FakeSources()
    b = H.Builder(src.yahoo, src.fred, root=tmp_path, cache_dir=tmp_path / "cache", today=date(2026, 11, 30))
    b.build_yahoo()
    b.build_fred(["DGS10", "CPIAUCSL", "BAMLH0A0HYM2"])
    res = b.result(b.recessions())
    ser = res["series"]
    assert {"SPY", "VIX", "VIX3M", "TNX", "trend", "macro.DGS10", "macro.CPIAUCSL", "macro.BAMLH0A0HYM2"} <= set(ser)
    for k, e in ser.items():
        assert len(e["v"]) <= H.MAX_POINTS, k
        assert {"label", "fmt", "chg", "src", "first", "last", "stale"} <= set(e)
        assert e["stale"] is False
    assert ser["macro.CPIAUCSL"]["fmt"] == "pct1" and ser["macro.CPIAUCSL"]["first"] == "1990-01-01"
    assert ser["macro.BAMLH0A0HYM2"]["first"] >= "2023-12-01" and "three years" in ser["macro.BAMLH0A0HYM2"]["note"]
    assert ser["VIX"]["refs"] == [[20, "20"], [30, "30"]]
    assert res["recessions"] == [["2020-02-01", "2020-04-30"]]
    assert (tmp_path / "cache" / "macro.DGS10.csv").exists() and (tmp_path / "cache" / "SPY.csv").exists()
    assert len(json.dumps(res)) < 200_000
    # first run downloads everything; the next only the last two years
    assert any(c[0] == "yahoo" and c[2] is True for c in src.calls)
    src2 = FakeSources()
    b2 = H.Builder(src2.yahoo, src2.fred, root=tmp_path, cache_dir=tmp_path / "cache")
    b2.build_yahoo()
    b2.build_fred(["DGS10"])
    assert all(c[2] is False for c in src2.calls if c[0] == "yahoo")
    fred_start = next(c[2] for c in src2.calls if c[0] == "fred")
    assert fred_start > "2024-01-01"
    assert b2.series["SPY"]["first"] == ser["SPY"]["first"]   # older saved points survive the short refresh


def test_builder_falls_back_to_saved_copy_and_flags_it(tmp_path):
    good = FakeSources()
    b = H.Builder(good.yahoo, good.fred, root=tmp_path, cache_dir=tmp_path / "cache")
    b.build_yahoo()
    b.build_fred(["DGS10"])
    bad = FakeSources(fail=True)
    b2 = H.Builder(bad.yahoo, bad.fred, root=tmp_path, cache_dir=tmp_path / "cache")
    b2.build_yahoo()
    b2.build_fred(["DGS10", "UNRATE"])
    assert b2.series["SPY"]["stale"] is True and b2.series["macro.DGS10"]["stale"] is True
    assert b2.series["SPY"]["v"] == b.series["SPY"]["v"]
    assert "macro.UNRATE" not in b2.series                           # never fetched, no copy: left out
    assert any("saved copy" in e for e in b2.errors) and any("UNRATE" in e for e in b2.errors)
    assert b2.recessions() == [list(x) for x in H.RECESSIONS]       # built-in NBER list when FRED is down


def test_builder_reads_research_files(tmp_path):
    out = tmp_path / "research" / "exposure-regime" / "output"
    out.mkdir(parents=True)
    (out / "exposure_history.csv").write_text("date,phase,exposure\n1985-01-31,EXPANSION,1\n2020-03-31,BEAR,0\n2026-11-30,CORRECTION,0.6\n")
    val = tmp_path / "research" / "valuation" / "output"
    val.mkdir(parents=True)
    (val / "afv_monthly.csv").write_text("month,z\n1995-01,0.5\n2026-11,-1.36\n")
    b = H.Builder(None, None, root=tmp_path, cache_dir=tmp_path / "cache")
    b.build_files()
    assert H.decode(b.series["exposure"]).tolist() == [0.0, 0.6] and b.series["exposure"]["step"] is True
    assert H.decode(b.series["AFV"]).tolist() == [0.5, -1.36] and b.series["AFV"]["last"] == "2026-11-01"
    assert not (tmp_path / "cache").exists()                         # research files are not cached


# ---------------------------------------------------------------- page
def _hist(tmp_path):
    src = FakeSources()
    b = H.Builder(src.yahoo, src.fred, root=tmp_path, cache_dir=tmp_path / "cache")
    b.build_yahoo()
    b.build_fred(["DGS10", "UNRATE", "CPIAUCSL"])
    return b.result(b.recessions())


def test_page_tiles_open_history_when_available(tmp_path):
    snap = _snap_with_series()
    snap["macro"] = {"DGS10": {"label": "x", "date": "2026-11-30", "value": 4.93, "prev": 4.94, "source": "FRED", "stale": False},
                     "UNRATE": {"label": "x", "date": "2026-10-01", "value": 4.1, "prev": 4.2, "source": "cache", "stale": True},
                     "NFCI": {"label": "x", "date": "2026-11-20", "value": -0.44, "prev": -0.45, "source": "FRED", "stale": False},
                     "CPIAUCSL": {"label": "x", "date": "2026-10-01", "value": 330.1, "prev": 329.2, "source": "FRED",
                                  "stale": False, "cpi_yoy": 0.0312}}
    hist = _hist(tmp_path)
    page = render(REPORT.format(c=1), snap, _sel(snap), root=tmp_path, hist=hist)
    # macro readings with a history are buttons; NFCI has none here and stays a plain tile
    assert re.search(r'<button type="button" class="mac" data-hist="macro.DGS10" data-now="4.93%" data-asof="2026-11-30" data-src="FRED"', page)
    assert re.search(r'data-hist="macro.UNRATE"[^>]*data-stale="1"', page)
    assert '<div class="mac"><span class="k">Financial conditions (NFCI)' in page
    assert 'data-hist="macro.CPIAUCSL" data-now="3.1%"' in page          # CPI y/y tile (snapshot key cpi_yoy)
    # header figures and verdict tiles too
    assert 'class="fig1" data-hist="SPY"' in page and 'class="tile" data-hist="VIX"' in page
    assert '<dialog id="hist"' in page and 'aria-label="Time range"' in page
    data = json.loads(re.search(r'id="hist-data">(.*?)</script>', page, re.S).group(1))
    # only series a tile opens (plus overlays) are embedded
    assert "macro.DGS10" in data["series"] and "VIX3M" in data["series"] and "OIL" not in data["series"]
    assert data["recessions"]
    # no external scripts: the chart is drawn by the page's own code
    assert "<script src" not in page
    assert page.index('id="hist-data"') < page.rindex("<script>")


def test_page_without_history_has_no_dialog(tmp_path):
    snap = _snap_with_series()
    snap["macro"] = {"DGS10": {"label": "x", "date": "2026-11-30", "value": 4.93, "prev": 4.94, "source": "FRED", "stale": False}}
    page = render(REPORT.format(c=1), snap, _sel(snap), root=tmp_path, hist={})
    assert "data-hist=" not in page and '<dialog id="hist"' not in page and 'id="hist-data"' not in page
    assert '<div class="mac">' in page


def test_downsample_keeps_spikes_in_thinned_periods():
    s = daily(level=20.0)
    s[pd.Timestamp("2008-11-20")] = 80.0          # one-day spike, years before the daily window
    s[pd.Timestamp("2023-03-15")] = -5.0          # one-day drop inside the weekly window
    out = H.downsample(s)
    assert out[pd.Timestamp("2008-11-20")] == 80.0 and out[pd.Timestamp("2023-03-15")] == -5.0
    assert len(out[(out.index >= "2008-11-01") & (out.index < "2008-12-01")]) == 1
