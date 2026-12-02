"""QuantDesk export (Mac side), snapshot step (cloud side) and the page section, offline."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import quantdesk  # noqa: E402

_spec = importlib.util.spec_from_file_location("qd_export", ROOT / "integrations" / "quantdesk" / "export_snapshot.py")
qd_export = importlib.util.module_from_spec(_spec)
sys.modules["qd_export"] = qd_export
_spec.loader.exec_module(qd_export)


def _row(t, rank, score, index="sp500", held=False, agree=0):
    return {"ticker": t, "name": t + " Inc", "index": index, "sector": "Tech", "industry": "Software",
            "rank": rank, "n": 4, "score": score, "untested": False, "held": held, "agree": agree,
            "scores": {"ensemble": score, "mlp": score, "ridge": score, "ltr": 50, "lgb": 50, "logit": 50, "combo": 60},
            "rank_prev": rank, "rank_week": rank, "groups": {"Momentum": 1.0}, "exp_rel": 0.001, "p_beat": 0.5,
            "q10": -0.1, "q90": 0.1, "mcap": 1e9, "fund": {"next_earnings": "2027-01-28"}}


def make_qd(tmp: Path) -> Path:
    src = tmp / "QuantDesk"
    (src / "data").mkdir(parents=True)
    rows = [_row("AAA", 1, 99, agree=5), _row("BBB", 2, 60, held=True), _row("CCC", 3, 30, "sp600"),
            _row("DDD", 4, 2), _row("ZZZ", None, 90, "us")]
    (src / "data" / "latest.json").write_text(json.dumps({
        "as_of": "2026-11-30", "generated_at": "2026-12-02T09:01:28", "horizon_days": 25, "benchmark": "SPY",
        "main_model": "ensemble", "rows": rows, "detail": ["BBB"]}))
    model = {"name": "Ensemble", "rank_ic": 0.028, "ic_t": 3.5, "ic_hit": 0.6, "ic_recent_3y": 0.04, "n_periods": 299,
             "top_decile_excess_ann": 0.06, "bottom_decile_excess_ann": -0.03, "ic_by_year": {"2025": 0.02},
             "portfolio": {"top_n": 50, "sharpe": 0.65, "bench_sharpe": 0.65, "beta": 1.2, "max_dd": -0.67}}
    bands = [{"band": i, "exp_rel": (i - 10) / 1000, "q10": -0.1, "q90": 0.1, "p_beat": 0.45 + i / 400, "n": 100}
             for i in range(20)]
    (src / "data" / "model_report.json").write_text(json.dumps({
        "models": {"ensemble": model}, "start": "1997-03-03", "end": "2026-10-21", "nested": {"mean": 0.03},
        "trained_at": "2026-11-26", "coverage": {"2026": 90}, "real_members": {"2026": 100},
        "live": {"n_days": 25, "independent_periods": 1.0, "holdout_start": "2026-10-09",
                 "rank_ic": {"main": -0.09, "ensemble": -0.12}},
        "forecast": {"model": "ensemble", "start": "2021-10-26", "end": "2026-10-26", "bands": bands}}))
    (src / "config.json").write_text(json.dumps({"sec_contact": "someone@example.com", "portfolios": [{"id": "main"}]}))
    return src


def test_export_keeps_members_only_and_no_personal_fields(tmp_path):
    src = make_qd(tmp_path)
    out = tmp_path / "out"
    snap = qd_export.export(src, out)
    csv_text = (out / "scores.csv").read_text()
    blob = csv_text + (out / "snapshot.json").read_text()
    assert snap["n_scored"] == 4 and "ZZZ" not in csv_text          # "US other" stocks are not exported
    assert "held" not in blob and "example.com" not in blob and "portfolio" not in csv_text
    assert snap["score_bands"]["bands"][19]["score_from"] == 95
    assert snap["validation"]["models"]["ensemble"]["top50_backtest"]["sharpe"] == 0.65


def test_build_adds_metrics_and_section(tmp_path):
    src = make_qd(tmp_path)
    qd_dir = ROOT / "data" / "_test_quantdesk"
    try:
        qd_export.export(src, qd_dir)
        snap = {"generated_at_utc": "2026-12-02T10:00:00Z", "universe": {"watchlist": ["BBB", "SPCE"]},
                "breadth": {"movers": {"gainers": [{"ticker": "DDD"}], "losers": []}}}
        m, sec = quantdesk.build(snap, qd_dir)
        assert m["qd.age_days"] == 2 and m["qd.stale"] == 0
        assert m["qd.BBB.score"] == 60 and m["qd.DDD.score"] == 2 and m["qd.AAA.agree"] == 5
        assert m["qd.BBB.band_exp_rel"] == 0.002                     # score 60 -> band 12 -> (12-10)/1000
        assert sec["watchlist_unscored"] == ["SPCE"] and sec["top_sp500"][0]["ticker"] == "AAA"
        assert [r["ticker"] for r in sec["bottom_sp500"]][0] == "DDD"
        snap["generated_at_utc"] = "2026-12-09T10:00:00Z"
        m, sec = quantdesk.build(snap, qd_dir)
        assert m["qd.stale"] == 1 and sec["stale"]
    finally:
        for p in qd_dir.glob("*"):
            p.unlink()
        qd_dir.rmdir()


def test_build_without_export_is_unavailable(tmp_path):
    (ROOT / "data" / "_empty_qd").mkdir(exist_ok=True)
    try:
        m, sec = quantdesk.build({}, ROOT / "data" / "_empty_qd")
        assert m == {} and sec["available"] is False
    finally:
        (ROOT / "data" / "_empty_qd").rmdir()


def test_page_section(tmp_path):
    from render_report import model_screen
    assert "No QuantDesk export" in model_screen({})
    src = make_qd(tmp_path)
    qd_dir = ROOT / "data" / "_test_quantdesk2"
    try:
        qd_export.export(src, qd_dir)
        _, sec = quantdesk.build({"generated_at_utc": "2026-12-01T10:00:00Z", "universe": {"watchlist": ["BBB"]}}, qd_dir)
    finally:
        for p in qd_dir.glob("*"):
            p.unlink()
        qd_dir.rmdir()
    html = model_screen({"quantdesk": sec})
    assert "Nov 30" in html and "BBB" in html and "Research screen, not a signal" in html
