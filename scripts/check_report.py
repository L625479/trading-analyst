"""Check that a report's citations are real.

Citation syntax used in reports:
  〔R:core-constitution#R1〕               a rule: file id + rule number
  〔D:SPY.sma200=598.21〕                   a data point: metric key = value as written
  〔D:SPY.close=601.2, VIX.close=14.1〕     several data points

Fails (exit 1) when a cited rule/file does not exist, was not loaded this run, or a cited
metric is missing or its value does not match the snapshot. Warns when a judgment line
has no citation.

Usage: python scripts/check_report.py reports/2026/11/2026-11-30_1900.md
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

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


def check(report: str, snap: dict, selection: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    metrics = snap["metrics"]
    dec = {d["id"]: d for d in selection["decisions"]}
    n_r = n_d = 0
    in_gaps = False  # the "rule gaps" section talks about missing rules; don't demand citations there
    for ln, line in enumerate(report.splitlines(), 1):
        if line.startswith("## "):
            in_gaps = "缺口" in line or "gap" in line.lower()
        cites = CITE.findall(line)
        for kind, body in cites:
            if kind == "R":
                for ref in re.split(r"[,，、]\s*", body):
                    n_r += 1
                    fid, _, rule = ref.strip().partition("#")
                    d = dec.get(fid)
                    if not d:
                        errors.append(f"第 {ln} 行：引用了不存在的檔案 `{fid}`")
                    elif not d["load"]:
                        errors.append(f"第 {ln} 行：`{fid}` 這次沒有載入（{d['reason']}），不能引用")
                    elif rule and rule not in d["rules"]:
                        errors.append(f"第 {ln} 行：`{fid}` 沒有規則 {rule}（有：{', '.join(d['rules']) or '無'}）")
                    elif not d["use"] and LEVEL.search(line):
                        errors.append(f"第 {ln} 行：`{fid}` 只能當背景（{d['reason']}），不能據以給價位")
            else:
                for item in re.split(r"[,，、;；]\s*", body):
                    n_d += 1
                    key, eq, val = item.strip().partition("=")
                    key = key.strip()
                    if key not in metrics:
                        errors.append(f"第 {ln} 行：數據 `{key}` 不在這次的快照裡")
                    elif eq and not value_matches(val, metrics[key]):
                        errors.append(f"第 {ln} 行：`{key}` 寫 {val.strip()}，快照是 {metrics[key]}")
        plain = CITE.sub("", line)
        if in_gaps or line.lstrip().startswith(("|", "#", ">")):
            continue
        if STANCE.search(plain) and not any(k == "R" for k, _ in cites):
            warnings.append(f"第 {ln} 行：有多空／操作判斷但沒有引用規則：{plain.strip()[:60]}")
        if LEVEL.search(plain) and re.search(r"\d", plain) and not any(k == "D" for k, _ in cites):
            warnings.append(f"第 {ln} 行：有價位但沒有引用數據：{plain.strip()[:60]}")
    if n_r == 0:
        errors.append("整份報告沒有任何規則引用 〔R:…〕")
    if n_d == 0:
        errors.append("整份報告沒有任何數據引用 〔D:…〕")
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
