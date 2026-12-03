"""Check that a report's citations are real.

Citation syntax used in reports:
  〔R:core-constitution#R1〕               a rule: file id + rule number
  〔D:SPY.sma200=598.21〕                   a data point: metric key = value as written
  〔D:SPY.close=601.2, VIX.close=14.1〕     several data points

Fails (exit 1) when a cited rule/file does not exist, was not loaded this run, or a cited
metric is missing or its value does not match the snapshot. Warns when a judgment line
has no citation, and when section 7 (rule conflicts and gaps) does not say, for every active
rule, whether it was consulted or judged not applicable.
Section 8 (KOL views): every line must name a KOL and link a URL that this run's snapshot (`kol`)
actually collected; a stance must be bullish / bearish / neutral / uncertain.

Usage: python scripts/check_report.py reports/2026/11/2026-11-30_1900.md
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kol_report import KOL_LINE, STANCES, is_kol_heading, kol_section  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CITE = re.compile(r"〔([RD]):([^〕]+)〕")
STANCE = re.compile(r"偏多|偏空|中性偏|看多|看空|立場|加碼|減碼|買進|賣出|續抱|觀望|\b[Ss]tance\b|[Bb]ullish|[Bb]earish"
                    r"|\b(?:[Bb]uy|[Ss]ell|[Tt]rim|[Aa]dd to|[Rr]educe)\b")
LEVEL = re.compile(r"支撐|壓力|停損|目標價|進場區|買進區|價位|[Ss]upport|[Rr]esistance|[Ss]top\b|[Ss]top-loss|[Tt]arget price"
                   r"|[Ee]ntry zone")


def _close(a: float, b: float) -> bool:
    if b == 0:
        return abs(a) < 1e-6
    return abs(a - b) <= max(abs(b) * 0.005, 0.011)


def value_matches(written: str, actual) -> bool:
    w = written.strip().replace(",", "").replace("$", "")
    pct = w.endswith("%")
    w = w.rstrip("%")
    try:
        x = float(w)
    except ValueError:
        return str(actual) == written.strip()
    a = float(actual)
    if pct:
        return _close(x, a * 100) or _close(x, a)
    return _close(x, a) or _close(x, a * 100)


def relevance_warnings(report: str, dec: dict) -> list[str]:
    """Every loaded rule must be named in section 7 as consulted or not applicable.

    Only checked when the report has a rule-gaps section (short test snippets don't)."""
    sec, inside, seen = [], False, False
    for line in report.splitlines():
        if line.startswith("## "):
            inside = "缺口" in line or "gap" in line.lower()
            seen |= inside
            continue
        if inside:
            sec.append(line)
    if not seen:
        return []
    text = "\n".join(sec)
    missing = [i for i, d in dec.items() if d["load"] and not re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", text)]
    if not missing:
        return []
    return [f"section 7 does not say whether these active rules were consulted or not applicable: {', '.join(missing)}"]


def kol_check(report: str, snap: dict) -> tuple[list[str], list[str]]:
    """Section 8 may only show statements this run collected (no KOL quotes from memory)."""
    errors, warnings = [], []
    body = kol_section(report)
    if not body:
        return errors, warnings
    people = {p["name"].lower(): p for p in ((snap.get("kol") or {}).get("people") or [])}
    for ln, line in body:
        if not re.match(r"^\s*[-*]\s+\*\*", line):
            continue
        m = KOL_LINE.match(line)
        if not m:
            warnings.append(f"line {ln}: KOL line not in the format "
                            "`- **Name** | stance | topic | time | [source](url) | summary`: {line.strip()[:60]}")
            continue
        name, url = m["name"].strip(), m["url"].strip()
        p = people.get(name.lower())
        if p is None:
            errors.append(f"line {ln}: `{name}` has no statement in this run's snapshot (kol.people)")
            continue
        item = next((i for i in p["items"] if i["url"] == url), None)
        if item is None:
            errors.append(f"line {ln}: the link for `{name}` is not one this run collected")
        elif m["time"].strip() not in (item["published_et"], item["published_et"].replace(" ET", "")):
            warnings.append(f"line {ln}: time for `{name}` is {m['time'].strip()}, snapshot has {item['published_et']}")
        if m["stance"].lower() not in STANCES:
            errors.append(f"line {ln}: KOL stance must be one of {', '.join(STANCES)}, not `{m['stance']}`")
    return errors, warnings


def check(report: str, snap: dict, selection: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    metrics = snap["metrics"]
    dec = {d["id"]: d for d in selection["decisions"]}
    n_r = n_d = 0
    in_gaps = False  # the "rule gaps" section talks about missing rules; don't demand citations there
    in_kol = False   # section 8 reports other people's stances, not the report's own (checked by kol_check)
    for ln, line in enumerate(report.splitlines(), 1):
        if line.startswith("## "):
            in_gaps = "缺口" in line or "gap" in line.lower()
            in_kol = is_kol_heading(line)
        cites = CITE.findall(line)
        for kind, body in cites:
            if kind == "R":
                for ref in re.split(r"[,，、]\s*", body):
                    n_r += 1
                    fid, _, rule = ref.strip().partition("#")
                    d = dec.get(fid)
                    if not d:
                        errors.append(f"line {ln}: cites a file that does not exist: `{fid}`")
                    elif not d["load"]:
                        errors.append(f"line {ln}: `{fid}` was not loaded this run ({d['reason']}), so it cannot be cited")
                    elif rule and rule not in d["rules"]:
                        errors.append(f"line {ln}: `{fid}` has no rule {rule} (it has: {', '.join(d['rules']) or 'none'})")
                    elif not d["use"] and LEVEL.search(line):
                        errors.append(f"line {ln}: `{fid}` is background only ({d['reason']}); no levels may be based on it")
            else:
                for item in re.split(r"[,，、;；]\s*", body):
                    n_d += 1
                    key, eq, val = item.strip().partition("=")
                    key = key.strip()
                    if key not in metrics:
                        errors.append(f"line {ln}: metric `{key}` is not in this run's snapshot")
                    elif eq and not value_matches(val, metrics[key]):
                        errors.append(f"line {ln}: `{key}` written as {val.strip()}, snapshot has {metrics[key]}")
        plain = CITE.sub("", line)
        if in_gaps or in_kol or line.lstrip().startswith(("|", "#", ">")):
            continue
        if STANCE.search(plain) and not any(k == "R" for k, _ in cites):
            warnings.append(f"line {ln}: stance or action without a rule citation: {plain.strip()[:60]}")
        if LEVEL.search(plain) and re.search(r"\d", plain) and not any(k == "D" for k, _ in cites):
            warnings.append(f"line {ln}: price level without a data citation: {plain.strip()[:60]}")
    warnings += relevance_warnings(report, dec)
    ke, kw = kol_check(report, snap)
    errors += ke
    warnings += kw
    if n_r == 0:
        errors.append("the report has no rule citation 〔R:…〕 at all")
    if n_d == 0:
        errors.append("the report has no data citation 〔D:…〕 at all")
    return errors, warnings


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    report = Path(sys.argv[1]).read_text(encoding="utf-8")
    snap = json.loads((ROOT / "data" / "latest.json").read_text(encoding="utf-8"))
    selection = json.loads((ROOT / "data" / "selection.json").read_text(encoding="utf-8"))
    errors, warnings = check(report, snap, selection)
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"== {len(errors)} errors, {len(warnings)} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
