#!/usr/bin/env bash
# Install packages -> fetch the market snapshot -> decide which knowledge files apply.
# The analysis itself is done by Claude following prompts/RUNBOOK.md.
set -uo pipefail
cd "$(dirname "$0")/.."

echo "== installing packages"
if command -v uv >/dev/null 2>&1; then
  uv venv -q --allow-existing .venv && uv pip install -q --python .venv/bin/python -r requirements.txt || exit 1
else
  { [ -x .venv/bin/python ] || python3 -m venv .venv; } && .venv/bin/pip install -q --disable-pip-version-check -r requirements.txt || exit 1
fi
PY=.venv/bin/python

echo "== fetching market data"
$PY scripts/fetch_market.py "$@"
rc=$?
[ $rc -eq 2 ] && exit 2   # no prices at all

echo "== market phase / total exposure (core-exposure)"
$PY scripts/regime.py || echo "WARNING: regime.py failed; the report must say "data insufficient" for exposure"

echo "== VIX term structure (index futures lead: on hold, see config/universe.yaml)"
$PY scripts/futures.py || echo "WARNING: futures.py failed; the report must say \"data insufficient\" for the VIX term structure"

echo "== selecting knowledge"
$PY scripts/select_knowledge.py || exit 3
echo "== ready: read data/briefing.md and data/latest.json, then follow prompts/RUNBOOK.md"
