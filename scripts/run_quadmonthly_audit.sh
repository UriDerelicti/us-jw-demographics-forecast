#!/usr/bin/env bash
# scripts/run_quadmonthly_audit.sh
# Runs a fresh U.S. hub.jw.org quadtree snapshot, validates against LB-1/LB-2,
# logs results to SQLite + outputs/snapshots/, and sends Telegram + Signal alerts via Hermes.

set -euo pipefail

ROOT="/home/rumple/projects/us-jw-demographics-forecast"
DB="$ROOT/data/us_watchtower_panel_1950_2025.sqlite"
SNAP_DATE="$(date +%Y-%m-%d)"
LOCK="/tmp/jw_quadmonthly_audit.lock"
SOURCE_TAG="${1:-scheduled}"

exec 9>"$LOCK"
if ! flock -n 9; then
    echo "[SKIP] Another JW snapshot audit is already running."
    exit 0
fi

cd "$ROOT"

# Avoid duplicate fresh runs if a complete snapshot was already recorded within the last 14 days
RECENT_COMPLETE=$(sqlite3 "$DB" "SELECT COUNT(*) FROM jw_snapshot_summary WHERE scrape_complete=1 AND julianday('now') - julianday(snapshot_date) < 14;" 2>/dev/null || echo "0")
if [[ "${FORCE_RUN:-0}" != "1" && "$RECENT_COMPLETE" != "0" ]]; then
    echo "[SKIP] Complete snapshot already recorded within last 14 days (set FORCE_RUN=1 to override)."
    exit 0
fi

# Reset tiles for a fresh pass (preserves historical jw_congregation_snapshots & jw_snapshot_summary!)
sqlite3 "$DB" "DELETE FROM jw_scrape_tiles; DELETE FROM jw_congregations; DELETE FROM jw_kingdom_halls;"

python3 "$ROOT/scripts/scrape_jw_halls_us.py"
python3 "$ROOT/scripts/check_model_vs_snapshot.py" --date "$SNAP_DATE"

# Sync updated SQLite + snapshot reports to GitHub
GIT_STATUS="skipped"
if "$ROOT/scripts/sync_github.sh" "Automated U.S. hall snapshot (${SNAP_DATE}, ${SOURCE_TAG})"; then
    GIT_STATUS="pushed to origin/main"
else
    GIT_STATUS="committed locally (push failed — check git credentials)"
fi

SUMMARY_FILE="$ROOT/outputs/snapshots/${SNAP_DATE}_summary.txt"
if [[ -f "$SUMMARY_FILE" ]]; then
    echo "" >> "$SUMMARY_FILE"
    echo "GitHub sync: ${GIT_STATUS}" >> "$SUMMARY_FILE"
fi
SUBJECT="JW U.S. Snapshot ${SNAP_DATE} (${SOURCE_TAG})"

if command -v hermes >/dev/null 2>&1 && [[ -f "$SUMMARY_FILE" ]]; then
    hermes send --to telegram --subject "$SUBJECT" --file "$SUMMARY_FILE" || echo "[WARN] Telegram send failed"
    hermes send --to signal   --subject "$SUBJECT" --file "$SUMMARY_FILE" || echo "[WARN] Signal send failed"
fi
