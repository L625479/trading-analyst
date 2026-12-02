"""Load the knowledge base, decide which files apply to this snapshot, and build the briefing.

Usage:
  python scripts/select_knowledge.py                 # writes data/briefing.md + data/selection.json
  python scripts/select_knowledge.py --list-metrics  # print every metric a trigger can use
"""
from __future__ import annotations

import ast
import operator as op
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "knowledge"
TIERS = ("core", "situational", "one-off")
TIER_RANK = {"core": 0, "situational": 1, "one-off": 2}
RULE_RE = re.compile(r"^###\s+(R\d+)\b\s*(.*)$", re.M)
# Research reports use numbered sections ("## 5. 思考模式", "### 7.1 …") instead of R-rules;
# they are citable as #§5, #§7.1.
SECTION_RE = re.compile(r"^#{2,3}\s+(\d+(?:\.\d+)?)[.、\s]\s*(.*)$", re.M)


@dataclass
class Doc:
    path: Path
    meta: dict
    body: str
    rules: dict = field(default_factory=dict)  # "R1" -> title

    @property
    def id(self):
        return str(self.meta.get("id") or self.path.stem)

    @property
    def tier(self):
        return self.meta.get("tier")

    @property
    def status(self):
        return str(self.meta.get("status", "active")).lower()


def parse(path: Path) -> Doc:
    text = path.read_text(encoding="utf-8")
    meta, body = {}, text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            meta = yaml.safe_load(text[3:end]) or {}
            body = text[end + 4:].lstrip("\n")
    doc = Doc(path, meta, body)
    doc.rules = {m.group(1): m.group(2).strip() for m in RULE_RE.finditer(body)}
    doc.rules.update({f"§{m.group(1)}": m.group(2).strip() for m in SECTION_RE.finditer(body)})
    return doc


def load_all() -> tuple[list[Doc], list[str]]:
    docs, problems = [], []
    seen = {}
    for p in sorted(KB.rglob("*.md")):
        if p.name == "README.md" or "_templates" in p.parts:
            continue
        try:
            d = parse(p)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{p.relative_to(ROOT)}: frontmatter could not be parsed ({e})")
            continue
        rel = p.relative_to(ROOT)
        if d.tier not in TIERS:
            folder = p.parent.name
            if folder in TIERS:
                d.meta["tier"] = folder
                problems.append(f"{rel}: no tier given; treated as {folder} from its folder")
            else:
                problems.append(f"{rel}: tier must be core / situational / one-off; skipped")
                continue
        if d.id in seen:
            problems.append(f"{rel}: id `{d.id}` duplicates {seen[d.id]}; skipped")
            continue
        seen[d.id] = rel
        docs.append(d)
    return docs, problems


# ------------------------------------------------------------------ safe trigger evaluation
_BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv}
_CMP = {ast.Gt: op.gt, ast.GtE: op.ge, ast.Lt: op.lt, ast.LtE: op.le, ast.Eq: op.eq, ast.NotEq: op.ne}


class Unknown(Exception):
    """A metric used by the trigger is missing from this snapshot."""


def _name(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_name(node.value)}.{node.attr}"
    raise ValueError("unsupported syntax")


def evaluate(expr: str, metrics: dict) -> tuple[bool, dict]:
    """Evaluate a trigger like "VIX.close > 30 and SPY.dd_52w < -0.1".

    Returns (result, {metric: value used}). Raises Unknown when a metric is missing,
    ValueError on unsupported syntax. Only arithmetic, comparisons and and/or/not.
    """
    used: dict = {}
    tree = ast.parse(expr.strip(), mode="eval")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not ev(n.operand)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            for o, c in zip(n.ops, n.comparators):
                if type(o) not in _CMP:
                    raise ValueError("unsupported comparison")
                right = ev(c)
                if not _CMP[type(o)](left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, (ast.Name, ast.Attribute)):
            key = _name(n)
            if key not in metrics or metrics[key] is None:
                raise Unknown(key)
            used[key] = metrics[key]
            return metrics[key]
        raise ValueError(f"unsupported syntax: {ast.dump(n)[:60]}")

    return bool(ev(tree)), used


# ------------------------------------------------------------------ selection
def _as_date(x):
    if x in (None, ""):
        return None
    if isinstance(x, date):
        return x
    try:
        return date.fromisoformat(str(x))
    except ValueError:
        return None


