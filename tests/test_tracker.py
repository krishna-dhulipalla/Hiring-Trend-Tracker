import inspect
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from unittest.mock import Mock

import pytest
import requests

from src import companies, runner, schedule, storage
from src.analytics.signal_engine import compute_company_signal
from src.desktop import service
from src.jobs.fetchers import greenhouse, smartrecruiters, workday
from src.news.fetchers.gnews import GNewsFetcher, GNewsQuotaExceeded
from src.news.models import database, db_path, home, init_db
from src.pipelines import jobs
from src.utils import parse_location


def job(key, title="Software Engineer"):
    return dict(
        job_key=key,
        title=title,
        url=f"https://example.org/{key}",
        locations=[parse_location("Seattle, WA")],
    )


def snapshot(day, *keys):
    return storage.save_snapshot("spotify", day + "T12-00-00Z", [job(k) for k in keys])


def test_new_db_and_company_management(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert db_path().is_file() and not (tmp_path / "news.db").exists()
    assert not service.board()["history"]
    slug = companies.save_company("Acme Inc.", "ac.me", "https://jobs.ashbyhq.com/Acme%20Inc/abc")
    assert slug == "Acme%20Inc"
    companies.save_company("Renamed", original=slug)
    init_db()
    with pytest.raises(ValueError, match="already"):
        companies.save_company("Another board", board="acme inc", ats="ashby")
    companies.toggle(slug, "star")
    companies.toggle(slug, "enabled")
    assert slug not in {c["slug"] for c in companies.companies()}
    row = next(c for c in service.board()["companies"] if c["slug"] == slug)
    assert row["name"] == "Renamed" and row["starred"]
    companies.toggle(slug, "enabled")
    assert slug in {c["slug"] for c in companies.companies()}


@pytest.mark.parametrize(
    "board",
    [
        "../../escape",
        r"a\b",
        "https://jobs.lever.co/%2e%2e",
        "https://example.com/foo",
        "https://jobs.lever.co@bad.example/co",
        "http://jobs.lever.co/foo",
        "https://acme.wd5.myworkdayjobs.com.bad.example/en-US/Jobs",
        "https://acme.wd5.myworkdayjobs.com/en-US/",
    ],
)
def test_invalid_board_rejected(board):
    with pytest.raises(ValueError):
        companies.save_company("Attempt", board=board, ats="lever")


def test_workday_added_without_editing_json(monkeypatch):
    companies.save_company("New", board="https://newco.wd5.myworkdayjobs.com/en-US/NewCo_Careers/jobs")
    page = {
        "total": 1,
        "jobPostings": [
            {
                "title": "AI Engineer",
                "locationsText": "2 Locations",
                "externalPath": "/job/San-Jose-CA/Test_123",
            }
        ],
    }
    post = Mock(return_value=Mock(json=lambda: page))
    monkeypatch.setattr(requests.Session, "post", post)
    new = next(c for c in companies.companies() if c["slug"] == "newco")
    total, matches = jobs.fetch_company(new)
    assert total == len(matches) == 1
    assert (
        post.call_args.args[0] == "https://newco.wd5.myworkdayjobs.com/wday/cxs/newco/NewCo_Careers/jobs"
    )
    assert "/en-US/NewCo_Careers/job/" in matches[0]["url"]


def test_failed_second_page_never_becomes_a_snapshot(monkeypatch):
    page = {"total": 23, "jobPostings": [{"externalPath": "/job/1"}]}
    monkeypatch.setattr(
        requests.Session, "post", Mock(side_effect=[Mock(json=lambda: page), requests.Timeout()])
    )
    with pytest.raises(requests.Timeout):
        workday.fetch_jobs("nvidia")


def test_smartrecruiters_paging_and_timeout(monkeypatch):
    get = Mock(
        side_effect=[Mock(json=lambda i=i: {"totalFound": 2, "content": [{"id": i}]}) for i in range(2)]
    )
    monkeypatch.setattr(requests, "get", get)
    assert len(smartrecruiters.fetch_jobs("Acme")) == 2
    assert get.call_args.kwargs["params"]["offset"] == 1
    assert get.call_args.kwargs["timeout"]
    monkeypatch.setattr(requests, "get", Mock(side_effect=requests.Timeout()))
    with pytest.raises(requests.Timeout):
        greenhouse.fetch_jobs("acme")


def test_repeated_scans_gaps_and_retention():
    snapshot("2026-01-01", "one", "two")
    assert not service.board()["history"]
    snapshot("2026-01-02", "one", "three")
    storage.save_snapshot("spotify", "2026-01-02T20-00-00Z", [job("one"), job("three"), job("four")])
    assert service.board()["history"] == [dict(date="2026-01-02", added=2, removed=1, boards=1)]
    assert len(service.roles("spotify", "added", "2026-01-02")) == 2
    assert len(service.roles()) == 3
    with pytest.raises(ValueError, match="previous snapshot"):
        snapshot("2026-01-03")
    with pytest.raises(ValueError, match="out-of-order"):
        snapshot("2026-01-01", "stale")
    snapshot("2026-06-10", "new")
    assert len(service.roles()) == 1
    assert not service.board()["history"]
    assert service.history_dates("spotify") == ["2026-06-10"]
    assert not compute_company_signal("spotify", "2026-06-10").is_mover
    with database() as conn:
        assert conn.execute("SELECT COUNT(*) FROM job_snapshots").fetchone() == (2,)
        assert conn.execute("SELECT COUNT(*) FROM job_diffs_daily").fetchone() == (3,)
        assert conn.execute("SELECT closed_date FROM job_lifecycle WHERE job_key='one'").fetchone() == (
            None,
        )
        assert conn.execute(
            "SELECT last_seen_date FROM job_lifecycle WHERE job_key='two'"
        ).fetchone() == ("2026-01-01",)
        assert conn.execute(
            "SELECT median_open_age_days FROM company_lifespan_daily WHERE date='2026-06-10'"
        ).fetchone() == (1,)


def test_snapshot_is_atomic(monkeypatch):
    snapshot("2026-02-01", "a")
    monkeypatch.setattr(storage, "sync_job_lifecycle", Mock(side_effect=RuntimeError("interrupted")))
    with pytest.raises(RuntimeError):
        snapshot("2026-02-02", "b")
    assert service.board()["end"] == "2026-02-01"
    assert service.storage_info()["job_diffs_daily"] == 1


def test_import_is_read_only_and_backups_are_complete(tmp_path):
    source = tmp_path / "old tracker #1.db"
    with closing(sqlite3.connect(source)) as legacy:
        legacy.execute("CREATE TABLE job_diffs_daily(company_slug TEXT, date TEXT, added_count INT)")
        legacy.execute("INSERT INTO job_diffs_daily VALUES('spotify','2025-01-01',4)")
        legacy.commit()
    previous = source.read_bytes()
    folder = tmp_path / "data/filtered/lever/spotify"
    folder.mkdir(parents=True)
    (folder / "2025-01-01T00-00-00Z.json").write_text(json.dumps([job("a")]))
    assert storage.import_legacy(source) == 1
    assert source.read_bytes() == previous and len(service.roles()) == 1
    with pytest.raises(ValueError, match="empty"):
        storage.import_legacy(source)
    path = storage.backup()
    storage.compact()
    with closing(sqlite3.connect(path)) as backup:
        assert backup.execute("SELECT added_count, is_gap_baseline FROM job_diffs_daily").fetchone() == (
            4,
            0,
        )
        assert backup.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_cron_deadline_and_catch_up(monkeypatch):
    now = datetime(2026, 12, 11, 10)
    assert schedule.next_time("30 6 * * 1-5", now) == "2026-12-14T06:30"
    for expr in ("* * * *", "0 25 * * *", "0 0 31 2 *", "0 0 * * * *"):
        with pytest.raises(ValueError):
            schedule.next_time(expr, now)
    windows = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(schedule, "_windows", windows)
    monkeypatch.setattr(schedule, "registered", lambda: True)
    schedule.configure("jobs", "30 6 * * *", True)
    args = windows.call_args.args
    assert args[0] == "/Create" and "--tick" in args[args.index("/TR") + 1]
    with database() as db:
        db.execute("UPDATE schedule SET next_run='2026-12-01T06:30'")
    assert schedule.take_due(now) == "jobs"
    assert not schedule.take_due(now)
    assert schedule.read_schedule()["next_run"] == "2026-12-12T06:30"
    schedule.configure("jobs", "30 6 * * *", False)
    assert windows.call_args.args[0] == "/Delete" and not schedule.read_schedule()["enabled"]


def test_scheduler_failure_does_not_enable(monkeypatch):
    monkeypatch.setattr(schedule, "_windows", Mock(return_value=Mock(returncode=1, stderr="denied")))
    with pytest.raises(ValueError, match="denied"):
        schedule.configure("jobs", "0 0 * * *", True)
    assert not schedule.read_schedule()["enabled"]


def test_task_lock_and_partial_result(monkeypatch):
    monkeypatch.setattr(runner, "settings", lambda: False)
    monkeypatch.setattr(
        runner,
        "companies",
        lambda: [dict(slug="spotify", name="Spotify"), dict(slug="visa", name="Visa")],
    )
    monkeypatch.setattr(
        jobs, "fetch_company", Mock(side_effect=[(1, [job("one")]), requests.Timeout("Timed out")])
    )
    with runner.exclusive(), pytest.raises(runner.Busy):
        runner.run("jobs")
    assert runner.run("all") == 2
    record = service.activity()[0]
    assert record["status"] == "partial" and record["completed"] == 2
    assert service.activity(record["id"])[0]["error"]
    assert list((home() / "reports").glob("*.json"))
    assert runner.run("news") == 1


def test_quota_reaches_caller_without_logging_keys(monkeypatch):
    monkeypatch.setenv("GNEWS_API_KEY", "private")
    f = GNewsFetcher()
    f.session.get = Mock(
        return_value=Mock(status_code=429, headers={}, json=lambda: {"message": "daily quota"})
    )
    with pytest.raises(GNewsQuotaExceeded, match="quota"):
        f.fetch_company_news("Acme")
    assert f.session.get.call_count == 1


def test_api_is_bounded():
    api = service.API()
    # pywebview uses the arguments object in the generated JavaScript wrapper.
    assert "arguments" not in inspect.signature(api.call).parameters
    assert "companies" in api.call("board", {})["data"]
    with pytest.raises(ValueError):
        service.open_link("file:///C:/Windows")
    with pytest.raises(ValueError):
        service.launch("not-a-script")
    assert "{{app." not in service.document()


def test_legacy_without_files_lists_only_last_observed_open_roles():
    snapshot("2026-01-01", "one", "two")
    snapshot("2026-01-20", "one", "three")
    with database() as db:
        db.execute("DELETE FROM job_snapshots")
    assert {r["url"] for r in service.roles()} == {
        "https://example.org/one",
        "https://example.org/three",
    }


def test_news_deduplication():
    from src.news.processor import NewsProcessor

    article = {"publishedAt": "2026-12-01", "title": "Hiring update", "url": "https://example.com/news"}
    processor = NewsProcessor()
    assert processor.process_and_store([article], "spotify", "gnews") == 1
    assert processor.process_and_store([article], "spotify", "gnews") == 0
    with database() as db:
        assert db.execute("SELECT COUNT(*) FROM normalized_news").fetchone() == (1,)
        assert db.execute("SELECT raw_json FROM raw_news").fetchone() == (None,)


def test_cancel_at_checkpoint_and_crash_recovery(monkeypatch):
    def cancel(company):
        with database() as db:
            run_id = db.execute("SELECT id FROM runs WHERE status='running'").fetchone()[0]
        runner.stop(run_id)
        return (1, [job("new")])

    monkeypatch.setattr(jobs, "fetch_company", cancel)
    assert runner.run("jobs", slug="spotify") == 3
    assert service.activity()[0]["status"] == "cancelled"
    with database() as db:
        db.execute("INSERT INTO runs(task,origin,status) VALUES('jobs','desktop','running')")
    assert service.activity()[0]["status"] == "interrupted"


def test_no_news_or_scan_on_initialization(monkeypatch):
    from src.main import main

    monkeypatch.setattr("sys.argv", ["tracker", "--init-db"])
    assert main() == 0
    assert service.activity() == []
