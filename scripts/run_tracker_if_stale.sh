#!/usr/bin/env bash
set -euo pipefail
REPO="/home/vamsi/projects/Hiring-Trend-Tracker"
STAMP_FILE="$REPO/logs/cron/last_success.stamp"
mkdir -p "$REPO/logs/cron"
now=$(date +%s)
threshold=$((8 * 3600))
last=0
if [[ -f "$STAMP_FILE" ]]; then
  last=$(stat -c %Y "$STAMP_FILE" 2>/dev/null || echo 0)
fi
if (( now - last > threshold )); then
  exec /bin/bash "$REPO/scripts/run_tracker_daily_locked.sh"
else
  echo "Tracker fresh; skipping catch-up run."
fi
