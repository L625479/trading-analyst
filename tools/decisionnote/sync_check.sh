#!/usr/bin/env bash
# Compare the user's local DecisionNote folder with the copy in this repo.
# Run it where both are visible, or run the `hash` half on the Mac and diff by hand:
#   bash tools/decisionnote/sync_check.sh /path/to/DecisionNote
# Prints CHANGED / NEW / GONE for files covered by the import rules in tools/decisionnote/IMPORT.md.
set -euo pipefail
SRC=${1:?usage: sync_check.sh /path/to/DecisionNote}
HERE=$(cd "$(dirname "$0")" && pwd)
sha() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
cd "$SRC"
# Same selection as the import: docs, code, configs, frozen model artefacts. No caches, reports, PDFs.
find . -type f \( -name '*.py' -o -name '*.md' -o -name '*.yaml' -o -name '*.sh' -o -path './quant/data/*.csv' \
     -o -path './quant/results/live/*.json' -o -path './qmodel/forward/20*/*' -o -name 'ledger.jsonl' -o -name HOLDOUT_USED \) \
     -not -path '*/.cache/*' -not -path './reports/*' -not -path '*/cache/*' -not -name 'judgment.yaml' -not -name 'fill_*.py' -not -name '*.log' \
     \( -not -path './classifier/reports/*' -o -name calibration_report.md \) \
     \( -not -path './quant/results/*' -o -path './quant/results/live/*' -o -name q02_selection_frozen.yaml -o -name HOLDOUT_USED \) \
  | sed 's|^\./||' | sort | while read -r f; do sha "$f"; done > /tmp/dn_local.sha256
python3 - "$HERE/MANIFEST.sha256" /tmp/dn_local.sha256 <<'PY'
import sys
def load(p):
    d = {}
    for line in open(p, encoding="utf-8"):
        h, _, f = line.rstrip("\n").partition("  ")
        d[f] = h
    return d
repo, local = load(sys.argv[1]), load(sys.argv[2])
for f in sorted(set(repo) | set(local)):
    if f not in local: print("GONE   ", f)
    elif f not in repo: print("NEW    ", f)
    elif repo[f] != local[f]: print("CHANGED", f)
print(f"-- repo {len(repo)} files, local {len(local)} files")
PY
