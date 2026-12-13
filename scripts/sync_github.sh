#!/usr/bin/env bash
# scripts/sync_github.sh — Commit and push updated data/model outputs to origin/main.
# Safe to call from systemd timers; never aborts caller if push fails (e.g. offline/auth).

set -euo pipefail

ROOT="/home/rumple/projects/us-jw-demographics-forecast"
MSG="${1:-Automated data & model update ($(date +%Y-%m-%d))}"

cd "$ROOT"

# Stage known data/output/spec artifacts (respects .gitignore)
git add -A \
    data/us_watchtower_panel_1950_2025.sqlite \
    data/syr_watch_state.json \
    data/pew_rls_2023_24/ \
    outputs/ \
    2.math.md \
    3.rationale.md \
    6.sensitivity_ledger.md \
    params_registry.json \
    2>/dev/null || true

# Also stage any newly downloaded SYR folders (e.g. data/syr26/)
for d in data/syr[0-9][0-9]; do
    if [[ -d "$d" ]]; then
        git add "$d" 2>/dev/null || true
    fi
done

if git diff --cached --quiet; then
    echo "[GIT] No tracked changes to commit."
    exit 0
fi

git commit -m "$MSG"
if GIT_TERMINAL_PROMPT=0 git push origin main; then
    echo "[GIT] Pushed update to origin/main."
    exit 0
else
    echo "[WARN] Local commit created, but non-interactive git push failed (check SSH key or git credential helper)." >&2
    exit 2
fi
