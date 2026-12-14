"""One Windows Task Scheduler heartbeat, with a persistent local-time cron deadline."""

import hashlib
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from src.news.models import database, home

TASKS = ("jobs", "all", "news", "signals", "report")
ROOT = Path(__file__).resolve().parent.parent


def next_time(expression, now=None):
    from croniter import croniter

    if len(expression.split()) != 5 or len(expression) > 100:
        raise ValueError("Use five cron fields, e.g. 30 6 * * 1-5.")
    try:
        return (
            croniter(expression, now or datetime.now()).get_next(datetime).isoformat(timespec="minutes")
        )
    except (ValueError, KeyError, OverflowError) as exc:
        raise ValueError("Invalid cron schedule. Check the days and times.") from exc


def command(*args):
    executable = Path(sys.executable)
    if os.name == "nt" and executable.with_name("pythonw.exe").exists():
        executable = executable.with_name("pythonw.exe")
    return [str(executable), str(ROOT / "tracker.py"), *args]


def task_name():
    identity = str(home()).lower().encode()
    return "HiringTrendTracker-" + hashlib.sha256(identity).hexdigest()[:12]


def _windows(*args):
    if os.name != "nt":
        raise ValueError("Background scheduling needs the installed Windows app.")
    exe = Path(os.environ["SystemRoot"]) / "System32" / "schtasks.exe"
    return subprocess.run(
        [str(exe), *args],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=20,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def registered():
    return os.name == "nt" and _windows("/Query", "/TN", task_name()).returncode == 0


def read_schedule():
    with database() as conn:
        row = conn.execute("SELECT task, expression, next_run, enabled FROM schedule").fetchone()
    return dict(
        zip(("task", "expression", "next_run", "enabled"), row or ("jobs", "30 6 * * *", None, 0))
    )


def configure(task, expression, enabled):
    if task not in TASKS or not isinstance(enabled, bool):
        raise ValueError("Unknown scheduled action.")
    expression = expression.strip()
    due = next_time(expression) if enabled else None
    with database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if enabled:
            args = command("--tick")
            if os.getenv("HTT_HOME"):
                args += ["--home", str(home())]
            action = subprocess.list2cmdline(args)
            result = _windows(
                "/Create", "/TN", task_name(), "/SC", "MINUTE", "/MO", "1", "/IT", "/TR", action, "/F"
            )
            if result.returncode:
                raise ValueError(result.stderr.strip() or "Could not register the Windows task.")
        elif registered():
            result = _windows("/Delete", "/TN", task_name(), "/F")
            if result.returncode:
                raise ValueError(result.stderr.strip() or "Could not remove the Windows task.")
        conn.execute(
            "INSERT OR REPLACE INTO schedule VALUES (1,?,?,?,?)", (task, expression, due, enabled)
        )
    return read_schedule()


def take_due(now=None):
    """Call under the runner lock. Skip missed repetitions, running just one catch-up."""
    now = now or datetime.now()
    with database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """
            SELECT task, expression FROM schedule
            WHERE enabled=1 AND next_run <= ?
        """,
            (now.isoformat(timespec="minutes"),),
        ).fetchone()
        if row:
            conn.execute("UPDATE schedule SET next_run=?", (next_time(row[1], now),))
            return row[0]
    return None
