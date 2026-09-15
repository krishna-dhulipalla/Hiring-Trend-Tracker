#!/usr/bin/env bash
set -euo pipefail
REPO="/home/vamsi/projects/Hiring-Trend-Tracker"
mkdir -p "$REPO/logs/cron"
if ! flock -n "$REPO/logs/cron/systemd-run.lock" /bin/bash "$REPO/scripts/run_tracker_daily.sh"; then
  echo "Tracker run already active; skipping duplicate launch."
  exit 0
fi
