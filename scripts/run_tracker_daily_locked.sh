#!/usr/bin/env bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export HTT_HOME="${HTT_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/HiringTrendTracker}"
mkdir -p "$HTT_HOME/logs/cron"
if ! flock -n "$HTT_HOME/logs/cron/systemd-run.lock" /bin/bash "$REPO/scripts/run_tracker_daily.sh"; then
  echo "Tracker run already active; skipping duplicate launch."
  exit 0
fi
