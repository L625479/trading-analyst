"""Wired-in trading skills: config, runner output -> snapshot, citations, page (offline)."""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fixture  # noqa: E402
from check_report import check  # noqa: E402
from knowledge import load_all, select  # noqa: E402
from render_report import render  # noqa: E402
from run_skills import EXTRACT, SKILLS_DIR, blocked_host, build, load_config  # noqa: E402
from sync_skills import SECRET  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# Trimmed copies of the shapes the skills' scripts write (values are made up).
MACRO = {"metadata": {"data_mode": "yfinance_only"},
         "composite": {"composite_score": 59.4, "zone": "Transition Zone (Preparing)", "signaling_components": 6},
         "regime": {"current_regime": "contraction", "regime_label": "Contraction", "confidence": "high",
                    "transition_probability": {"level": "high"}},
         "components": {"concentration": {"score": 70, "signal": "x", "data_available": True, "current_date": "2026-12-01"},
                        "yield_curve": {"score": 57, "signal": "y", "data_available": True, "current_date": "2026-11-28"}}}
UPTREND = {"metadata": {"latest_data_date": "2026-12-01"},
           "composite": {"composite_score": 34.1, "zone": "Cautious", "exposure_guidance": "Defensive (30-60%)"},
           "components": {"market_breadth": {"score": 16, "signal": "weak", "ratio": 0.1529, "ratio_pct": 15.3,
                                             "ma_10": 0.131, "trend": "down", "data_available": True}}}
SECTOR = {"meta": {"freshness": {"date": "2026-12-01"}},
          "groups": {"cyclical_avg": 0.1827, "defensive_avg": 0.1327, "regime": "balanced"},
          "cycle_phase": {"phase": "mid", "confidence": "low", "evidence": []},
          "ranking": [{"rank": 1, "sector": "Communication Services", "ratio": 0.2692, "ratio_pct": 26.9, "trend": "Down"}],
          "overbought": [], "oversold": [{"sector": "Utilities"}], "trends": {"uptrend_count": 5, "downtrend_count": 6}}


def _results():
    return {"macro-regime-detector": (MACRO, None), "uptrend-analyzer": (UPTREND, None), "sector-analyst": (SECTOR, None),
            "market-breadth-analyzer": (None, "network host not allowed: tradermonty.github.io")}


def test_config_matches_skill_folders():
    cfg = load_config()
    assert cfg, "config/skills.yaml lists no skills"
    for name, c in cfg.items():
        assert (SKILLS_DIR / name / "SKILL.md").exists(), name
        assert c["mode"] in {"auto", "check", "method"}
        if c["mode"] == "auto":
            assert (SKILLS_DIR / name / c["cmd"][0]).exists(), name
            assert c["key"] in EXTRACT, name
    assert len({c["key"] for c in cfg.values()}) == len(cfg)
    # every wired skill is described for the analyst
    guide = (ROOT / "prompts" / "SKILLS.md").read_text(encoding="utf-8")
    assert all(f"`{n}`" in guide for n in cfg)


def test_build_adds_metrics_but_not_exposure_advice():
    section, metrics, errors = build(load_config(), _results())
    assert metrics["skill.macro_regime.score"] == 59.4
    assert metrics["skill.macro_regime.regime"] == "contraction"
    assert metrics["skill.uptrend.ratio"] == 0.1529
    assert metrics["skill.sector.ratio.communication_services"] == 0.2692
    assert not any("exposure" in k for k in metrics)
    assert section["uptrend-analyzer"]["summary"]["not_used"]["exposure_guidance"].startswith("Defensive")
    assert section["macro-regime-detector"]["as_of"] == "2026-12-01"
    assert section["market-breadth-analyzer"]["status"] == "failed"
    assert section["us-stock-analysis"]["status"] == "available"
    assert errors == ["skill market-breadth-analyzer: network host not allowed: tradermonty.github.io"]


def test_blocked_host_is_named():
    txt = ("HTTPSConnectionPool(host='tradermonty.github.io', port=443): ... Tunnel connection failed: "
           "403 Forbidden (agent proxy: no rule or network setting allows this host)")
    assert blocked_host(txt) == "tradermonty.github.io"
    assert blocked_host("all fine") is None


def _snap_and_sel():
    snap = fixture.snapshot()
    section, metrics, _ = build(load_config(), _results())
    snap["metrics"].update(metrics)
    snap["skills"] = {"items": section}
    docs, problems = load_all()
    return snap, {"decisions": select(docs, snap), "problems": problems}


def test_check_report_skill_citations():
    snap, sel = _snap_and_sel()
    base = "# T\n\n## 2. Market view\n- **Stance:** neutral〔R:core-constitution#R1〕〔D:SPY.close={c}〕\n".format(
        c=snap["metrics"]["SPY.close"])
    ok = base + "- Breadth is thin〔D:skill.uptrend.ratio=15.29%〕〔S:uptrend-analyzer, us-stock-analysis〕\n"
    errors, _ = check(ok, snap, sel)
    assert errors == []
    bad = base + "- x〔S:market-breadth-analyzer〕〔S:vcp-screener〕〔D:skill.uptrend.ratio=0.5〕\n"
    errors, _ = check(bad, snap, sel)
    assert any("failed this run" in e for e in errors)
    assert any("not wired" in e and "vcp-screener" in e for e in errors)
    assert any("skill.uptrend.ratio" in e for e in errors)
    # a skill citation does not count as a rule citation for a stance
    _, warnings = check(base + "- Stay bullish〔S:sector-analyst〕\n", snap, sel)
    assert any("without a rule citation" in w for w in warnings)


def test_page_lists_skills_and_marks_cited():
    snap, sel = _snap_and_sel()
    report = ("# T\n\n> c〔R:core-constitution#R1〕\n\n## 2. Market view\n- **Stance:** neutral〔R:core-constitution#R1〕\n"
              "- Regime〔D:skill.macro_regime.score=59.4〕 and stocks〔S:us-stock-analysis〕\n")
    page = render(report, snap, sel)
    assert "Skills this run" in page
    assert 'class="c s"' in page
    assert page.count("Cited in report") == 2  # macro-regime-detector (via its metric) and us-stock-analysis
    assert "tradermonty.github.io" in page  # the failed skill shows why
    assert "Contraction regime" in page


def test_secret_pattern_ignores_placeholders():
    assert SECRET.search('FMP_API_KEY = "abcdefghijklmnopqrstuvwxyz123456"')
    assert not SECRET.search('api_key = os.getenv("FMP_API_KEY")')
    assert not SECRET.search('--api-key YOUR_KEY')
    for p in SKILLS_DIR.rglob("*"):
        if p.is_file() and p.suffix in {".py", ".md", ".json", ".yaml", ".txt"}:
            assert not SECRET.search(p.read_text(encoding="utf-8", errors="ignore")), p


def test_skill_folders_have_no_big_or_junk_files():
    for p in SKILLS_DIR.rglob("*"):
        assert "__pycache__" not in p.parts and p.suffix != ".pyc", p
        if p.is_file():
            assert p.stat().st_size < 300_000, p


def test_runbook_points_to_skills():
    rb = (ROOT / "prompts" / "RUNBOOK.md").read_text(encoding="utf-8")
    assert "prompts/SKILLS.md" in rb and "〔S:" in rb
    assert "run_skills.py" in (ROOT / "scripts" / "run.sh").read_text(encoding="utf-8")
    assert yaml.safe_load((ROOT / "config" / "skills.yaml").read_text(encoding="utf-8"))
