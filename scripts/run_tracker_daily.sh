#!/usr/bin/env bash
set -euo pipefail

REPO="/home/vamsi/projects/Hiring-Trend-Tracker"
LOCKFILE="$REPO/logs/cron/run.lock"
mkdir -p "$REPO/logs/cron"
exec 9>"$LOCKFILE"
if ! flock -n 9; then
  echo "Another tracker run is already in progress; exiting."
  exit 0
fi
cd "$REPO"

if [[ -x "$REPO/.venv-linux/bin/python" ]]; then
  PY="$REPO/.venv-linux/bin/python"
elif [[ -x "$REPO/.venv/bin/python" ]]; then
  PY="$REPO/.venv/bin/python"
else
  echo "No project virtualenv python found (.venv-linux/bin/python or .venv/bin/python)" >&2
  exit 1
fi

mkdir -p "$REPO/logs/cron" "$REPO/reports"

# Retention: keep cron logs for 30 days and generated reports/notes for 60 days.
find "$REPO/logs/cron" -type f -name '*.log' -mtime +30 -delete || true
find "$REPO/reports" -type f \( -name 'run-report-*.json' -o -name '*.txt' \) -mtime +60 -delete || true

STAMP="$(date +%Y-%m-%dT%H-%M-%S)"
LOG="$REPO/logs/cron/run_${STAMP}.log"

{
  echo "[$(date --iso-8601=seconds)] Starting Hiring Trend Tracker daily run"
  echo "Using Python: $PY"
  echo "Retention: cron logs 30d, reports 60d"

  echo "[$(date --iso-8601=seconds)] Phase 1/3: jobs + signals"
  "$PY" -m src.main --jobs --days 7

  echo "[$(date --iso-8601=seconds)] Phase 2/3: report"
  "$PY" scripts/generate_run_report.py --lookback-days 7

  touch "$REPO/logs/cron/last_success.stamp"

  echo "[$(date --iso-8601=seconds)] Phase 3/3: notify"
  "$REPO/scripts/send_openclaw_brief.sh" >> "$REPO/logs/cron/notifier.log" 2>&1 || true

  echo "[$(date --iso-8601=seconds)] Optional news refresh (best effort)"
  "$PY" -m src.main --news --days 7 || echo "[$(date --iso-8601=seconds)] News refresh failed; core hiring run already succeeded"

  echo "[$(date --iso-8601=seconds)] Daily run completed"
} >> "$LOG" 2>&1