def select(docs: list[Doc], snap: dict, today: date | None = None) -> list[dict]:
    """One decision per doc: {id, tier, path, load, use, reason, ...}.

    load = text goes into the briefing; use = may drive judgments and levels.
    """
    today = today or date.today()
    metrics = snap.get("metrics", {})
    universe = snap.get("universe", {})
    relevant_tickers = set(universe.get("watchlist", []))
    br = snap.get("breadth") or {}
    for side in (br.get("movers") or {}).values():
        relevant_tickers |= {r["ticker"] for r in side}
    relevant_sectors = set(universe.get("sectors", {}))

    out = []
    for d in docs:
        rec = {"id": d.id, "tier": d.tier, "title": d.meta.get("title", d.id), "path": str(d.path.relative_to(ROOT)),
               "priority": d.meta.get("priority", 50), "updated": str(d.meta.get("updated") or ""),
               "rules": list(d.rules), "load": False, "use": False, "reason": ""}
        expires = _as_date(d.meta.get("expires"))
        expired = bool(expires and expires < today)
        if d.status == "retired":
            rec["reason"] = "retired (status: retired)"
        elif d.status == "draft":
            rec["reason"] = "draft (status: draft), not used"
        elif d.tier == "core":
            rec.update(load=True, use=True, reason="core rule, always loaded")
        elif d.tier == "situational":
            trig = str(d.meta.get("trigger") or "").strip()
            if not trig:
                rec["reason"] = "no trigger, so it cannot tell when the file applies"
            elif trig.lower() == "always":
                rec.update(load=True, use=True, reason="trigger: always")
            else:
                try:
                    hit, used = evaluate(trig, metrics)
                    vals = ", ".join(f"{k}={v}" for k, v in used.items())
                    rec["trigger"], rec["trigger_values"] = trig, used
                    if hit:
                        rec.update(load=True, use=True, reason=f"triggered: `{trig}` ({vals})")
                    else:
                        rec["reason"] = f"not triggered: `{trig}` ({vals})"
                except Unknown as e:
                    rec["reason"] = f"cannot evaluate: missing data `{e}`"
                except (SyntaxError, ValueError) as e:
                    rec["reason"] = f"trigger syntax error: {e}"
        elif d.tier == "one-off":
            ap = d.meta.get("applies_to") or {}
            tick = {str(t).upper() for t in ap.get("tickers") or []}
            secs = {str(s).upper() for s in ap.get("sectors") or []}
            hit_t = tick & {t.upper() for t in relevant_tickers}
            hit_s = secs & {s.upper() for s in relevant_sectors}
            if not tick and not secs:
                rec["reason"] = "no applies_to (tickers / sectors), so it cannot tell when the file is relevant"
            elif hit_t or hit_s:
                why = ", ".join(sorted(hit_t | hit_s))
                if expired:
                    rec.update(load=True, use=False, reason=f"relevant ({why}) but expired on {expires}: background only, no levels may be based on it")
                else:
                    rec.update(load=True, use=True, reason=f"relevant tickers: {why}")
            else:
                rec["reason"] = "none of its tickers are in this report"
        rec["expired"] = expired
        out.append(rec)
    out.sort(key=lambda r: (TIER_RANK.get(r["tier"], 9), -int(r["priority"] or 0), r["id"]))
    return out


def briefing(docs: list[Doc], decisions: list[dict], problems: list[str]) -> str:
    by_id = {d.id: d for d in docs}
    lines = ["# Rule files loaded this run (by tier)", ""]
    lines.append("| Tier | id | Title | Loaded | May drive judgments | Reason |")
    lines.append("|---|---|---|---|---|---|")
    for r in decisions:
        lines.append(f"| {r['tier']} | `{r['id']}` | {r['title']} | {'✅' if r['load'] else '—'} | "
                     f"{'✅' if r['use'] else '—'} | {r['reason']} |")
    if problems:
        lines += ["", "## Knowledge-base format problems (mention them in the report)", *[f"- {p}" for p in problems]]
    for r in decisions:
        if not r["load"]:
            continue
        d = by_id[r["id"]]
        flag = "" if r["use"] else " (⚠ background only: no levels or position sizes may be based on it)"
        lines += ["", "---", "", f"## 〔{d.id}〕{r['title']} | {d.tier}{flag}",
                  f"_File: {r['path']} | Updated: {r['updated'] or 'not set'} | Rules: {', '.join(d.rules) or 'no numbered rules'}_", "",
                  d.body.strip()]
    return "\n".join(lines) + "\n"
