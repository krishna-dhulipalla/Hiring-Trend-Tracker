#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export HTT_HOME="${HTT_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/HiringTrendTracker}"
STAMP_FILE="$HTT_HOME/logs/cron/last_success.stamp"
mkdir -p "$HTT_HOME/logs/cron"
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
