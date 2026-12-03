"""Load every rule file and write the analyst's briefing.

Writes data/briefing.md (a table of all rules with scope, "applies when" and today's condition
check, then the full text of every active rule) and data/selection.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from knowledge import ROOT, briefing, load_all, select  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "latest.json"))
    ap.add_argument("--list-metrics", action="store_true")
    args = ap.parse_args()
    snap = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    if args.list_metrics:
        for k, v in sorted(snap["metrics"].items()):
            print(f"{k} = {v}")
        return
    docs, problems = load_all()
    decisions = select(docs, snap)
    (ROOT / "data" / "briefing.md").write_text(briefing(docs, decisions, problems), encoding="utf-8")
    (ROOT / "data" / "selection.json").write_text(
        json.dumps({"decisions": decisions, "problems": problems}, ensure_ascii=False, indent=1, default=str),
        encoding="utf-8")
    for r in decisions:
        mark = "USE " if r["use"] else ("BACK" if r["load"] else "skip")
        cond = f" | condition {r['condition_note']}" if r.get("condition") else ""
        print(f"[{mark}] {r['id']:<26} {','.join(r['scope']) or '?':<22} {r['reason']}{cond}")
    for p in problems:
        print(f"WARNING: {p}")


if __name__ == "__main__":
    main()
