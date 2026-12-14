#!/usr/bin/env bash
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
export HTT_HOME="${HTT_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/HiringTrendTracker}"
LOCKFILE="$HTT_HOME/logs/cron/run.lock"
mkdir -p "$HTT_HOME/logs/cron"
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

mkdir -p "$HTT_HOME/logs/cron" "$HTT_HOME/reports"

# Retention: keep cron logs for 30 days and generated reports/notes for 60 days.
find "$HTT_HOME/logs/cron" -type f -name '*.log' -mtime +30 -delete || true
find "$HTT_HOME/reports" -type f \( -name 'run-report-*.json' -o -name '*.txt' \) -mtime +60 -delete || true

STAMP="$(date +%Y-%m-%dT%H-%M-%S)"
LOG="$HTT_HOME/logs/cron/run_${STAMP}.log"

{
  echo "[$(date --iso-8601=seconds)] Starting Hiring Trend Tracker daily run"
  echo "Using Python: $PY"
  echo "Retention: cron logs 30d, reports 60d"

  echo "[$(date --iso-8601=seconds)] Phase 1/3: jobs + signals"
  rc=0
  "$PY" -m src.main --jobs --days 7 || rc=$?
  if [[ "$rc" != 0 && "$rc" != 2 ]]; then exit "$rc"; fi

  echo "[$(date --iso-8601=seconds)] Phase 2/3: report"
  # The job runner already generated the report.

  touch "$HTT_HOME/logs/cron/last_success.stamp"

  echo "[$(date --iso-8601=seconds)] Phase 3/3: notify"
  if [[ -n "${CHAT_ID:-}" ]]; then
    /bin/bash "$REPO/scripts/send_openclaw_brief.sh" >> "$HTT_HOME/logs/cron/notifier.log" 2>&1 || true
  fi

  echo "[$(date --iso-8601=seconds)] Optional news refresh (best effort)"
  "$PY" -m src.main --news --days 7 || echo "[$(date --iso-8601=seconds)] News refresh failed; core hiring run already succeeded"

  echo "[$(date --iso-8601=seconds)] Daily run completed"
} >> "$LOG" 2>&1
