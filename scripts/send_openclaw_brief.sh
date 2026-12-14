#!/usr/bin/env bash
set -euo pipefail

REPORT_DIR="${HTT_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/HiringTrendTracker}/reports"
CHAT_ID="${CHAT_ID:?Set CHAT_ID for the optional OpenClaw notification}"
THREAD_ID="${THREAD_ID:-4}"
OPENCLAW_BIN="${OPENCLAW_BIN:-$HOME/.npm-global/bin/openclaw}"

# Prefer the newest available report so delayed/missed runs after restart still notify correctly.
REPORT_FILE="$(ls -1t "$REPORT_DIR"/run-report-*.json 2>/dev/null | head -n 1 || true)"

if [[ -z "$REPORT_FILE" || ! -f "$REPORT_FILE" ]]; then
  echo "Report file not found in: $REPORT_DIR" >&2
  exit 0
fi

if [[ ! -x "$OPENCLAW_BIN" ]]; then
  OPENCLAW_BIN="$(command -v openclaw || true)"
fi

if [[ -z "$OPENCLAW_BIN" || ! -x "$OPENCLAW_BIN" ]]; then
  echo "openclaw binary not found" >&2
  exit 0
fi

python3 - <<'PY' "$REPORT_FILE" "$CHAT_ID" "$THREAD_ID" "$OPENCLAW_BIN"
import json
import subprocess
import sys
from pathlib import Path

report_file = Path(sys.argv[1])
chat_id = sys.argv[2]
thread_id = sys.argv[3]
openclaw_bin = sys.argv[4]

try:
    data = json.loads(report_file.read_text())
except Exception as e:
    print(f"Failed to parse report: {e}", file=sys.stderr)
    sys.exit(0)

run_date = data.get("run_date") or data.get("date") or report_file.stem.removeprefix("run-report-")
summary = data.get("summary") or {}
status = data.get("status", "completed")
companies = summary.get("companies_in_board", summary.get("companies_seen", data.get("companies_seen", "?")))
movers = summary.get("movers", data.get("movers", "?"))
gap_baselines = summary.get("gap_baselines_today", data.get("gap_baselines_today", "?"))

top_movers = data.get("top_movers") or summary.get("top_movers") or []
top_scores = data.get("top_scores") or summary.get("top_score_companies") or []

lines = []
if top_movers:
    if isinstance(top_movers[0], dict):
        vals = [str(x.get("company_slug") or x.get("company") or x.get("slug") or x) for x in top_movers[:3]]
    else:
        vals = [str(x) for x in top_movers[:3]]
    lines.append("Top movers: " + ", ".join(vals))

if top_scores:
    if isinstance(top_scores[0], dict):
        vals = [str(x.get("company_slug") or x.get("company") or x.get("slug") or x) for x in top_scores[:3]]
    else:
        vals = [str(x) for x in top_scores[:3]]
    lines.append("Top scores: " + ", ".join(vals))

msg = (
    f"🌅 Hiring Tracker Morning Brief — {run_date}\n\n"
    f"Status: {status}\n"
    f"Companies in board: {companies}\n"
    f"Movers: {movers}\n"
    f"Gap baselines today: {gap_baselines}\n"
)

if lines:
    msg += "\n" + "\n".join(f"• {line}" for line in lines)

msg += f"\n\nReport: {report_file}"

cmd = [
    openclaw_bin, "message", "send",
    "--channel", "telegram",
    "--target", chat_id,
    "--thread-id", thread_id,
    "--message", msg,
]

try:
    subprocess.run(cmd, check=True)
except Exception as e:
    print(f"OpenClaw send failed: {e}", file=sys.stderr)
    sys.exit(0)
PY
