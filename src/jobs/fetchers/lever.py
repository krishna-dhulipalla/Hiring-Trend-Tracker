import requests
import datetime
from src.utils import parse_location

def fetch_jobs(company_slug):
    """
    Fetches jobs from the Lever API for a given company.
    """
    url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
    response = requests.get(url, timeout=(6, 25))
    response.raise_for_status()
    jobs = response.json()
    if not isinstance(jobs, list):
        raise ValueError("Invalid job board response")
    return jobs


def normalize_job(job):
    """
    Normalizes a Lever job to the unified schema.
    """
    # Location handling
    # Categories -> location
    # Sometimes Lever jobs have 'workplaceType' (remote/onsite)
    
    loc_str = job.get("categories", {}).get("location")
    country = job.get("country")
    
    all_loc_strings = []
    if loc_str:
        all_loc_strings.append(loc_str)
    if country and country != loc_str:
        all_loc_strings.append(country)
        
    parsed_locations = [parse_location(l) for l in all_loc_strings]
    
    if country and country.upper() not in {"US", "USA", "UNITED STATES"}:
        for loc in parsed_locations:
            loc.update(is_us=False, has_non_us_marker=True, country_code=country)
    if str(job.get("workplaceType")).lower() == "remote":
        if not any(pl["is_remote"] for pl in parsed_locations):
            parsed_locations.append(parse_location("Remote"))
    
    # Date handling
    # createdAt is ms timestamp
    created_at_ms = job.get("createdAt")
    if created_at_ms:
        # Convert ms to ISO
        dt = datetime.datetime.fromtimestamp(created_at_ms / 1000.0, datetime.timezone.utc)
        posted_at = dt.isoformat()
    else:
        posted_at = None
        
    return {
        "source_ats": "lever",
        "company_slug": "", 
        "job_key": str(job.get("id")),
        "req_id": str(job.get("id")),
        "title": job.get("text"), # Lever uses 'text' for title
        "url": job.get("hostedUrl"),
        "locations": parsed_locations,
        "location_display": loc_str,
        "posted_at": posted_at,
        "first_seen_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "last_seen_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": "open"
    }
