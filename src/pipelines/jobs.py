
import os
import json
import logging
from src.jobs.fetchers import greenhouse, lever, ashby, smartrecruiters, workday
from src.jobs.fetchers.custom import google, meta, amazon, uber, apple
from src.utils import is_valid_job, is_us_eligible
from src.jobs import diff
from src.analytics.lifespan import sync_open_now, sync_job_lifecycle

def get_fetcher(ats_name):
    """Returns the fetcher module based on ATS name."""
    if ats_name == "greenhouse":
        return greenhouse
    elif ats_name == "lever":
        return lever
    elif ats_name == "ashby":
        return ashby
    elif ats_name == "smartrecruiters":
        return smartrecruiters
    elif ats_name == "workday":
        return workday
    elif ats_name == "google":
        return google
    elif ats_name == "meta":
        return meta
    elif ats_name == "amazon":
        return amazon
    elif ats_name == "uber":
        return uber
    elif ats_name == "apple":
        return apple
    else:
        raise ValueError(f"Unknown ATS: {ats_name}")

def save_json(data, filepath):
    """Saves data to a JSON file."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def run(run_timestamp, companies):
    logger = logging.getLogger("jobs")
    logger.info("--- Starting Job Pipeline ---")
    save_raw = os.getenv("SAVE_RAW_SNAPSHOTS", "false").strip().lower() in ("1", "true", "yes", "y")
    if not save_raw:
        logger.info("Raw snapshot saving disabled (set SAVE_RAW_SNAPSHOTS=true to enable).")
    
    total_raw = 0
    total_filtered = 0
    stats = []

    for company in companies:
        slug = company["slug"]
        ats = company["ats"]
        
        try:
            fetcher = get_fetcher(ats)
            logger.info(f"Fetching {slug} ({ats})...")
            
            # Fetch data
            if ats in ["google", "meta", "amazon", "uber", "apple"]:
                config = company.get("config", {})
                raw_jobs = fetcher.fetch_jobs(config)
            else:
                raw_jobs = fetcher.fetch_jobs(slug)

            # Normalize data
            if hasattr(fetcher, 'normalize_job'):
                normalized_jobs = [fetcher.normalize_job(job) for job in raw_jobs]
            else:
                normalized_jobs = raw_jobs

            # Inject company_slug
            for job in normalized_jobs:
                job["company_slug"] = slug

            # Filter jobs
            filtered_jobs = [
                job for job in normalized_jobs 
                if is_valid_job(job.get('title')) and is_us_eligible(job)
            ]

            # Write files
            if save_raw:
                raw_path = f"data/raw/{ats}/{slug}/{run_timestamp}.json"
                save_json(raw_jobs, raw_path)
            
            # Guard: if current filtered is zero but previous snapshot had jobs, skip diff/analytics to avoid false removals.
            snapshot_dir = f"data/filtered/{ats}/{slug}"
            prev_count = 0
            prev_path = diff.get_previous_snapshot_path(snapshot_dir, run_timestamp)
            if prev_path and os.path.exists(prev_path):
                try:
                    with open(prev_path, 'r', encoding='utf-8') as f:
                        prev_data = json.load(f)
                        if isinstance(prev_data, list):
                            prev_count = len(prev_data)
                except Exception:
                    prev_count = 0

            if len(filtered_jobs) <= 0 and prev_count > 0:
                logger.warning(
                    f"{slug}: filtered=0 but previous={prev_count}. "
                    "Skipping filtered snapshot + diff to avoid false removals."
                )
                os.makedirs(snapshot_dir, exist_ok=True)
                skip_path = os.path.join(snapshot_dir, f"{run_timestamp}_SKIPPED.txt")
                with open(skip_path, 'w', encoding='utf-8') as f:
                    f.write(f"Skipped diff/analytics: current filtered=0, previous={prev_count}\n")
                stats.append(f"{slug}: SKIPPED (0 filtered, previous {prev_count})")
                continue

            filtered_path = f"{snapshot_dir}/{run_timestamp}.json"
            save_json(filtered_jobs, filtered_path)
            
            msg = f"{slug}: {len(raw_jobs)} raw, {len(filtered_jobs)} filtered"
            logger.info(msg)
            stats.append(msg)
            
            total_raw += len(raw_jobs)
            total_filtered += len(filtered_jobs)

            # Generate Diff
            try:
                snapshot_dir = os.path.dirname(filtered_path)
                diff_dir = f"data/diffs/{ats}/{slug}"
                
                diff_path = diff.generate_diff(
                    company_slug=slug,
                    current_ts=run_timestamp,
                    current_snapshot_data=filtered_jobs,
                    snapshot_dir=snapshot_dir,
                    diff_dir=diff_dir,
                    logger=logger
                )
                
                # Sync to Analytics DB
                diff_data = None
                try:
                    from src.analytics.daily_sync import sync_job_diff
                    if diff_path and os.path.exists(diff_path):
                        with open(diff_path, 'r', encoding='utf-8') as f:
                            diff_data = json.load(f)
                        sync_job_diff(diff_data, slug, run_timestamp)
                except ImportError:
                    logger.warning("Analytics module not found, skipping sync.")
                except Exception as e:
                    logger.error(f"Analytics sync failed for {slug}: {e}")

                # Sync open-now + lifecycles (powers timing + durability analytics)
                try:
                    sync_open_now(slug, run_timestamp, len(filtered_jobs))
                    sync_job_lifecycle(slug, run_timestamp, filtered_jobs, diff_data, window_days=180)
                except Exception as e:
                    logger.error(f"Lifespan sync failed for {slug}: {e}")

            except Exception as e:
                logger.error(f"Diff generation failed for {slug}: {e}")

        except Exception as e:
            error_path = f"data/raw/{ats}/{slug}/{run_timestamp}_ERROR.txt"
            os.makedirs(os.path.dirname(error_path), exist_ok=True)
            with open(error_path, 'w', encoding='utf-8') as f:
                f.write(str(e))
            logger.error(f"Failed {slug}: {e}")
            stats.append(f"{slug}: FAILED")

    logger.info("--- Job Pipeline Complete ---")
    return {
        "raw": total_raw,
        "filtered": total_filtered,
        "details": stats
    }
