"""Narrow desktop API. No shell, arbitrary file reads, or HTTP listener."""

import os
import sqlite3
import subprocess
import time
import webbrowser
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from src import companies, runner, schedule, storage
from src.news.models import database, home, init_db

UI = Path(__file__).parent / "ui"


def document():
    html = (UI / "index.html").read_text(encoding="utf-8")
    for name in ("app.css", "app.js"):
        html = html.replace("{{" + name + "}}", (UI / name).read_text(encoding="utf-8"))
    return html


def rows(conn, sql, params=()):
    cursor = conn.execute(sql, params)
    columns = [c[0] for c in cursor.description]
    return [dict(zip(columns, r)) for r in cursor]


def board(days=7):
    if days not in (7, 14, 30):
        raise ValueError("Unknown time range.")
    with database() as conn:
        conn.execute("BEGIN")
        end = conn.execute("""SELECT MAX(date) FROM company_open_now_daily o JOIN companies c
                           ON c.slug=o.company_slug WHERE c.enabled=1""").fetchone()[0]
        start = (date.fromisoformat(end) - timedelta(days=days - 1)).isoformat() if end else None
        data = rows(
            conn,
            """
            WITH latest AS (
                SELECT company_slug, MAX(date) AS day FROM company_open_now_daily GROUP BY company_slug
            ), window AS (
                SELECT company_slug, SUM(added_count) added, SUM(removed_count) removed, COUNT(*) samples
                FROM job_diffs_daily WHERE date BETWEEN ? AND ? AND COALESCE(is_gap_baseline,0)=0
                GROUP BY company_slug
            )
            SELECT c.slug, c.name, c.ats, c.ticker, c.enabled, st.company_slug IS NOT NULL starred,
                   l.day, o.open_now_count openings, w.added, w.removed, w.samples,
                   s.momentum_label signal, s.timing_hint, s.mover_reason, s.momentum_score score,
                   s.headline_title, s.headline_url, f.median_days
            FROM companies c
            LEFT JOIN latest l ON l.company_slug=c.slug
            LEFT JOIN company_open_now_daily o ON c.slug=o.company_slug AND l.day=o.date
            LEFT JOIN window w ON c.slug=w.company_slug
            LEFT JOIN starred_companies st ON c.slug=st.company_slug
            LEFT JOIN company_signals_daily s ON c.slug=s.company_slug AND s.date=? AND s.lookback_days=7
            LEFT JOIN company_lifespan_daily f ON c.slug=f.company_slug AND f.date=l.day AND f.window_days=180
            ORDER BY c.name COLLATE NOCASE
        """,
            (start, end, end),
        )
        history = rows(
            conn,
            """
            SELECT d.date, SUM(d.added_count) added, SUM(d.removed_count) removed, COUNT(*) boards
            FROM job_diffs_daily d JOIN companies c ON c.slug=d.company_slug
            WHERE d.date BETWEEN ? AND ? AND COALESCE(d.is_gap_baseline,0)=0 AND c.enabled=1
            GROUP BY d.date ORDER BY d.date
        """,
            (start, end),
        )
    sources = {
        c["slug"]: companies.careers_url(c) for c in companies.companies(include_paused=True)
    }
    for item in data:
        item["careers_url"] = sources.get(item["slug"])
    return {"companies": data, "history": history, "end": end, "start": start}


def roles(slug="", change="open", day=None):
    if change not in ("open", "added", "removed", "changed"):
        raise ValueError("Invalid role list.")
    result = []
    with database() as conn:
        if change == "open":
            snapshots = conn.execute(
                """
                SELECT j.company_slug, j.date, j.payload FROM job_snapshots j
                JOIN companies c ON j.company_slug=c.slug
                WHERE ((?='' AND c.enabled=1) OR c.slug=?) AND
                    j.date=(SELECT MAX(date) FROM job_snapshots WHERE company_slug=j.company_slug)
            """,
                (slug, slug),
            )
        else:
            snapshots = conn.execute(
                """
                SELECT company_slug, date, payload FROM job_changes
                WHERE company_slug=? AND date=?
            """,
                (slug, day),
            )
        for company, observed, blob in snapshots:
            jobs = storage.unpack(blob)
            if change != "open":
                jobs = jobs[change]
            for j in jobs:
                result.append(
                    dict(
                        slug=company,
                        title=j.get("title"),
                        url=j.get("url"),
                        location=j.get("location_display"),
                        date=observed,
                        posted=j.get("posted_at"),
                    )
                )
        # A legacy SQLite file may have lifecycle rows but no accompanying JSON snapshots.
        if change == "open":
            result.extend(
                rows(
                    conn,
                    """
                SELECT c.slug, j.title, j.url, j.last_seen_date AS date, NULL AS location, NULL AS posted
                FROM companies c JOIN job_lifecycle j ON c.slug=j.company_slug
                WHERE ((?='' AND c.enabled=1) OR c.slug=?) AND j.closed_date IS NULL
                  AND NOT EXISTS (SELECT 1 FROM job_snapshots WHERE company_slug=c.slug)
                  AND j.last_seen_date=(SELECT MAX(date) FROM company_open_now_daily WHERE company_slug=c.slug)
            """,
                    (slug, slug),
                )
            )
    return result


