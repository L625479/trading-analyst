#!/bin/sh
# Daily refresh: download new data, rerun the backtest, rebuild the dashboard CSVs.
# The virtualenv lives outside the project (default ~/.venvs/inst-tracker): the project
# sits in an iCloud-synced folder, and iCloud offloads a venv's many small files,
# which makes every Python start crawl. Override with INST_TRACKER_VENV.
set -e
cd "$(dirname "$0")"
VENV="${INST_TRACKER_VENV:-$HOME/.venvs/inst-tracker}"
if [ ! -x "$VENV/bin/python" ] || ! "$VENV/bin/python" -c "import statsmodels" 2>/dev/null; then
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q -r requirements.txt
fi
PY="$VENV/bin/python"
"$PY" fetch.py all
"$PY" analyze.py
"$PY" export.py
echo "Done. Dashboard files are in output/dash_*.csv"
