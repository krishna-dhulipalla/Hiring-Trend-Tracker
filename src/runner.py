"""One execution path for buttons, the CLI and Windows Task Scheduler."""

import os
from contextlib import contextmanager
from datetime import datetime, timezone

from src.companies import companies
from src.news.models import database, home, init_db
from src.schedule import ROOT, TASKS, take_due


class Busy(Exception):
    pass


class Cancelled(Exception):
    pass


@contextmanager
def exclusive():
    """Process-scoped lock. The OS releases it if a worker is killed."""
    home().mkdir(parents=True, exist_ok=True)
    with open(home() / "runner.lock", "a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Busy("A run is already in progress.") from exc
        yield


def interrupt_stale():
    with database() as db:
        db.execute("""UPDATE runs SET status='interrupted', finished=CURRENT_TIMESTAMP,
                      message='Worker ended unexpectedly' WHERE status='running'""")


def stop(run_id):
    with database() as db:
        db.execute("UPDATE runs SET cancel=1 WHERE id=? AND status='running'", (run_id,))


def settings():
    from dotenv import load_dotenv

    load_dotenv(home() / ".env", interpolate=False)
    load_dotenv(ROOT / ".env", interpolate=False)
    return bool(os.getenv("GNEWS_API_KEY") or os.getenv("FINNHUB_API_KEY"))


def run(task, origin="cli", slug=None, days=7):
    with exclusive():
        if origin == "schedule":
            task = take_due()
            if task is None:
                return 0
        if task not in TASKS:
            raise ValueError("Unknown task.")
        init_db()
        interrupt_stale()
        configured = settings()
        from src.utils import setup_logging

        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
        logger, _ = setup_logging(stamp)
        selected = [c for c in companies() if not slug or c["slug"] == slug]
        scan = task in ("jobs", "all")
        articles = task in ("all", "news") and configured
        total = len(selected) * (int(scan) + int(articles))
        with database() as db:
            db.execute("DELETE FROM runs WHERE started < datetime('now', '-90 days')")
            run_id = db.execute(
                """
                INSERT INTO runs(task,origin,status,total,message) VALUES (?,?,'running',?,'Starting')
            """,
                (task, origin, total),
            ).lastrowid

        def progress(message, done=False, error=False):
            with database() as db:
                if db.execute("SELECT cancel FROM runs WHERE id=?", (run_id,)).fetchone()[0]:
                    raise Cancelled
                db.execute(
                    "UPDATE runs SET completed=completed+?, message=? WHERE id=?",
                    (int(done), message, run_id),
                )
                if done or error:
                    db.execute(
                        "INSERT INTO run_log(run_id,message,error) VALUES (?,?,?)",
                        (run_id, message, error),
                    )

        summary = []
        status = "success"
        try:
            if (scan or articles) and not selected:
                raise ValueError("No active companies selected.")
            if task == "news" and not configured:
                raise ValueError("Set GNEWS_API_KEY or FINNHUB_API_KEY in the data folder's .env first.")
            if scan:
                from src.pipelines import jobs

                result = jobs.run(stamp, selected, progress)
                failures = result["failures"]
                summary.append(
                    f"{result['filtered']:,} matches · {len(selected) - failures}/{len(selected)} boards"
                )
                if failures:
                    status = "failed" if failures == len(selected) else "partial"
            if articles:
                from src.pipelines import news

                result = news.run(stamp, selected, days_back=days, progress=progress)
                summary.append(f"{result['new_articles']} new articles")
                if result["stats"]["failures"] and status == "success":
                    status = "partial"
            elif task == "all":
                summary.append("News skipped (no API keys)")
            if scan or task in ("signals", "news"):
                from src.analytics.signal_engine import compute_and_store_signals

                progress("Updating momentum and timing")
                with database() as db:
                    latest = db.execute("SELECT MAX(date) FROM job_diffs_daily").fetchone()[0]
                if latest:
                    compute_and_store_signals(f"{latest}T12-00-00Z")
                elif task == "signals":
                    raise ValueError("Run a job scan before recalculating signals.")
                if task == "signals":
                    summary.append(f"Signals updated for {latest}")
            if task == "report" or (scan and status != "failed"):
                from scripts.generate_run_report import write_report

                progress("Generating report")
                summary.append(write_report().name)
        except Cancelled:
            status = "cancelled"
            summary.append("Stopped at a checkpoint")
        except Exception as exc:
            logger.exception("Run failed")
            status = "failed"
            summary.append(str(exc))
        message = " · ".join(summary)
        logger.info("%s · %s", status, message)
        with database() as db:
            db.execute(
                "UPDATE runs SET status=?, finished=CURRENT_TIMESTAMP, message=? WHERE id=?",
                (status, message, run_id),
            )
        return {"success": 0, "partial": 2, "cancelled": 3, "failed": 1}[status]
