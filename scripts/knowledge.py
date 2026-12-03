"""Load the knowledge base (one flat set of rules) and build the analyst's briefing.

There are no tiers. Every rule file with `status: active` is loaded in full on every run; the
analyst decides which ones matter for each judgment, using each rule's `scope` and
`applies_when` lines, and says in the report which rules it consulted and which it judged not
applicable. A rule's optional `condition` is checked against the snapshot and shown as a hint.

Usage:
  python scripts/select_knowledge.py                 # writes data/briefing.md + data/selection.json
  python scripts/select_knowledge.py --list-metrics  # print every metric a condition can use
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
RULES_DIR = KB / "rules"
# What a rule is about. The analyst uses these to decide relevance; meanings in knowledge/README.md.
SCOPES = ("all", "macro", "market", "exposure", "sector", "stock", "position", "flow", "volatility")
RULE_RE = re.compile(r"^###\s+(R\d+)\b\s*(.*)$", re.M)
# Research reports use numbered sections ("## 5. 思考模式", "### 7.1 …") instead of R-rules;
# they are citable as #§5, #§7.1.
SECTION_RE = re.compile(r"^#{2,3}\s+(\d+(?:\.\d+)?)[.、\s]\s*(.*)$", re.M)


def _as_list(x) -> list[str]:
    if x in (None, ""):
        return []
    if isinstance(x, str):
        return [p.strip() for p in re.split(r"[,，、\s]+", x) if p.strip()]
    return [str(v).strip() for v in x if str(v).strip()]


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
    def status(self):
        return str(self.meta.get("status", "active")).lower()

    @property
    def scope(self) -> list[str]:
        return [s.lower() for s in _as_list(self.meta.get("scope"))]

    @property
    def applies_when(self) -> str:
        return str(self.meta.get("applies_when") or "").strip()

    @property
    def condition(self) -> str:
        # `trigger` is the pre-2026-12-03 name; it used to gate loading, now it is only a hint.
        c = self.meta.get("condition", self.meta.get("trigger"))
        c = str(c or "").strip()
        return "" if c.lower() == "always" else c

    @property
    def tickers(self) -> list[str]:
        ap = self.meta.get("applies_to") or {}
        return [t.upper() for t in _as_list(self.meta.get("tickers")) + _as_list(ap.get("tickers"))]

    @property
    def sectors(self) -> list[str]:
        ap = self.meta.get("applies_to") or {}
        return [t.upper() for t in _as_list(self.meta.get("sectors")) + _as_list(ap.get("sectors"))]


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


def format_problems(d: Doc, rel: Path) -> list[str]:
    """Things the user should fix in a rule file. The file is still used."""
    out = []
    if d.status == "retired":
        return out
    if not d.scope:
        out.append(f"{rel}: no `scope` (e.g. `scope: [market, exposure]`); the analyst has to guess what it covers")
    bad = [s for s in d.scope if s not in SCOPES]
    if bad:
        out.append(f"{rel}: unknown scope {', '.join(bad)} (use: {', '.join(SCOPES)})")
    if not d.applies_when:
        out.append(f"{rel}: no `applies_when` (one sentence on when this rule matters)")
    legacy = [k for k in ("tier", "trigger", "applies_to") if k in d.meta]
    if legacy:
        out.append(f"{rel}: old fields {', '.join(legacy)} (tiers were removed 2026-12-03; "
                   "use `condition`, `tickers`, `sectors`; see knowledge/README.md)")
    try:
        d.path.relative_to(RULES_DIR)
    except ValueError:
        out.append(f"{rel}: outside knowledge/rules/; move it there")
    return out


def load_all() -> tuple[list[Doc], list[str]]:
    docs, problems = [], []
    seen = {}
    for p in sorted(KB.rglob("*.md")):
        if p.name == "README.md" or "_templates" in p.parts:
            continue
        rel = p.relative_to(ROOT)
        try:
            d = parse(p)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{rel}: frontmatter could not be parsed ({e})")
            continue
        if d.id in seen:
            problems.append(f"{rel}: id `{d.id}` duplicates {seen[d.id]}; skipped")
            continue
        seen[d.id] = rel
        problems += format_problems(d, rel)
        docs.append(d)
    return docs, problems


# ------------------------------------------------------------------ safe condition evaluation
_BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv}
_CMP = {ast.Gt: op.gt, ast.GtE: op.ge, ast.Lt: op.lt, ast.LtE: op.le, ast.Eq: op.eq, ast.NotEq: op.ne}


class Unknown(Exception):
    """A metric used by the condition is missing from this snapshot."""


def _name(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_name(node.value)}.{node.attr}"
    raise ValueError("unsupported syntax")


def evaluate(expr: str, metrics: dict) -> tuple[bool, dict]:
    """Evaluate a condition like "VIX.close > 30 and SPY.dd_52w < -0.1".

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


