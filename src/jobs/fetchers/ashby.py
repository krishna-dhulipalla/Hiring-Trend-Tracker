import requests
import datetime
from src.utils import parse_location, parse_posted_at

def fetch_jobs(company_slug):
    """
    Fetches jobs from Ashby using the public API endpoint.
    """
    url = f"https://api.ashbyhq.com/posting-api/job-board/{company_slug}"
    response = requests.get(url, timeout=(6, 25))
    response.raise_for_status()
    jobs = response.json()["jobs"]
    if not isinstance(jobs, list):
        raise ValueError("Invalid job board response")
    return jobs


def normalize_job(job):
    """
    Normalizes an Ashby job.
    """
    # Location handling
    # Ashby: address -> {postalAddress: {addressLocality: ..., addressRegion: ..., addressCountry: ...}}
    # Or location (string) sometimes?
    # Usually it has 'location' string or 'address' object.
    # We normalized earlier to just 'location' string in old code. 
    # Let's check typical response. Often has 'location' key directly.
    loc_str = job.get("location")
    secondary = job.get("secondaryLocations") or []
    
    all_locs = []
    if loc_str:
        all_locs.append(loc_str)
        
    for sec in secondary:
        # secondaryLocations is usually a list of objects with 'location'
        s_loc = sec.get("location")
        if s_loc and s_loc not in all_locs:
            all_locs.append(s_loc)
            
    parsed_locations = [parse_location(l) for l in all_locs]
    # If no locations, at least store the raw string if we failed to parse anything useful?
    # No, existing logic just passes empty list if empty.
    
    if job.get("isRemote"):
        parsed_locations.append(parse_location("Remote"))
    country = ((job.get("address") or {}).get("postalAddress") or {}).get("addressCountry")
    if country:
        place = parse_location(country)
        if country.upper() not in {"US", "USA", "UNITED STATES"}:
            place.update(is_us=False, has_non_us_marker=True, country_code=country)
        parsed_locations.append(place)
    # But we want to return the LIST of parsed locations.
    # The previous code returned "locations": [location_obj]
    # We will return "locations": parsed_locations
    
    # Date
    # publishedAt or createdAt
    posted_at_raw = job.get("publishedAt") or job.get("createdAt")
    posted_at = parse_posted_at(posted_at_raw)

    return {
        "source_ats": "ashby",
        "company_slug": "",
        "job_key": str(job.get("id")),
        "req_id": str(job.get("id")),
        "title": job.get("title"),
        "url": job.get("jobUrl"),
        "locations": parsed_locations,
        "location_display": loc_str,
        "posted_at": posted_at,
        "first_seen_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "last_seen_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": "open"
    }
