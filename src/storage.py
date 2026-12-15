"""Keep two compact snapshots per board and 90 days of detail, plus long-term analytics."""

import json
import re
import sqlite3
import zlib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from src.analytics.daily_sync import sync_job_diff
from src.analytics.lifespan import sync_job_lifecycle
from src.jobs.diff import build_diff
from src.news.models import database, db_path, home

LEGACY_TABLES = (
    "raw_news",
    "normalized_news",
    "company_news_daily",
    "job_diffs_daily",
    "job_diffs_discipline_daily",
    "company_open_now_daily",
    "job_lifecycle",
    "company_lifespan_daily",
    "company_signals_daily",
    "starred_companies",
)


def pack(records):
    return zlib.compress(json.dumps(records, separators=(",", ":"), ensure_ascii=False).encode())


def unpack(blob):
    return json.loads(zlib.decompress(blob))


def save_snapshot(slug, timestamp, jobs):
    """A same-day retry replaces today's observation against the *prior day*."""
    day = timestamp[:10]
    with database() as conn:
        conn.execute("BEGIN IMMEDIATE")
        prior = conn.execute(
            """
            SELECT run_timestamp, payload FROM job_snapshots WHERE company_slug=?
            ORDER BY date DESC LIMIT 2
        """,
            (slug,),
        ).fetchall()
        if prior and prior[0][0] > timestamp:
            raise ValueError("Ignoring an out-of-order snapshot.")
        latest = unpack(prior[0][1]) if prior else []
        if not jobs and (
            latest
            or conn.execute(
                """
            SELECT open_now_count FROM company_open_now_daily WHERE company_slug=?
            ORDER BY date DESC LIMIT 1
        """,
                (slug,),
            ).fetchone()
            not in (None, (0,))
        ):
            raise ValueError("No matches after a non-empty scan. Kept the previous snapshot.")
        reset = conn.execute("SELECT first_day FROM board_resets WHERE slug=?", (slug,)).fetchone()
        if reset:
            # A provider change changes the job IDs. Never compare across sources,
            # including on a second run on the first day of the new board.
            if reset[0] is None:
                conn.execute("UPDATE board_resets SET first_day=? WHERE slug=?", (day, slug))
                prior = []
            else:
                prior = [r for r in prior if r[0][:10] >= reset[0]]
        previous_ts, previous_blob = next((r for r in prior if r[0][:10] < day), (None, None))
        previous = unpack(previous_blob) if previous_blob else []
        result = build_diff(slug, timestamp, jobs, previous_ts, previous)
        sync_job_diff(result, slug, timestamp, conn=conn)
        conn.execute(
            """
            INSERT OR REPLACE INTO company_open_now_daily
            (company_slug, date, run_timestamp, open_now_count) VALUES (?,?,?,?)
        """,
            (slug, day, timestamp, len(jobs)),
        )
        lifecycle_diff = result
        if prior and prior[0][0][:10] == day:
            lifecycle_diff = build_diff(slug, timestamp, jobs, prior[0][0], latest)
        sync_job_lifecycle(slug, timestamp, jobs, lifecycle_diff, conn=conn)
        conn.execute(
            "INSERT OR REPLACE INTO job_snapshots VALUES (?,?,?,?)",
            (slug, day, timestamp, pack(jobs)),
        )
        conn.execute(
            """DELETE FROM job_snapshots WHERE company_slug=? AND date NOT IN (
            SELECT date FROM job_snapshots WHERE company_slug=? ORDER BY date DESC LIMIT 2
        )""",
            (slug, slug),
        )
        # Initial inventory is not an influx of new openings.
        if result.get("gap_baseline"):
            result["added"] = []
        conn.execute(
            "INSERT OR REPLACE INTO job_changes VALUES (?,?,?,?)",
            (slug, day, timestamp, pack(result)),
        )
        conn.execute(
            "DELETE FROM job_changes WHERE company_slug=? AND date < date(?, '-89 days')",
            (slug, day),
        )
        return result["summary"]


def backup():
    folder = home() / "backups"
    folder.mkdir(exist_ok=True)
    path = folder / datetime.now(timezone.utc).strftime("tracker-%Y%m%d-%H%M%S-%f.db")
    try:
        with database() as conn, closing(sqlite3.connect(path)) as target:
            conn.backup(target)
            if target.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("Backup failed verification.")
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return str(path)


def import_legacy(path):
    """Import known data columns only. Never run DDL or copy scripts from the old installation."""
    source = Path(path).resolve(strict=True)
    if source == db_path().resolve():
        raise ValueError("Choose the database from your old checkout.")
    with database() as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("ATTACH DATABASE ? AS old", (source.as_uri() + "?mode=ro",))
        tables = {
            r[0] for r in conn.execute("SELECT name FROM old.sqlite_master WHERE type='table'")
        }
        if "job_diffs_daily" not in tables and "raw_news" not in tables:
            raise ValueError("Select a Hiring Trend Tracker news.db file.")
        conn.execute("BEGIN IMMEDIATE")
        if any(
            conn.execute(f"SELECT 1 FROM main.{t} LIMIT 1").fetchone()
            for t in (*LEGACY_TABLES[:-1], "job_snapshots")
        ):
            raise ValueError(
                "Import is only available before your first scan, in an empty database."
            )
        count = 0
        for table in LEGACY_TABLES:
            if table not in tables:
                continue
            old = {r[1] for r in conn.execute(f"PRAGMA old.table_info({table})")}
            fields = [r[1] for r in conn.execute(f"PRAGMA main.table_info({table})") if r[1] in old]
            columns = ",".join(fields)
            if columns:
                policy = "OR IGNORE" if table == "starred_companies" else ""
                count += conn.execute(
                    f"INSERT {policy} INTO main.{table} ({columns}) SELECT {columns} FROM old.{table}"
                ).rowcount
        # Use the last two files when the existing checkout also has filtered history.
        for slug, ats in conn.execute("SELECT slug, ats FROM companies"):
            if not re.fullmatch(r"[\w%-]+", slug) or not ats.isalnum():
                continue
            folder = source.parent / "data" / "filtered" / ats / slug
            days = set()
            for file in sorted(folder.glob("*.json"), reverse=True):
                if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d-\d\d-\d\dZ", file.stem):
                    continue
                day = file.stem[:10]
                if day in days:
                    continue
                jobs = json.loads(file.read_text(encoding="utf8"))
                if not isinstance(jobs, list) or not all(isinstance(job, dict) for job in jobs):
                    raise ValueError(f"Unexpected snapshot format in {file.name}")
                conn.execute(
                    "INSERT INTO job_snapshots VALUES (?,?,?,?)", (slug, day, file.stem, pack(jobs))
                )
                days.add(day)
                if len(days) == 2:
                    break
        return count


def compact():
    with database() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("VACUUM")
    return db_path().stat().st_size