def check_condition(expr: str, metrics: dict) -> dict:
    """{condition, condition_met: True/False/None, condition_values, condition_note}."""
    out = {"condition": expr, "condition_met": None, "condition_values": {}, "condition_note": ""}
    if not expr:
        return out
    try:
        hit, used = evaluate(expr, metrics)
        out.update(condition_met=hit, condition_values=used)
        vals = ", ".join(f"{k}={v}" for k, v in used.items())
        out["condition_note"] = f"{'holds' if hit else 'does not hold'}: `{expr}` ({vals})"
    except Unknown as e:
        out["condition_note"] = f"cannot check `{expr}`: missing data `{e}`"
    except (SyntaxError, ValueError) as e:
        out["condition_note"] = f"condition syntax error in `{expr}`: {e}"
    return out


def select(docs: list[Doc], snap: dict, today: date | None = None) -> list[dict]:
    """One record per rule file: {id, path, scope, applies_when, load, use, reason, condition_*...}.

    Every active rule is loaded; the analyst judges relevance. load = full text goes into the
    briefing and the file may be cited; use = may drive judgments and levels (false when expired).
    """
    today = today or date.today()
    metrics = snap.get("metrics", {})
    out = []
    for d in docs:
        rec = {"id": d.id, "title": d.meta.get("title", d.id), "path": str(d.path.relative_to(ROOT)),
               "status": d.status, "scope": d.scope, "applies_when": d.applies_when,
               "tickers": d.tickers, "sectors": d.sectors,
               "priority": d.meta.get("priority", 50), "updated": str(d.meta.get("updated") or ""),
               "rules": list(d.rules), "load": False, "use": False, "reason": ""}
        expires = _as_date(d.meta.get("expires"))
        expired = bool(expires and expires < today)
        rec.update(check_condition(d.condition, metrics))
        if d.status == "retired":
            rec["reason"] = "retired (status: retired)"
        elif d.status == "draft":
            rec["reason"] = "draft (status: draft): not approved yet, not used"
        elif d.status != "active":
            rec["reason"] = f"unknown status `{d.status}`: not used"
        elif expired:
            rec.update(load=True, use=False, reason=f"expired on {expires}: background only, no levels may be based on it")
        else:
            rec.update(load=True, use=True, reason="active")
        rec["expires"] = str(expires or "")
        rec["expired"] = expired
        out.append(rec)
    order = {"active": 0, "draft": 1}
    out.sort(key=lambda r: (not r["load"], order.get(r["status"], 2), -int(r["priority"] or 0), r["id"]))
    return out


def _cond_cell(r: dict) -> str:
    if not r.get("condition"):
        return "—"
    mark = {True: "✅", False: "❌", None: "?"}[r.get("condition_met")]
    return f"{mark} {r['condition_note']}"


def briefing(docs: list[Doc], decisions: list[dict], problems: list[str]) -> str:
    by_id = {d.id: d for d in docs}
    lines = ["# Rules for this run", "",
             "All rules are one set; there are no tiers. Every active rule is below in full. For each judgment, "
             "decide which rules apply using their scope and \"applies when\" line, and say in the report which "
             "rules you consulted and which you judged not applicable (RUNBOOK hard rule 5). A rule's condition is "
             "the user's own test for when it applies; it is checked here as a hint.", "",
             "| id | Title | Scope | Applies when | Condition today | Status |",
             "|---|---|---|---|---|---|"]
    for r in decisions:
        state = "✅ active" if r["use"] else ("⚠ background only" if r["load"] else "— " + r["reason"])
        scope = ", ".join(r["scope"]) or "?"
        if r["tickers"]:
            scope += f" ({', '.join(r['tickers'][:8])}{'…' if len(r['tickers']) > 8 else ''})"
        lines.append(f"| `{r['id']}` | {r['title']} | {scope} | {r['applies_when'] or '?'} | {_cond_cell(r)} | {state} |")
    if problems:
        lines += ["", "## Knowledge-base format problems (mention them in the report)", *[f"- {p}" for p in problems]]
    for r in decisions:
        if not r["load"]:
            continue
        d = by_id[r["id"]]
        flag = "" if r["use"] else f" (⚠ {r['reason']})"
        meta = [f"File: {r['path']}", f"Scope: {', '.join(r['scope']) or 'not set'}",
                f"Updated: {r['updated'] or 'not set'}"]
        if r["expires"]:
            meta.append(f"Expires: {r['expires']}")
        if r["tickers"] or r["sectors"]:
            meta.append(f"Tickers/sectors: {', '.join(r['tickers'] + r['sectors'])}")
        meta.append(f"Rules: {', '.join(d.rules) or 'no numbered rules'}")
        lines += ["", "---", "", f"## 〔{d.id}〕{r['title']}{flag}",
                  f"_Applies when: {r['applies_when'] or 'not set'}_"]
        if r.get("condition"):
            lines.append(f"_Condition: {r['condition_note']}_")
        lines += [f"_{' | '.join(meta)}_", "", d.body.strip()]
    return "\n".join(lines) + "\n"
