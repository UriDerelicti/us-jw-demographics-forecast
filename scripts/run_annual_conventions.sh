#!/usr/bin/env bash
# scripts/run_annual_conventions.sh
# Annual U.S. Regional Convention pull (April 1), GitHub sync, and Hermes alert.

set -euo pipefail

ROOT="/home/rumple/projects/us-jw-demographics-forecast"
DB="$ROOT/data/us_watchtower_panel_1950_2025.sqlite"
SNAP_DATE="$(date +%Y-%m-%d)"
OUT_FILE="$ROOT/outputs/snapshots/${SNAP_DATE}_conventions.txt"

cd "$ROOT"
mkdir -p "$ROOT/outputs/snapshots"

python3 "$ROOT/scripts/scrape_jw_conventions_us.py"

sqlite3 -header -column "$DB" "
SELECT season_year,
       COUNT(*) AS us_convs,
       COUNT(DISTINCT venue_id) AS venues,
       SUM(is_assembly_hall) AS jw_owned_convs,
       ROUND(100.0 * SUM(is_assembly_hall) / COUNT(*), 1) AS jw_owned_pct
FROM jw_conventions
WHERE is_usa=1 AND (state_us IS NULL OR state_us NOT IN ('PR','VI','GU','AS','MP'))
GROUP BY season_year
ORDER BY season_year;
" > "$OUT_FILE"

GIT_STATUS="skipped"
if "$ROOT/scripts/sync_github.sh" "Annual U.S. regional conventions snapshot (${SNAP_DATE})"; then
    GIT_STATUS="pushed to origin/main"
else
    GIT_STATUS="committed locally (push failed — check git credentials)"
fi
echo "" >> "$OUT_FILE"
echo "GitHub sync: ${GIT_STATUS}" >> "$OUT_FILE"

SUBJECT="JW Annual U.S. Regional Conventions Pull (${SNAP_DATE})"
if command -v hermes >/dev/null 2>&1; then
    hermes send --to telegram --subject "$SUBJECT" --file "$OUT_FILE" || echo "[WARN] Telegram send failed"
    hermes send --to signal   --subject "$SUBJECT" --file "$OUT_FILE" || echo "[WARN] Signal send failed"
fi
