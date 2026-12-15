import requests
import datetime
from src.utils import parse_location, parse_posted_at

def fetch_jobs(company_slug):
    """
    Fetches jobs from the Greenhouse Boards API for a given company.
    """
    # Cloudflare lists only "Hybrid" without the per-office location fields.
    details = "true" if company_slug.lower() == "cloudflare" else "false"
    url = f"https://boards-api.greenhouse.io/v1/boards/{company_slug}/jobs?content={details}"
    response = requests.get(url, timeout=(6, 25))
    response.raise_for_status()
    jobs = response.json()["jobs"]
    if not isinstance(jobs, list):
        raise ValueError("Invalid job board response")
    return jobs


def normalize_job(job):
    """
    Normalizes a Greenhouse job to the unified schema.
    """
    # Location handling
    # Greenhouse provides 'location': {'name': '...'}
    # And often 'offices': [{'name': '...'}, ...]
    
    all_loc_strings = []
    
    primary_loc = (job.get("location") or {}).get("name")
    if primary_loc:
        all_loc_strings.append(primary_loc)
        
    offices = job.get("offices") or []
    for office in offices:
        name = office.get("location") or office.get("name")
        if name and name not in all_loc_strings:
            all_loc_strings.append(name)
            
    if primary_loc in {"Hybrid", "On-site"} and len(all_loc_strings) > 1:
        primary_loc = " · ".join(all_loc_strings[1:])
    parsed_locations = [parse_location(l) for l in all_loc_strings]
    # location_obj = parse_location(loc_str) # Deleted variable usage
    
    # Date handling
    # created_at or updated_at
    posted_at_raw = job.get("updated_at") # Greenhouse public board often uses updated_at as the visible date
    # Ideally check both but usually updated_at is finer
    posted_at = parse_posted_at(posted_at_raw)
    
    return {
        "source_ats": "greenhouse",
        "company_slug": "", # Filled by main loop usually, or we can pass it in if needed. Main loop handles file path.
        "job_key": str(job.get("id")),
        "req_id": str(job.get("internal_job_id") or job.get("id")),
        "title": job.get("title"),
        "url": job.get("absolute_url"),
        "locations": parsed_locations,
        "location_display": primary_loc,
        "posted_at": posted_at,
        "first_seen_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), # Current crawl time
        "last_seen_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": "open"
    }
