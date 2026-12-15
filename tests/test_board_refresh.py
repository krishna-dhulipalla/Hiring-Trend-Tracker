import json
from unittest.mock import Mock

import pytest
import requests

from src import companies, runner, storage
from src.desktop import service
from src.jobs.fetchers import ashby, workday
from src.jobs.fetchers.custom import kula, netflix, uber
from src.news.models import database, init_db
from src.pipelines import jobs


def company(slug):
    return next(c for c in companies.companies(True) if c["slug"] == slug)


def test_upgrade_preserves_local_choices_and_resets_only_changed_sources():
    companies.save_company("My board", board="mine", ats="lever")
    companies.toggle("mistral", "star")
    companies.toggle("mistral", "enabled")
    companies.save_company("My Mistral", "XYZ", original="mistral")
    with database() as conn:
        conn.execute("DELETE FROM catalog_updates")
        conn.execute("DELETE FROM companies WHERE slug='openai'")
        conn.execute("UPDATE companies SET ats='lever',config='{}' WHERE slug='mistral'")
        conn.execute(
            "UPDATE companies SET config=? WHERE slug='walmart'",
            (json.dumps(companies._old_config("walmart")),),
        )
        conn.execute("INSERT INTO schedule VALUES (1, 'jobs', '30 9 * * *', '2026-12-15T09:30', 1)")
    old = [{"job_key": "old", "title": "Software Engineer"}]
    storage.save_snapshot("mistral", "2026-12-14T06-00-00Z", old)
    init_db()
    init_db()
    assert company("mine")["ats"] == "lever"
    assert company("openai")["enabled"]
    changed = company("mistral")
    assert (changed["name"], changed["ticker"], changed["enabled"]) == ("My Mistral", "XYZ", 0)
    assert changed["ats"] == "ashby" and changed["config"]["board_id"] == "mistral.ai"
    assert company("walmart")["config"]["host"] == "walmart.wd504.myworkdayjobs.com"
    with database() as conn:
        assert conn.execute("SELECT enabled,next_run FROM schedule").fetchone() == (
            1,
            "2026-12-15T09:30",
        )
        assert conn.execute("SELECT company_slug FROM starred_companies").fetchone() == ("mistral",)
        assert (
            storage.unpack(conn.execute("SELECT payload FROM job_snapshots").fetchone()[0]) == old
        )
    for hour in ("06", "08"):
        summary = storage.save_snapshot(
            "mistral",
            f"2026-12-15T{hour}-00-00Z",
            [{"job_key": "new", "title": "Software Engineer"}],
        )
        assert summary["post_gap_baseline"]
    assert storage.save_snapshot("mistral", "2026-12-16T08-00-00Z", old)["removed"] == 1


def test_board_alias_keeps_history_key(monkeypatch):
    fetch = Mock(
        return_value=[{"id": "abc", "title": "Software Engineer", "location": "Seattle, WA"}]
    )
    monkeypatch.setattr(ashby, "fetch_jobs", fetch)
    total, matches = jobs.fetch_company(company("appliedintuition"))
    fetch.assert_called_once_with("applied")
    assert total == 1 and matches[0]["company_slug"] == "appliedintuition"
    with pytest.raises(ValueError, match="already"):
        companies.save_company("Duplicate", board="https://jobs.ashbyhq.com/mistral.ai")
    assert companies.parse_board("https://jobs.ashbyhq.com/a.b")[1] == "a.b"


def response(status=200, headers=None, **data):
    return Mock(status_code=status, headers=headers or {}, json=lambda: data)


def test_workday_retries_same_page_and_respects_retry_after(monkeypatch):
    post = Mock(
        side_effect=[
            response(total=2, jobPostings=[{"externalPath": "/job/1"}]),
            response(429, {"Retry-After": "7"}),
            response(total=0, jobPostings=[{"externalPath": "/job/2"}]),
        ]
    )
    monkeypatch.setattr(requests.Session, "post", post)
    sleep = Mock()
    monkeypatch.setattr(workday.time, "sleep", sleep)
    assert len(workday.fetch_jobs("walmart")) == 2
    assert [c.kwargs["json"]["offset"] for c in post.call_args_list] == [0, 1, 1]
    assert post.call_args.kwargs["json"]["appliedFacets"]["jobFamilyGroup"]
    sleep.assert_any_call(7)


