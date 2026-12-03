"""scripts/futures.py (offline): overnight move, implied open, basis, VIX term structure, page section."""
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fixture  # noqa: E402
import futures as fu  # noqa: E402
from knowledge import evaluate, load_all, select  # noqa: E402
from render_report import render  # noqa: E402

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parent.parent


def hourly(start_et: str, hours: int, price0: float, step: float) -> pd.DataFrame:
    idx = pd.date_range(start_et, periods=hours, freq="h", tz=ET)
    c = price0 + step * np.arange(hours)
    return pd.DataFrame({"Open": c - step, "High": c + 1, "Low": c - 1, "Close": c}, index=idx.tz_convert("UTC"))


def etf(days: list[str], closes: list[float], opens: list[float] | None = None) -> pd.DataFrame:
    return pd.DataFrame({"Open": opens or closes, "Close": closes}, index=pd.to_datetime(days))


def test_expiry_calendar():
    assert fu.third_friday(2026, 12) == date(2026, 12, 18)
    assert fu.front_expiry(date(2026, 12, 3)) == date(2026, 12, 18)
    assert fu.front_expiry(date(2026, 12, 21)) == date(2027, 3, 19)
    # Yahoo switches contract the Monday after expiry: that day and expiry Friday are skipped
    assert fu.is_roll_or_expiry(date(2026, 12, 18), date(2026, 12, 21))
    assert fu.is_roll_or_expiry(date(2026, 12, 17), date(2026, 12, 18))
    assert not fu.is_roll_or_expiry(date(2026, 12, 2), date(2026, 12, 3))


def test_last_cash_close_pre_open_and_intraday():
    days = ["2026-12-01", "2026-12-02"]
    pre = datetime(2026, 12, 3, 5, 37, tzinfo=ET)
    assert fu.last_cash_close(pd.to_datetime(days), pre) == date(2026, 12, 2)
    # before 16:00 on a day whose bar already exists (intraday): the previous day is the last close
    intra = datetime(2026, 12, 2, 9, 37, tzinfo=ET)
    assert fu.last_cash_close(pd.to_datetime(days), intra) == date(2026, 12, 1)


def test_overnight_move_and_implied_open():
    h = hourly("2026-12-02 09:00", 22, 7000.0, 5.0)      # 15:00 bar close = 7000 + 5*6 = 7030
    e = etf(["2026-12-01", "2026-12-02"], [690.0, 700.0])
    o = fu.overnight(h, e, datetime(2026, 12, 3, 5, 37, tzinfo=ET))
    assert o["ref_close"] == 7030.0
    last = 7000.0 + 5 * 20                                 # bar starting 05:00 is the latest at 05:37
    assert o["last"] == last
    assert abs(o["move"] - (last / 7030 - 1)) < 1e-5
    assert abs(o["implied_open"] - 700 * (1 + o["move"])) < 0.02
    assert o["cash_open"] is False and "gap" not in o


def test_intraday_run_reports_realised_gap():
    h = hourly("2026-12-01 09:00", 30, 7000.0, 1.0)
    e = etf(["2026-12-01", "2026-12-02"], [700.0, 705.0], [699.0, 707.0])
    o = fu.overnight(h, e, datetime(2026, 12, 2, 9, 40, tzinfo=ET))
    assert o["ref_date"] == "2026-12-01" and o["cash_open"] is True
    assert abs(o["gap"] - (707 / 700 - 1)) < 1e-5


def test_basis_fair_value_and_dislocation():
    idx = pd.to_datetime(["2026-12-01", "2026-12-02"])
    spx = pd.Series([7380.0, 7400.0], index=idx)
    es = pd.Series([7390.0, 7413.0], index=idx)
    irx = pd.Series([4.2, 4.2], index=idx)
    b = fu.basis(es, spx, irx, 0.0127)
    assert b["days_to_expiry"] == 16 and b["basis_pts"] == 13.0
    fair = 7400 * (np.exp((0.042 - 0.0127) * 16 / 365) - 1)
    assert abs(b["fair_pts"] - fair) < 0.01
    assert abs(b["basis_resid_bp"] - 1e4 * (np.log(7413 / 7400) - (0.042 - 0.0127) * 16 / 365)) < 0.1
    assert abs(b["dislocation_bp"] - 1e4 * (np.log(7413 / 7390) - np.log(7400 / 7380))) < 0.1
    # roll day: no dislocation
    idx2 = pd.to_datetime(["2026-12-18", "2026-12-21"])
    b2 = fu.basis(pd.Series([7400.0, 7460.0], index=idx2), pd.Series([7400.0, 7405.0], index=idx2),
                  pd.Series([4.2, 4.2], index=idx2), 0.0127)
    assert "dislocation_bp" not in b2


