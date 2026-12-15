"""Netflix's public careers search."""

from src.jobs.fetchers.pages import collect
from src.utils import parse_location, parse_posted_at

URL = "https://explore.jobs.netflix.net/api/apply/v2/jobs"


def fetch_jobs(config):
    return collect(
        URL,
        lambda page, offset: {"domain": "netflix.com", "start": offset, "num": 10},
        "positions",
        "count",
        "id",
    )


def normalize_job(item):
    places = item.get("locations") or [item.get("location")]
    return {
        "job_key": str(item["id"]),
        "req_id": item.get("ats_job_id"),
        "title": item["name"],
        "url": f"https://explore.jobs.netflix.net/careers/job/{item['id']}",
        "locations": [parse_location(p) for p in places if p],
        "posted_at": parse_posted_at(item.get("t_create")),
    }
