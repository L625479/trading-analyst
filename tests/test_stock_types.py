"""Offline tests for scripts/stock_types.py (DecisionNote stock types) and knowledge/core/stock-typing.md."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import stock_types as ST  # noqa: E402
from check_report import value_matches  # noqa: E402
from knowledge import parse  # noqa: E402


def _profile(arch="P4_growth", covered=True, financial=False):
    q = {"snapshot": "2026-11-13", "stale_days": 19, "covered": covered}
    if covered:
        q.update({"risk_quintile": 5, "risk_pctl": 90, "risk_pctl_in_type": 84, "vol12": 0.711, "beta": 2.82, "mdd12": -0.53,
                  "dd35_rate": 0.651, "dd35_rate_low": 0.146, "dd35_rate_high": 0.651, "interval_lo": -0.692, "interval_hi": 0.915,
                  "growth": {"pctl": 85, "quintile": 5, "n_peers": 122, "exact": True, "families": {"growth": 92}}})
    else:
        q["note"] = "outside the quant universe"
    return {"ticker": "VRT", "as_of": "2026-12-02", "financial": financial, "accounting_red_flag": False,
            "type": {"id": arch, "short": ST.SHORT.get(arch, arch), "en": ST.TYPE_EN[arch], "zh": arch},
            "mode": {"id": "M1_fundamental", "en": "Fundamentals-driven"}, "overlays": [{"id": "high_beta", "en": "High beta"}],
            "alternatives": [{"id": "P6_quality", "en": "Quality compounder", "why_zh": ["x"]}],
            "main_question": {"en": ST.MAIN_Q_EN[arch], "zh": "成長能持續多久？"},
            "playbook": "core-stock-typing#§4.4", "peer_score_status": {"id": "usable", "en": ST.STATUS_EN["usable"]}, "quant": q}


def test_flat_metrics_are_citable():
    fm = ST.flat_metrics({"VRT": _profile(), "JPM": _profile("P6_quality", covered=False, financial=True)})
    assert fm["VRT.dn_type"] == "P4" and fm["VRT.dn_risk_q"] == 5 and fm["VRT.dn_growth_pctl"] == 85
    assert value_matches("P4", fm["VRT.dn_type"]) and value_matches("65.1%", fm["VRT.dn_dd35_rate"])
    assert "JPM.dn_risk_q" not in fm and fm["JPM.dn_type"] == "P6"


def test_growth_rank_only_for_p4():
    p = _profile("P5_cyclical")
    assert "VRT.dn_growth_pctl" not in ST.flat_metrics({"VRT": p})
    assert "Growth rank" not in ST.card_html(p) and "Growth rank" in ST.card_html(_profile())


def test_merge_into_snapshot(tmp_path):
    snap = tmp_path / "latest.json"
    snap.write_text(json.dumps({"metrics": {"SPY.close": 600.0}}))
    n = ST.merge_into(snap, {"tickers": {"VRT": _profile()}, "errors": {}})
    s = json.loads(snap.read_text())
    assert n >= 6 and s["metrics"]["SPY.close"] == 600.0 and s["stock_types"]["tickers"]["VRT"]["type"]["short"] == "P4"


def test_card_html_escapes_and_handles_missing():
    assert ST.card_html(None) == ""
    p = _profile(covered=False)
    p["mode"] = {"id": "M3_event", "en": "<b>Event</b>"}
    h = ST.card_html(p)
    assert "&lt;b&gt;" in h and "No risk position" in h


def test_playbook_sections_exist_in_knowledge():
    doc = parse(ROOT / "knowledge" / "core" / "stock-typing.md")
    assert doc.id == "core-stock-typing" and doc.tier == "core"
    for sec in set(ST.PLAYBOOK_SECTION.values()) | {"2", "3.2", "3.4", "5"}:
        assert f"§{sec}" in doc.rules, sec