@pytest.mark.parametrize(
    "headers,attempts,reason",
    [
        ({"cf-mitigated": "challenge"}, 1, "browser"),
        ({"Retry-After": "3600"}, 1, "3600"),
        ({}, 3, "rate limited"),
    ],
)
def test_workday_bounded_failures(monkeypatch, headers, attempts, reason):
    post = Mock(return_value=response(429, headers))
    monkeypatch.setattr(requests.Session, "post", post)
    monkeypatch.setattr(workday.time, "sleep", Mock())
    with pytest.raises(ValueError, match=reason):
        workday.fetch_jobs("nvidia")
    assert post.call_count == attempts


def test_new_connectors(monkeypatch):
    get = Mock(
        side_effect=[
            response(
                totalJobs=1,
                page=1,
                jobs=[
                    {
                        "Id": "99",
                        "Title": "Software Engineer",
                        "Locations": [{"City": "Seattle", "Country": "United States"}],
                    }
                ],
            ),
            response(
                count=1,
                positions=[{"id": 12, "name": "Software Engineer", "location": "Seattle, WA"}],
            ),
        ]
    )
    monkeypatch.setattr(requests.Session, "get", get)
    assert jobs.fetch_company(company("uber"))[1][0]["url"].endswith("/en/jobs/99/")
    assert jobs.fetch_company(company("netflix"))[1][0]["job_key"] == "12"
    assert get.call_args.kwargs["params"]["start"] == 0
    html = b'<div class="chakra-card"><p>Data Engineer</p><p>Pleasanton, CA</p><a href="/10xgenomics/123-data">Apply</a></div>'
    monkeypatch.setattr(requests, "get", Mock(return_value=Mock(content=html)))
    assert jobs.fetch_company(company("10xgenomics"))[1][0]["job_key"] == "123"
    monkeypatch.setattr(
        requests, "get", Mock(return_value=Mock(content=b"<html>Unavailable</html>"))
    )
    with pytest.raises(ValueError, match="Kula"):
        kula.fetch_jobs({})


@pytest.mark.parametrize(
    "connector,data",
    [
        (netflix, {"count": 2, "positions": [{"id": 1}]}),
        (uber, {"totalJobs": 2, "jobs": [{"Id": "1"}]}),
    ],
)
def test_repeated_page_is_never_a_complete_board(monkeypatch, connector, data):
    monkeypatch.setattr(requests.Session, "get", Mock(return_value=response(**data)))
    monkeypatch.setattr(workday.time, "sleep", Mock())
    with pytest.raises(ValueError, match="repeated"):
        connector.fetch_jobs({})


def test_retry_old_run_filters_paused_and_successful_boards(monkeypatch):
    with database() as db:
        run_id = db.execute(
            "INSERT INTO runs(task,origin,status) VALUES('jobs','desktop','partial')"
        ).lastrowid
        for name, failed in [("Plaid", 1), ("Mistral", 1), ("Amazon", 0)]:
            db.execute(
                "INSERT INTO run_log(run_id,message,error) VALUES(?,?,?)",
                (run_id, name + " · old result", failed),
            )
    companies.toggle("plaid", "enabled")
    fetch = Mock(return_value=(0, []))
    monkeypatch.setattr(jobs, "fetch_company", fetch)
    assert runner.run("jobs", retry_run=run_id) == 1
    assert fetch.call_count == 1 and fetch.call_args.args[0]["slug"] == "mistral"
    log = service.activity(service.activity()[0]["id"])
    assert log[0]["error"] and "no listings" in log[0]["message"]
    companies.save_company("Renamed", original="mistral")
    assert runner.failed_boards(service.activity()[0]["id"]) == {"mistral"}
    with database() as db:
        assert not db.execute("SELECT 1 FROM job_snapshots").fetchone()
