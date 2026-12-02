#!/bin/bash
# Run on the user's Mac after QuantDesk's daily update: export the compact snapshot and push it.
#
#   REPO=~/trading-analyst QD=~/QuantDesk bash integrations/quantdesk/sync_mac.sh
#
# Needs a local clone of L625479/trading-analyst that can push to GitHub (e.g. `gh auth login` once).
# Only data/quantdesk/ is committed. A failure leaves the last pushed snapshot in place; the cloud
# report then sees it as stale (scripts/quantdesk.py, more than 4 days old) and says so.
set -euo pipefail
REPO="${REPO:-$HOME/trading-analyst}"
QD="${QD:-$HOME/QuantDesk}"
cd "$REPO"

# Skip while QuantDesk is still updating; its launchd job retries later in the morning.
if /usr/bin/python3 -c "import json,sys; sys.exit(0 if json.load(open('$QD/data/update_status.json')).get('running') else 1)" 2>/dev/null; then
  echo "QuantDesk update still running; try again later"; exit 0
fi

git pull --quiet --rebase origin main
/usr/bin/python3 integrations/quantdesk/export_snapshot.py --src "$QD" --out data/quantdesk
git add data/quantdesk/snapshot.json data/quantdesk/scores.csv
if git diff --cached --quiet; then
  echo "QuantDesk snapshot unchanged"; exit 0
fi
AS_OF=$(/usr/bin/python3 -c "import json; print(json.load(open('data/quantdesk/snapshot.json'))['as_of'])")
git commit --quiet -m "QuantDesk scores as of $AS_OF"
for i in 1 2 3; do
  git push --quiet origin HEAD:main && { echo "pushed QuantDesk scores as of $AS_OF"; exit 0; }
  sleep $((i * 20)); git pull --quiet --rebase origin main
done
echo "push failed" >&2; exit 1
