"""Format of the report's KOL section (section 8), shared by check_report.py and render_report.py.

Standard library only, so the checker and the page run without the fetch packages.

One line per notable statement:
  - **Name** | stance | topic | time | [source](url) | One- or two-sentence neutral summary. Flags: …
stance is bullish / bearish / neutral / uncertain; time is the snapshot's `published_et`.
"""
from __future__ import annotations

import re

STANCES = ("bullish", "bearish", "neutral", "uncertain")
KOL_LINE = re.compile(r"^\s*[-*]\s+\*\*(?P<name>[^*]+)\*\*\s*\|\s*(?P<stance>[A-Za-z]+)\s*\|\s*(?P<topic>[^|]+?)\s*\|"
                      r"\s*(?P<time>[^|]+?)\s*\|\s*\[(?P<src>[^\]]+)\]\((?P<url>[^)\s]+)\)\s*\|\s*(?P<summary>.+)$")


def is_kol_heading(head: str) -> bool:
    return bool(re.search(r"\bKOL\b", head or "", re.I))


def kol_section(report_md: str) -> list[tuple[int, str]]:
    """(line number, line) of the KOL section's body, or [] when the report has none."""
    out, inside = [], False
    for ln, line in enumerate(report_md.splitlines(), 1):
        if line.startswith("## "):
            inside = is_kol_heading(line)
            continue
        if inside:
            out.append((ln, line))
    return out


def parse_kol_items(report_md: str) -> list[dict]:
    """The KOL lines of section 8: name | stance | topic | time | [source](url) | summary (flags go at the end)."""
    items = []
    for _, line in kol_section(report_md):
        m = KOL_LINE.match(line)
        if m:
            d = {k: v.strip() for k, v in m.groupdict().items()}
            d["stance"] = d["stance"].lower()
            flags = re.search(r"\s*(?:⚑|Flags?:)\s*(.+)$", d["summary"])
            d["flags"] = flags.group(1).strip() if flags else ""
            if flags:
                d["summary"] = d["summary"][: flags.start()].strip()
            items.append(d)
    return items


