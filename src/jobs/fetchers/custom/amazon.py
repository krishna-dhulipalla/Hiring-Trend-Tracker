
import requests
import time
import random
from src.utils import parse_location, parse_posted_at

def fetch_jobs(config, max_pages=None):
    """
    Fetches jobs from Amazon Jobs.
    max_pages: Optional int limit.
    """
    base_params = config.get("params", {})
    if "result_limit" not in base_params:
        base_params["result_limit"] = 50
    if "offset" not in base_params:
        base_params["offset"] = 0
        
    max_pages = max_pages or config.get("max_pages")
    max_jobs = config.get("max_jobs")
    safe_max_pages = config.get("safe_max_pages", None)

    offset = base_params["offset"]
    limit = base_params["result_limit"]
    
    all_jobs = []
    page_count = 0
    url = "https://www.amazon.jobs/en/search.json"
    
    SAFE_MAX_PAGES = 2000
    if safe_max_pages is not None:
        try:
            SAFE_MAX_PAGES = int(safe_max_pages)
        except Exception:
            pass
    seen_ids = set()
    seen_page_signatures = set()
    
    while True:
        # 1. Safety Checks
        if max_pages and page_count >= max_pages:
            raise ValueError("Incomplete amazon scan. Pagination stalled or reached its limit.")
        if page_count >= SAFE_MAX_PAGES:
            raise ValueError("Incomplete amazon scan. Pagination stalled or reached its limit.")
            
        page_count += 1
        print(f"Fetching Amazon offset {offset}...")
        
        current_params = base_params.copy()
        current_params["offset"] = offset
        
        try:
            resp = requests.get(url, params=current_params, timeout=(6, 25))
                
            resp.raise_for_status()
            data = resp.json()
            
            jobs_list = data["jobs"]
            hits = data.get("hits", 0)
            
            if not jobs_list:
                print("No jobs returned. Stopping.")
                break
            
            # 2. Duplicate Page Check
            current_page_ids = [str(item.get("id_icims") or item.get("id")) for item in jobs_list]
            page_sig = tuple(current_page_ids)
            if page_sig in seen_page_signatures:
                raise ValueError("Incomplete amazon scan. Pagination stalled or reached its limit.")
            seen_page_signatures.add(page_sig)

            # 3. New Jobs Check
            new_jobs_on_page = 0
            for item in jobs_list:
                job_id = str(item.get("id_icims") or item.get("id"))
                
                if job_id not in seen_ids:
                    seen_ids.add(job_id)
                    new_jobs_on_page += 1

                title = item.get("title")
                
                locs = []
                if "locations" in item and isinstance(item["locations"], list):
                     locs = item["locations"]
                elif "location" in item:
                     locs = [item["location"]]
                else:
                     city = item.get("city")
                     state = item.get("state")
                     country = item.get("country_code")
                     parts = [p for p in [city, state, country] if p]
                     if parts:
                         locs = [", ".join(parts)]
                
                parsed_locs = [parse_location(l) for l in locs]
                
                job_path = item.get("job_path")
                item_url = f"https://www.amazon.jobs{job_path}" if job_path else None
                posted_date = parse_posted_at(item.get("posted_date"))
                
                job = {
                    "job_id": job_id,
                    "title": title,
                    "company": "Amazon",
                    "locations": parsed_locs,
                    "url": item_url,
                    "employment_type": item.get("schedule_type_id"),
                    "posted_date": posted_date,
                    "remote_status": None,
                    "description_raw": item.get("description"),
                    "department": item.get("job_category"),
                    "team": item.get("team"),
                    "sub_teams": None,
                    "source": "amazon",
                    "fetched_at": None
                }
                all_jobs.append(job)
            
            if new_jobs_on_page == 0:
                raise ValueError("Incomplete amazon scan. Pagination stalled or reached its limit.")
                
            offset += limit
            
            if hits and offset >= int(hits):
                print(f"Offset {offset} >= hits {hits}. Stopping.")
                break
                
            if len(jobs_list) < limit:
                print(f"Returned {len(jobs_list)} items < limit {limit}. Stopping.")
                break

            if max_jobs and len(all_jobs) >= int(max_jobs):
                print(f"Reached max_jobs {max_jobs}. Stopping.")
                break
            
            time.sleep(random.uniform(1, 2))
            
        except Exception as e:
            raise RuntimeError(f"Could not finish amazon scan: {e}") from e
            
    return all_jobs
