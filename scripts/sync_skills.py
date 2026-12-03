"""Re-sync the wired-in trading skills from the user's skill folder.

The source is a folder of `<name>.skill` files (zip archives, as exported) and/or unpacked
`<name>/SKILL.md` folders, e.g. ~/Desktop/trading-skill-packages. Only skills listed in
config/skills.yaml are copied into .claude/skills/<name>/; others are reported as "not wired"
so you can decide whether to add them to config/skills.yaml.

Skipped when copying: __pycache__, tests/, assets/ (sample images), any file over 300 KB.
A file that looks like it holds a real API key or secret stops the sync for that skill.

Usage:
  python scripts/sync_skills.py ~/Desktop/trading-skill-packages          # dry run: show what would change
  python scripts/sync_skills.py ~/Desktop/trading-skill-packages --apply  # copy
Then run `python -m pytest tests -q` and commit .claude/skills/.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / ".claude" / "skills"
SKIP_DIRS = {"__pycache__", "tests", "assets", ".git"}
MAX_BYTES = 300_000
# KEY = "long literal" (placeholders such as YOUR_KEY or $FMP_API_KEY don't match)
SECRET = re.compile(r"""(?i)(api[_-]?key|secret|token|password)\w*["']?\s*[:=]\s*["'][A-Za-z0-9_\-]{24,}["']""")


def wired() -> list[str]:
    return list(yaml.safe_load((ROOT / "config" / "skills.yaml").read_text(encoding="utf-8"))["skills"])


def unpack(src: Path, work: Path) -> dict[str, Path]:
    """Return name -> folder holding SKILL.md, for every skill found in src."""
    found = {}
    for z in sorted(src.glob("*.skill")) + sorted(src.glob("*.zip")):
        out = work / z.stem
        with zipfile.ZipFile(z) as zf:
            for m in zf.namelist():
                if m.startswith("/") or ".." in Path(m).parts:
                    raise SystemExit(f"{z.name}: unsafe path inside archive: {m}")
            zf.extractall(out)
        md = sorted(out.rglob("SKILL.md"), key=lambda p: len(p.parts))
        if md:
            found[z.stem] = md[0].parent
    for d in sorted(p for p in src.iterdir() if p.is_dir()):
        if (d / "SKILL.md").exists() and d.name not in found:
            found[d.name] = d
    return found


def files(folder: Path) -> dict[str, Path]:
    out = {}
    for p in folder.rglob("*"):
        rel = p.relative_to(folder)
        if p.is_dir() or SKIP_DIRS & set(rel.parts) or p.suffix == ".pyc" or p.stat().st_size > MAX_BYTES:
            continue
        out[rel.as_posix()] = p
    return out


def digest(fs: dict[str, Path]) -> dict[str, str]:
    return {k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in fs.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    names = wired()
    with tempfile.TemporaryDirectory() as tmp:
        found = unpack(a.source.expanduser(), Path(tmp))
        for name in names:
            if name not in found:
                print(f"MISSING  {name}: not in {a.source} (kept the copy in the repo)")
                continue
            new = files(found[name])
            leaks = [k for k, p in new.items() if p.suffix in {".py", ".md", ".json", ".yaml", ".yml", ".txt", ".env"}
                     and SECRET.search(p.read_text(encoding="utf-8", errors="ignore"))]
            if leaks:
                print(f"STOPPED  {name}: possible secret in {', '.join(leaks)}; not copied")
                continue
            old = files(DEST / name) if (DEST / name).exists() else {}
            dn, do = digest(new), digest(old)
            added = sorted(set(dn) - set(do))
            removed = sorted(set(do) - set(dn))
            changed = sorted(k for k in set(dn) & set(do) if dn[k] != do[k])
            if not (added or removed or changed):
                print(f"same     {name}")
                continue
            print(f"UPDATE   {name}: {len(changed)} changed, {len(added)} added, {len(removed)} removed")
            for k in changed + added + removed:
                print(f"           {k}")
            if a.apply:
                if (DEST / name).exists():
                    shutil.rmtree(DEST / name)
                for rel, p in new.items():
                    t = DEST / name / rel
                    t.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, t)
        extra = sorted(set(found) - set(names))
        if extra:
            print(f"\nnot wired ({len(extra)}): {', '.join(extra)}")
            print("Add a skill to config/skills.yaml (and prompts/SKILLS.md) to wire it in.")
    if not a.apply:
        print("\n(dry run; add --apply to copy)")


if __name__ == "__main__":
    sys.exit(main())
