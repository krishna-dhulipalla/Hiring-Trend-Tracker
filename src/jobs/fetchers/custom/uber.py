"""Uber's public engineering search on jobs.uber.com."""

from src.jobs.fetchers.pages import collect
from src.utils import parse_location, parse_posted_at

URL = "https://jobs.uber.com/api/jobs/search/"


def fetch_jobs(config):
    return collect(
        URL,
        lambda page, offset: {"team": "Engineer", "page": page},
        "jobs",
        "totalJobs",
        "Id",
    )


def normalize_job(item):
    locations = []
    for loc in item["Locations"]:
        parts = [loc.get(key) for key in ("City", "Region", "Country")]
        locations.append(parse_location(", ".join(filter(None, parts))))
    return {
        "job_key": str(item["Id"]),
        "title": item["Title"],
        "url": f"https://jobs.uber.com/en/jobs/{item['Id']}/",
        "locations": locations,
        "posted_at": parse_posted_at(item.get("DisplayDate")),
    }
