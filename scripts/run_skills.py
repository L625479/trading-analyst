"""Run the user's wired-in trading skills and add their results to the snapshot.

Reads config/skills.yaml. For every `mode: auto` skill it runs the skill's own script from
.claude/skills/<name>/ (unchanged third-party code), keeps the full JSON output in
data/skills/<name>.json, and adds:
  snap["skills"]                  status, data date, headline and summary for every wired skill
  snap["metrics"]["skill.<key>.*"] headline numbers, citable as 〔D:skill.macro_regime.score=59.4〕

A skill that fails (blocked host, bad data) never stops the run: it is marked `failed`, the
reason goes to snap["errors"], and the report must say "data insufficient" for it.

Exposure or allocation suggestions printed by skills are deliberately NOT turned into metrics:
the user's own rule (core-exposure) sets exposure.

Usage: python scripts/run_skills.py [--snapshot data/latest.json] [--only name,...]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / ".claude" / "skills"
TIMEOUT = 240


def load_config(path: Path = ROOT / "config" / "skills.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["skills"]


def _num(x):
    try:
        return round(float(x), 4)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------ per-skill headline extractors
# Each returns (metrics, summary, as_of). Metrics keys are relative (prefixed with skill.<key>.).
def ex_macro_regime(d: dict):
    comp, reg = d.get("composite", {}), d.get("regime", {})
    m = {"score": _num(comp.get("composite_score")), "signaling": comp.get("signaling_components"),
         "regime": reg.get("current_regime"), "confidence": reg.get("confidence"),
         "transition": (reg.get("transition_probability") or {}).get("level")}
    for name, c in (d.get("components") or {}).items():
        if isinstance(c, dict) and c.get("data_available"):
            m[f"{name}_score"] = _num(c.get("score"))
    dates = [c.get("current_date") for c in (d.get("components") or {}).values() if isinstance(c, dict) and c.get("current_date")]
    summary = {"headline": f"{reg.get('regime_label', reg.get('current_regime'))} regime ({reg.get('confidence')} confidence); "
                           f"transition score {comp.get('composite_score')}/100, {comp.get('zone')}",
               "zone": comp.get("zone"), "regime_description": reg.get("regime_description"),
               "components": {k: {"score": v.get("score"), "signal": v.get("signal")}
                              for k, v in (d.get("components") or {}).items() if isinstance(v, dict)},
               "data_mode": (d.get("metadata") or {}).get("data_mode")}
    return m, summary, max(dates) if dates else None


def ex_uptrend(d: dict):
    comp, cs = d.get("composite", {}), d.get("components", {})
    mb = cs.get("market_breadth", {})
    m = {"score": _num(comp.get("composite_score")), "zone": comp.get("zone"),
         "ratio": _num(mb.get("ratio")), "ratio_ma10": _num(mb.get("ma_10")), "trend": mb.get("trend")}
    for name, c in cs.items():
        if isinstance(c, dict) and c.get("data_available", True) and c.get("score") is not None:
            m[f"{name}_score"] = _num(c.get("score"))
    summary = {"headline": f"{mb.get('ratio_pct')}% of US stocks in an uptrend ({mb.get('trend')}); "
                           f"breadth score {comp.get('composite_score')}/100, {comp.get('zone')}",
               "components": {k: {"score": v.get("score"), "signal": v.get("signal")} for k, v in cs.items() if isinstance(v, dict)},
               "not_used": {"exposure_guidance": comp.get("exposure_guidance")}}
    return m, summary, (d.get("metadata") or {}).get("latest_data_date")


def ex_sector(d: dict):
    g, cyc, tr = d.get("groups", {}), d.get("cycle_phase", {}), d.get("trends", {})
    rank = d.get("ranking") or []
    m = {"cycle_phase": cyc.get("phase"), "cycle_confidence": cyc.get("confidence"),
         "cyclical_avg": _num(g.get("cyclical_avg")), "defensive_avg": _num(g.get("defensive_avg")),
         "regime": g.get("regime"), "uptrend_count": tr.get("uptrend_count"), "downtrend_count": tr.get("downtrend_count")}
    for r in rank:
        m[f"ratio.{re.sub(r'[^A-Za-z]+', '_', r['sector']).strip('_').lower()}"] = _num(r.get("ratio"))
    top = ", ".join(f"{r['sector']} {r.get('ratio_pct')}%" for r in rank[:3])
    summary = {"headline": f"Cycle phase {cyc.get('phase')} ({cyc.get('confidence')} confidence); leaders: {top}",
               "ranking": [{k: r.get(k) for k in ("rank", "sector", "ratio_pct", "trend", "status")} for r in rank],
               "overbought": [o.get("sector") for o in d.get("overbought") or []],
               "oversold": [o.get("sector") for o in d.get("oversold") or []],
               "evidence": cyc.get("evidence")}
    return m, summary, ((d.get("meta") or {}).get("freshness") or {}).get("date")


def ex_breadth_score(d: dict):
    comp = d.get("composite", d)
    m = {"score": _num(comp.get("composite_score")), "zone": comp.get("zone")}
    for name, c in (d.get("components") or {}).items():
        if isinstance(c, dict) and c.get("score") is not None:
            m[f"{name}_score"] = _num(c.get("score"))
    summary = {"headline": f"Breadth health {comp.get('composite_score')}/100, {comp.get('zone')}",
               "not_used": {"exposure_guidance": comp.get("exposure_guidance")}}
    as_of = (d.get("metadata") or {}).get("latest_data_date") or (d.get("data_provenance") or {}).get("as_of")
    return m, summary, as_of


EXTRACT = {"macro_regime": ex_macro_regime, "uptrend": ex_uptrend, "sector": ex_sector, "breadth_score": ex_breadth_score}


# ------------------------------------------------------------ running
def blocked_host(text: str) -> str | None:
    m = re.search(r"host='([^']+)'.{0,300}?(?:403|no rule or network setting allows)", text, re.S)
    if m:
        return m.group(1)
    if "no rule or network setting allows this host" in text:
        return "unknown host"
    return None


def run_one(name: str, cfg: dict, out_dir: Path) -> tuple[dict | None, str | None]:
    """Run a skill script; return (parsed JSON output, error)."""
    sdir = SKILLS_DIR / name
    if not (sdir / "SKILL.md").exists():
        return None, f"skill folder .claude/skills/{name} is missing"
    out_dir.mkdir(parents=True, exist_ok=True)
    args = [a.replace("{out}", str(out_dir)) for a in cfg["cmd"]]
    args[0] = str(sdir / args[0])
    try:
        p = subprocess.run([sys.executable, *args], cwd=out_dir, capture_output=True, text=True, timeout=TIMEOUT,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return None, f"timed out after {TIMEOUT}s"
    text = (p.stdout or "") + "\n" + (p.stderr or "")
    host = blocked_host(text)
    if host:
        return None, f"network host not allowed: {host} (add it to the cloud environment's allowed hosts)"
    data = None
    if cfg.get("json_glob"):
        files = sorted(glob.glob(str(out_dir / cfg["json_glob"])))
        if files:
            data = json.loads(Path(files[-1]).read_text(encoding="utf-8"))
    else:
        try:
            data = json.loads(p.stdout[p.stdout.index("{"):])
        except ValueError:
            data = None
    if data is None:
        tail = [ln for ln in text.strip().splitlines() if ln.strip()][-1:] or ["no output"]
        return None, f"exit {p.returncode}: {tail[0][:200]}"
    return data, None


def build(config: dict, results: dict) -> tuple[dict, dict, list[str]]:
    """results: name -> (data, error) for auto skills. Returns (section, metrics, errors)."""
    section, metrics, errors = {}, {}, []
    for name, cfg in config.items():
        item = {"key": cfg["key"], "mode": cfg["mode"], "role": cfg.get("role", ""), "section": cfg.get("section", []),
                "status": "available", "as_of": None, "headline": None, "summary": {}, "error": None}
        if cfg["mode"] == "auto":
            data, err = results.get(name, (None, "not run"))
            if err:
                item.update(status="failed", error=err)
                errors.append(f"skill {name}: {err}")
            else:
                try:
                    m, summary, as_of = EXTRACT[cfg["key"]](data)
                except Exception as e:  # noqa: BLE001 - third-party output can change shape
                    item.update(status="failed", error=f"unexpected output: {e}")
                    errors.append(f"skill {name}: unexpected output: {e}")
                else:
                    item.update(status="ok", as_of=as_of, headline=summary.pop("headline", None), summary=summary)
                    for k, v in m.items():
                        if v is not None:
                            metrics[f"skill.{cfg['key']}.{k}"] = v
        section[name] = item
    return section, metrics, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "latest.json"))
    ap.add_argument("--only", default="", help="comma-separated skill names")
    a = ap.parse_args()
    config = load_config()
    only = {s for s in a.only.split(",") if s}
    keep = ROOT / "data" / "skills"
    keep.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, cfg in config.items():
        if cfg["mode"] != "auto" or (only and name not in only):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            data, err = run_one(name, cfg, Path(tmp))
        results[name] = (data, err)
        if data is not None:
            (keep / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"   {name}: {'ok' if err is None else 'FAILED - ' + err}")
    section, metrics, errors = build(config, results)
    snap_p = Path(a.snapshot)
    if snap_p.exists():
        snap = json.loads(snap_p.read_text(encoding="utf-8"))
        snap.setdefault("metrics", {}).update(metrics)
        snap["skills"] = {"generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "items": section}
        snap.setdefault("errors", []).extend(errors)
        snap_p.write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for e in errors:
        print(f"WARNING: {e}")
    ok = sum(1 for s in section.values() if s["status"] == "ok")
    n_auto = sum(1 for s in section.values() if s["mode"] == "auto")
    print(f"== skills: {ok}/{n_auto} auto skills ok, {len(metrics)} skill.* metrics added")


if __name__ == "__main__":
    main()