def test_vix_bands_from_research():
    res = fu.load_research()
    assert res, "research/futures-lead/output/results.json must be committed"
    assert fu.vix_band(0.80, res)["bucket"] == "<0.85"
    assert fu.vix_band(0.93, res)["bucket"] == "0.90-0.95"
    assert fu.vix_band(1.20, res)["bucket"] == ">=1.10"
    assert fu.vix_state(0.9) == "contango" and fu.vix_state(1.05) == "backwardation"
    assert fu.vix_state(1.12) == "stress backwardation"


def _daily():
    idx = pd.bdate_range(end="2026-12-02", periods=40)
    lin = np.linspace(0, 1, 40)
    s = lambda a, b: pd.DataFrame({"Open": a + b * lin, "Close": a + b * lin}, index=idx)  # noqa: E731
    return {"ES=F": s(7300, 113), "^GSPC": s(7290, 110), "SPY": s(730, 9), "QQQ": s(660, 6), "IWM": s(270, 7),
            "^VIX": s(20, -2), "^VIX9D": s(19, -2), "^VIX3M": s(21, -1), "^IRX": s(4.2, 0)}


def test_compute_metrics_and_guide():
    hours = {f: hourly("2026-12-02 09:00", 22, p, 1.0) for f, p in (("ES", 7400.0), ("NQ", 27000.0), ("RTY", 2780.0))}
    m, sec = fu.compute(hours, _daily(), datetime(2026, 12, 3, 10, 37, tzinfo=timezone.utc), 0.0127, fu.load_research())
    for k in ("fut.ES.move", "fut.ES.implied_open", "fut.NQ.move", "fut.RTY.implied_open", "fut.ES.basis_pts",
              "fut.ES.basis_resid_bp", "fut.vix_ratio", "fut.vix_hist_rv20"):
        assert k in m, k
    assert abs(m["fut.vix_ratio"] - 18 / 20) < 1e-3
    assert sec["guide"] and any("opening gap" in g for g in sec["guide"])
    assert not sec["errors"]


def test_trigger_and_draft_rule_not_used():
    trig = next(d for d in load_all()[0] if d.id == "sit-futures-lead")
    assert trig.status == "draft"
    hit, _ = evaluate(trig.meta["trigger"], {"fut.ES.move": -0.007, "fut.NQ.move": -0.004, "fut.vix_ratio": 0.9})
    assert hit
    hit, _ = evaluate(trig.meta["trigger"], {"fut.ES.move": 0.001, "fut.NQ.move": 0.002, "fut.vix_ratio": 0.9})
    assert not hit
    snap = fixture.snapshot()
    snap["metrics"].update({"fut.ES.move": 0.01, "fut.NQ.move": 0.01, "fut.vix_ratio": 1.2})
    dec = {d["id"]: d for d in select(load_all()[0], snap)}
    assert not dec["sit-futures-lead"]["use"]


def test_page_section():
    snap = fixture.snapshot()
    hours = {f: hourly("2026-12-02 09:00", 22, p, 1.0) for f, p in (("ES", 7400.0), ("NQ", 27000.0), ("RTY", 2780.0))}
    m, sec = fu.compute(hours, _daily(), datetime(2026, 12, 3, 10, 37, tzinfo=timezone.utc), 0.0127, fu.load_research())
    series = sec["vix_term"].pop("series")
    snap["metrics"].update(m)
    snap["futures"] = sec
    snap.setdefault("series", {})["vix_term"] = series
    html = render("# t\n\n> x\n\n## 1. Market state\n- a\n", snap, {"decisions": [], "problems": []}, ROOT)
    assert "Futures and the open" in html and "Implied SPY open" in html
    assert "VIX ÷ VIX3M" in html and '"vixterm"' in html
    # without futures data the band is left out
    snap2 = fixture.snapshot()
    assert "Futures and the open" not in render("# t\n\n> x\n", snap2, {"decisions": [], "problems": []}, ROOT)
    json.dumps(sec)   # serialisable
