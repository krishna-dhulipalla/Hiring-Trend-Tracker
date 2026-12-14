"""Run with the installed python.exe in an isolated Windows test account."""

import os
import sys
import tempfile
import time
from pathlib import Path


def check():
    from src import schedule
    from src.desktop.service import API, document
    from src.news.models import database, init_db
    import webview

    init_db()
    # A temporary data folder gives this test its own uniquely named task.
    try:
        schedule.configure("signals", "30 6 * * *", True)
        assert schedule.registered()
        with database() as db:
            db.execute("UPDATE schedule SET next_run='2020-01-01T00:00'")
        result = schedule._windows("/Run", "/TN", schedule.task_name())
        assert result.returncode == 0, result.stderr
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            with database() as db:
                row = db.execute(
                    "SELECT origin, message FROM runs WHERE finished IS NOT NULL"
                ).fetchone()
            if row:
                assert row == ("schedule", "Run a job scan before recalculating signals."), row
                break
            time.sleep(1)
        else:
            raise AssertionError("Scheduled worker did not run")
    finally:
        schedule.configure("signals", "30 6 * * *", False)
    assert not schedule.registered()

    window = webview.create_window("Hiring Tracker smoke test", html=document(), js_api=API())
    ready = []

    def inspect_dashboard():
        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                if window.evaluate_js("!!document.querySelector('#listing tbody tr')"):
                    ready.append(True)
                    return
                time.sleep(0.5)
        finally:
            window.destroy()

    webview.start(inspect_dashboard, gui="edgechromium", private_mode=True)
    assert ready, "WebView2 failed to display the company list"


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("The native smoke test requires Windows.")
    with tempfile.TemporaryDirectory() as folder:
        os.environ["HTT_HOME"] = str(Path(folder) / "tracker test")
        check()
