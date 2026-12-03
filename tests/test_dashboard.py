"""The report page: chart histories in the snapshot and the dashboard renderer (offline)."""
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fixture  # noqa: E402
from knowledge import load_all, select  # noqa: E402
from render_report import parse_report, render  # noqa: E402
from series import breadth_series, price_series  # noqa: E402

REPORT = """# Exposure capped at 60% while SPY holds its 200-day

> The cap is 60%〔R:core-constitution#R1〕〔D:SPY.close={c}〕.

## 1. Market state
- Trend intact〔D:SPY.close={c}〕.

## 2. Market view
- **Stance:** defensive: stay at or below 60%〔R:core-constitution#R1〕
- Support at the 200-day.

## 4. Stocks
Sizing intro paragraph.

| Stock | Max weight |
|---|---|
| JPM | 25% |

### JPM | Neutral (no stock valuation rule)
- **Fundamentals:** fine〔R:core-constitution#R1〕

## 6. Risks and counter-arguments
1. **Rates and oil:** yields up〔D:SPY.close={c}〕.
2. **Stale macro inputs:** FRED was down.

## 7. Rule conflicts and rule gaps
- None.
"""


def _snap_with_series():
    snap = fixture.snapshot()
    bars = {"SPY": fixture.bars(1, 500), "^VIX": fixture.bars(3, 16, 0, 0.01), "^TNX": fixture.bars(4, 4.2, 0, 0.002),
            "JPM": fixture.bars(30, 230)}
    alias = {"SPY": "SPY", "VIX": "^VIX", "TNX": "^TNX"}
    snap["series"] = price_series(bars, alias, ["JPM"])
    closes = pd.DataFrame({f"S{i}": fixture.bars(100 + i, 50)["Close"] for i in range(40)})
    snap["series"]["breadth"] = breadth_series(closes)
    return snap


def _sel(snap):
    docs, problems = load_all()
    return {"decisions": select(docs, snap), "problems": problems}


def test_price_series_shapes():
    snap = _snap_with_series()
    s = snap["series"]
    spy = s["SPY"]
    assert len(spy["d"]) == 260 and {"close", "sma50", "sma200", "dd"} <= set(spy)
    assert all(len(spy[k]) == 260 for k in ("close", "sma50", "sma200", "dd"))
    assert max(x for x in spy["dd"] if x is not None) <= 0
    assert spy["close"][-1] == snap["technicals"]["SPY"]["close"]
    assert len(s["JPM"]["d"]) == 126 and "dd" not in s["JPM"]
    b = s["breadth"]
    assert b["d"] and all(0 <= x <= 1 for x in b["above50"] if x is not None)
    json.dumps(s)  # must be plain JSON (no NaN objects)


def test_parse_report_lifts_key_parts():
    rep = parse_report(REPORT.format(c=1))
    assert rep["title"].startswith("Exposure capped")
    assert rep["stance"].startswith("defensive")
    assert rep["risks"] == ["Rates and oil", "Stale macro inputs"]
    assert list(rep["stocks"]) == ["JPM"] and rep["stocks"]["JPM"]["stance"].startswith("Neutral")
    assert "Sizing intro" in rep["stocks_intro"]
    # Chinese template headings work too
    zh = parse_report("# 標題\n\n## 二、大盤判斷\n- **立場：** 偏多〔R:a#R1〕\n\n## 四、個股\n### V｜中性\n- x\n")
    assert zh["stance"].startswith("偏多") and "V" in zh["stocks"]


def test_render_dashboard_keeps_every_citation():
    snap = _snap_with_series()
    c = snap["metrics"]["SPY.close"]
    report = REPORT.format(c=c)
    page = render(report, snap, _sel(snap))
    # every citation in the report reaches the page
    n_cites = len(re.findall(r"〔[RD]:", report))
    assert page.count('class="c ') >= n_cites
    assert "Today's call" in page and "Rates and oil" in page and "SPY price ladder" in page
    assert 'data-chart="spy"' in page and 'data-spark="JPM"' in page
    data = json.loads(re.search(r'id="page-data">(.*?)</script>', page, re.S).group(1))
    assert {"spy", "dd", "vix", "tnx", "breadth"} <= set(data["charts"])
    assert "Sizing intro" in page and "Analysis and levels" in page
    assert "Exposure rule not in this run" in page  # no regime block in this snapshot


def test_render_uses_regime_and_macro_when_present(tmp_path):
    snap = _snap_with_series()
    snap["metrics"].update({"regime.exposure": 0.6, "regime.phase_code": 3, "regime.trend_ok": 0,
                            "regime.gspc_vs_sma200": 0.0061, "regime.gspc_sma200": 7359.67, "regime.afv_z": -1.36,
                            "regime.val_hi": 1, "regime.val_very_hi": 0, "regime.p_cpi_accel": 1, "regime.p_oil_spike": 0})
    snap["regime"] = {"phase": "CORRECTION", "as_of_price": "2026-12-01"}
    snap["macro"] = {"DGS10": {"label": "x", "date": "2026-11-30", "value": 4.93, "prev": 4.9, "source": "FRED", "stale": False},
                     "UNRATE": {"label": "x", "date": "2026-10-01", "value": 4.1, "prev": 4.2, "source": "cache", "stale": True}}
    (tmp_path / "research" / "exposure-regime" / "output").mkdir(parents=True)
    (tmp_path / "research" / "exposure-regime" / "output" / "exposure_history.csv").write_text(
        "date,phase,exposure\n2025-12-31,EXPANSION,1\n2026-10-31,EXPANSION,1\n2026-11-30,CORRECTION,0.6\n")
    page = render(REPORT.format(c=1), snap, _sel(snap), root=tmp_path)
    assert "60%" in page and "Correction" in page and "Trend broken" in page and "Expensive" in page
    assert "1 of 2" in page and "10-year Treasury" in page and "old copy" in page and "+3 bp" in page
    data = json.loads(re.search(r'id="page-data">(.*?)</script>', page, re.S).group(1))
    assert data["charts"]["exposure"]["s"][0]["v"][-1] == 0.6
