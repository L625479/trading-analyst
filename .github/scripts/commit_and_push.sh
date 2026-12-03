#!/usr/bin/env bash
# Commit the given paths (if they changed) and push to the branch the workflow runs on.
# The twice-daily report also pushes to main, so rebase and retry on a rejected push.
# Usage: commit_and_push.sh "<message>" <path>...
set -euo pipefail
msg="$1"; shift
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -- "$@"
if git diff --cached --quiet; then
  echo "no changes in $*"
  exit 0
fi
git commit -q -m "$msg"
branch="${GITHUB_REF_NAME:-main}"
for i in 1 2 3 4; do
  if git push -q origin "HEAD:$branch"; then
    echo "pushed: $msg"
    exit 0
  fi
  sleep $((i * 10))
  git pull -q --rebase origin "$branch"
done
echo "push failed after 4 tries" >&2
exit 1
