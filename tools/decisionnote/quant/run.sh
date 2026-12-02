#!/bin/zsh
# Run a quant/qmodel module from a local mirror of the source (outside the iCloud-synced project folder).
# Usage (from anywhere):  quant/run.sh -m quant.run_dev        (arguments are passed to python)
# Why: the project sits in an iCloud-synced Desktop. iCloud can evict source files while a long job runs,
#      which makes imports in worker processes time out. The mirror, caches and venv live in ~/.cache/DecisionNote.
PROJ=$(cd "$(dirname "$0")/.." && pwd)
C=${DECISIONNOTE_CACHE:-$HOME/.cache/DecisionNote}
SRC=$C/src
mkdir -p "$SRC" "$PROJ/quant/results"
rsync -a --exclude '.cache' --exclude '__pycache__' --include '*/' --include '*.py' --include '*.yaml' --include '*.csv' \
      --include '*.md' --include '*.sh' --exclude '*' "$PROJ/classifier" "$PROJ/qmodel" "$PROJ/quant" "$SRC/" || exit 1
PY=$C/venv/bin/python
[ -x "$PY" ] || PY=python3
cd "$SRC" && PYTHONPATH="$SRC" "$PY" "$@"
rc=$?
rsync -a "$SRC/quant/results/" "$PROJ/quant/results/"
exit $rc
