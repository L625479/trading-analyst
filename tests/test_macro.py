import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import macro  # noqa: E402

TODAY = date(2026, 12, 2)


class Resp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


def fred_csv(sid, dates, values):
    rows = "\n".join(f"{d},{v}" for d, v in zip(dates, values))
    return f"observation_date,{sid}\n{rows}\n"


def monthly(end="2026-10-01", n=26):
    return pd.date_range(end=end, periods=n, freq="MS").strftime("%Y-%m-%d")


def business_days(end="2026-11-30", n=30):
    return pd.bdate_range(end=end, periods=n).strftime("%Y-%m-%d")


H15_TEXT = (
    '"Series Description","1m","3m","6m","1y","2y","3y","5y","7y","10y","20y","30y"\n'
    '"Unit:","Percent","Percent","Percent","Percent","Percent","Percent","Percent","Percent","Percent","Percent","Percent"\n'
    '"Multiplier:","1","1","1","1","1","1","1","1","1","1","1"\n'
    '"Currency:","NA","NA","NA","NA","NA","NA","NA","NA","NA","NA","NA"\n'
    '"Unique Identifier: ","a","b","c","d","e","f","g","h","i","j","k"\n'
    '"Time Period","RIFLGFCM01_N.B","RIFLGFCM03_N.B","RIFLGFCM06_N.B","RIFLGFCY01_N.B","RIFLGFCY02_N.B",'
    '"RIFLGFCY03_N.B","RIFLGFCY05_N.B","RIFLGFCY07_N.B","RIFLGFCY10_N.B","RIFLGFCY20_N.B","RIFLGFCY30_N.B"\n'
    "2026-11-26,ND,ND,ND,ND,ND,ND,ND,ND,ND,ND,ND\n"
    "2026-11-27,4.27,4.35,4.46,4.61,4.69,4.72,4.74,4.82,4.94,5.36,5.33\n"
    "2026-11-30,4.28,4.32,4.50,4.64,4.74,4.74,4.76,4.83,4.93,5.35,5.31\n"
)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(macro, "CACHE_DIR", tmp_path / "macro")
    monkeypatch.setattr(macro.time, "sleep", lambda s: None)


def test_fred_ok_uses_default_user_agent_and_saves_cache(monkeypatch):
    seen = []

    def fake_get(url, params=None, headers=None, timeout=None):
        seen.append(headers)
        sid = params["id"]
        if sid == "CPIAUCSL":
            return Resp(fred_csv(sid, monthly(), [300 + i for i in range(26)]))
        return Resp(fred_csv(sid, business_days(), [4.0] * 29 + [4.93]))

    monkeypatch.setattr(macro.requests, "get", fake_get)
    errors = []
    out, m = macro.fetch_macro({"DGS10": "10y", "CPIAUCSL": "CPI"}, errors, today=TODAY)
    # Root cause of the old failures: a browser User-Agent gets FRED requests stalled. Never send one.
    assert all(h is None for h in seen)
    assert errors == []
    assert out["DGS10"] == {**out["DGS10"], "value": 4.93, "date": "2026-11-30", "source": "FRED",
                            "freq": "daily", "stale": False}
    assert out["CPIAUCSL"]["freq"] == "monthly" and out["CPIAUCSL"]["age_days"] == 62
    assert not out["CPIAUCSL"]["stale"]           # 62 days is normal for monthly data (release lag)
    assert m["CPI_YOY"] == round(325 / 313 - 1, 4)
    assert m["MACRO_STALE_COUNT"] == 0 and m["MACRO_FALLBACK_COUNT"] == 0
    assert (macro.CACHE_DIR / "DGS10.csv").exists() and (macro.CACHE_DIR / "CPIAUCSL.csv").exists()


def test_fred_down_uses_h15_then_cache_and_flags_stale(monkeypatch):
    # an old cached copy of unemployment: last observation 2026-07-01 -> stale for a monthly series
    macro.save_cache("UNRATE", pd.DataFrame({"date": pd.to_datetime(monthly("2026-07-01")),
                                             "value": [4.0] * 25 + [4.4]}))
    calls = {"fred": 0, "h15": 0}

    def fake_get(url, params=None, headers=None, timeout=None):
        if "stlouisfed" in url:
            calls["fred"] += 1
            raise requests.exceptions.ReadTimeout("timed out")
        calls["h15"] += 1
        return Resp(H15_TEXT)

    monkeypatch.setattr(macro.requests, "get", fake_get)
    errors = []
    series = {"DGS10": "10y", "DGS2": "2y", "T10Y2Y": "10y-2y", "UNRATE": "unemployment", "NFCI": "nfci"}
    out, m = macro.fetch_macro(series, errors, today=TODAY)

    assert calls == {"fred": 4, "h15": 1}           # breaker: 2 series x 2 tries, H.15 downloaded once
    assert out["DGS10"]["source"] == "Fed H.15" and out["DGS10"]["value"] == 4.93
    assert out["DGS10"]["prev_date"] == "2026-11-27"  # "ND" holiday row dropped
    assert out["T10Y2Y"]["value"] == pytest.approx(0.19) and "10y minus 2y" in out["T10Y2Y"]["source"]
    assert out["UNRATE"]["source"].startswith("cache") and out["UNRATE"]["stale"]
    assert "NFCI" not in out
    assert m["MACRO_FALLBACK_COUNT"] == 4 and m["MACRO_STALE_COUNT"] == 1
    assert any(e.startswith("STALE macro UNRATE") for e in errors)
    assert any("NFCI" in e and "no data from any source" in e for e in errors)
    assert any(e.startswith("FRED UNRATE: skipped") for e in errors)
    # the H.15 values were cached too, so a later run with both sources down still has them
    assert (macro.CACHE_DIR / "T10Y2Y.csv").exists()


def test_h15_empty_body_is_retried(monkeypatch):
    answers = iter([Resp(""), Resp(H15_TEXT)])
    monkeypatch.setattr(macro.requests, "get", lambda *a, **k: next(answers))
    df = macro.fetch_h15(800, [])
    assert df is not None and df["DGS10"].dropna().iloc[-1] == 4.93


def test_frequency_and_staleness_thresholds():
    assert macro.frequency(pd.Series(business_days())) == "daily"
    assert macro.frequency(pd.Series(pd.date_range(end="2026-11-21", periods=20, freq="W-SAT"))) == "weekly"
    assert macro.frequency(pd.Series(monthly())) == "monthly"
    # monthly: Oct value (dated 10-01) is still the newest until mid-Dec, so ~75 days must not be stale
    assert macro.MAX_AGE_DAYS["monthly"] >= 77
    assert macro.MAX_AGE_DAYS["daily"] < 10 and macro.MAX_AGE_DAYS["weekly"] < 21


def test_yahoo_curve_fallback_handles_both_tnx_scales():
    from fetch_market import flatten
    for tnx in (5.054, 50.54):          # Yahoo ^TNX now plain percent; it used to be x10
        m = flatten({"TNX": {"close": tnx}, "IRX": {"close": 4.207}}, {}, {}, None)
        assert m["derived.curve_10y_3m"] == pytest.approx(0.847, abs=1e-3)
