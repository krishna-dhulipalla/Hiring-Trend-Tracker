"""Fetch a complete board before making a single transactional update."""

import logging

import requests

from src.jobs.fetchers import ashby, greenhouse, lever, smartrecruiters, workday
from src.jobs.fetchers.custom import amazon, apple, google, kula, netflix, uber
from src.storage import save_snapshot
from src.utils import is_us_eligible, is_valid_job

FETCHERS = {
    module.__name__.split(".")[-1]: module
    for module in (
        ashby,
        greenhouse,
        lever,
        smartrecruiters,
        workday,
        amazon,
        apple,
        google,
        kula,
        netflix,
        uber,
    )
}


def get_fetcher(ats_name):
    if ats_name not in FETCHERS:
        raise ValueError(f"No active connector for {ats_name}")
    return FETCHERS[ats_name]


def fetch_company(company):
    slug, ats = company["slug"], company["ats"]
    fetcher = get_fetcher(ats)
    if ats == "workday":
        raw = fetcher.fetch_jobs(slug, company.get("config"))
    elif ats in {"amazon", "apple", "google", "kula", "netflix", "uber"}:
        raw = fetcher.fetch_jobs(company.get("config", {}))
    else:
        raw = fetcher.fetch_jobs(company.get("config", {}).get("board_id", slug))
    normalize = getattr(fetcher, "normalize_job", lambda job: job)
    matches = {}
    for entry in raw:
        job = normalize(entry)
        if not job.get("title"):
            raise ValueError("A listing was missing its title. Check the connector.")
        if not is_valid_job(job["title"]) or not is_us_eligible(job):
            continue
        key = next(
            (
                str(job[k])
                for k in ("job_key", "job_id", "id", "url")
                if job.get(k) and str(job[k]) != "None"
            ),
            None,
        )
        if not key:
            raise ValueError("A listing was missing a stable identifier.")
        job.update(
            company_slug=slug,
            job_key=key,
            source_ats=ats,
            posted_at=job.get("posted_at") or job.get("posted_date"),
        )
        if not job.get("location_display"):
            job["location_display"] = " · ".join(
                loc["raw"] for loc in job["locations"] if loc.get("raw")
            )
        # Discard verbose source payloads and descriptions before persistence.
        matches[key] = {
            k: job.get(k)
            for k in (
                "company_slug",
                "job_key",
                "req_id",
                "source_ats",
                "title",
                "locations",
                "location_display",
                "posted_at",
                "url",
            )
        }
    return len(raw), list(matches.values())


def run(run_timestamp, companies, progress=None):
    logger = logging.getLogger("jobs")
    results = {"raw": 0, "filtered": 0, "details": [], "failures": 0}
    for company in companies:
        slug = company["slug"]
        if progress:
            progress(f"Checking {company['name']}")
        try:
            count, jobs = fetch_company(company)
            if count == 0:
                raise ValueError(
                    "The board returned no listings. Check the careers page for open roles "
                    "or a changed board. Previous results kept."
                )
            summary = save_snapshot(slug, run_timestamp, jobs)
            results["raw"] += count
            results["filtered"] += len(jobs)
            changes = (
                "baseline"
                if summary.get("post_gap_baseline")
                else f"+{summary['added']} / -{summary['removed']}"
            )
            message = f"{company['name']} · {len(jobs)} matches from {count} listings · {changes}"
            error = False
        except Exception as exc:
            reason = str(exc)
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                code = exc.response.status_code
                reason = {
                    404: "Board not found (404). Check the careers URL or board ID.",
                    422: "Board rejected the search (422). Verify the site and filters.",
                    429: "Request limit reached (429). Wait before retrying this company.",
                }.get(code, reason)
            message = f"{company['name']} · {reason}"
            results["failures"] += 1
            error = True
        logger.log(logging.ERROR if error else logging.INFO, message)
        results["details"].append(message)
        if progress:
            progress(message, done=True, error=error, company_slug=slug)
    return results