def activity(run_id=None):
    if run_id:
        return runner.scan_log(run_id)
    with database() as conn:
        result = rows(conn, "SELECT * FROM runs ORDER BY id DESC LIMIT 100")
    if result and result[0]["status"] == "running":
        try:
            with runner.exclusive():
                runner.interrupt_stale()
                return activity()
        except runner.Busy:
            pass
    return result


def launch(task, slug="", retry_run=None):
    if retry_run is not None:
        if (
            task != "jobs"
            or slug
            or type(retry_run) is not int
            or not runner.failed_boards(retry_run).intersection(
                c["slug"] for c in companies.companies()
            )
        ):
            raise ValueError("No active failed boards to retry.")
    if task not in schedule.TASKS or (
        slug and slug not in {c["slug"] for c in companies.companies()}
    ):
        raise ValueError("Select a valid task and an active company.")
    with runner.exclusive():
        runner.interrupt_stale()
        last = activity()
    previous = last[0]["id"] if last else 0
    args = schedule.command("--run", task, "--home", str(home()))
    if slug:
        args.extend(["--company", slug])
    if retry_run is not None:
        args.extend(["--retry-run", str(retry_run)])
    worker = subprocess.Popen(
        args, cwd=schedule.ROOT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
    )
    for _ in range(100):
        with database() as conn:
            if conn.execute("SELECT 1 FROM runs WHERE id>?", (previous,)).fetchone():
                return
        if worker.poll() is not None:
            raise ValueError("The worker exited before starting. Check startup.log in Storage.")
        time.sleep(0.05)
    raise ValueError("Startup is taking longer than expected. Check Run history.")


def storage_info():
    with database() as conn:
        counts = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("job_snapshots", "job_changes", "job_lifecycle", "job_diffs_daily")
        }
    return dict(
        counts,
        folder=str(home()),
        size=sum(p.stat().st_size for p in home().glob("news.db*") if p.is_file()),
        backups=len(list((home() / "backups").glob("*.db"))),
        news=runner.settings(),
    )


def open_folder(folder=""):
    if folder not in ("", "backups", "reports", "logs"):
        raise ValueError("Unknown folder.")
    path = home() / folder
    path.mkdir(exist_ok=True)
    os.startfile(str(path))


def open_link(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or "\\" in url:
        raise ValueError("Only HTTPS links are supported.")
    webbrowser.open(url)


def import_old():
    import webview

    selected = webview.windows[0].create_file_dialog(
        webview.FileDialog.OPEN, file_types=("SQLite database (*.db)",)
    )
    if selected:
        with runner.exclusive():
            return storage.import_legacy(selected[0])
    return None


def compact():
    with runner.exclusive():
        return storage.compact()


def history_dates(slug):
    with database() as db:
        return [
            r[0]
            for r in db.execute(
                """
            SELECT date FROM job_changes WHERE company_slug=? ORDER BY date DESC
        """,
                (slug,),
            )
        ]


def automation():
    state = schedule.read_schedule()
    try:
        installed = bool(state["enabled"]) and schedule.registered()
    except (OSError, subprocess.SubprocessError):
        installed = False
    return dict(state, registered=installed, windows=os.name == "nt")


ACTIONS = {
    "board": board,
    "roles": roles,
    "dates": history_dates,
    "save": companies.save_company,
    "toggle": companies.toggle,
    "activity": activity,
    "launch": launch,
    "stop": runner.stop,
    "schedule": automation,
    "configure": schedule.configure,
    "preview": schedule.next_time,
    "storage": storage_info,
    "backup": storage.backup,
    "compact": compact,
    "import": import_old,
    "folder": open_folder,
    "link": open_link,
}


class API:
    def call(self, action, payload):
        try:
            return {"data": ACTIONS[action](**payload)}
        except (ValueError, OSError, sqlite3.Error, runner.Busy, subprocess.SubprocessError) as exc:
            return {"error": str(exc)}


def start_webview(webview, callback=None):
    if os.name == "nt":
        from ctypes import windll

        windll.shell32.SetCurrentProcessExplicitAppUserModelID("HiringTrendTracker.Desktop")
    webview.start(
        callback,
        gui="edgechromium" if os.name == "nt" else None,
        icon=str(UI / "tracker.ico") if os.name == "nt" else None,
        private_mode=True,
    )


def start():
    import webview

    init_db()
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.create_window(
        "Hiring Trend Tracker",
        html=document(),
        js_api=API(),
        width=1320,
        height=870,
        text_select=True,
        min_size=(970, 680),
        background_color="#f5f6f8",
    )
    start_webview(webview)
