import json
import os
import glob
from src.news.models import db_path as database_path
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple

# We'll use the user's definitions for disciplines and seniority mapping
# Discipline keywords (simple heuristic base)
DISCIPLINES = {
    "ML": ["machine learning", " ml", "ai ", "artificial intelligence", "deep learning", "nlp", "computer vision", "llm"],
    "Data": ["data scientist", "data engineer", "data analyst", "analytics", "bi engineer"],
    "Platform": ["platform", "infrastructure", "devops", "sre", "reliability", "cloud"],
    "Infra": ["infrastructure", "systems", "distributed systems", "embedded"],
    # Fallback to "Other"
}

SENIORITY_LEVELS = [
    ("Intern", ["intern", "university", "grad", "student"]),
    ("Junior", ["junior", "entry", "associate", " jr"]),
    ("Staff+", ["staff", "principal", "distinguished", "fellow", "architect", "director", "vp", "head of", "lead"]),
    ("Senior", ["senior", " sr", "lead"]), # Check Senior after Staff+ to avoid "Senior Staff" colliding purely on Senior
    ("Mid", []), # Fallback
]

def _parse_seniority(title: str) -> str:
    title_lower = title.lower()
    for level, keywords in SENIORITY_LEVELS:
        for kw in keywords:
            if kw in title_lower:
                return level
    # If no match but not explicit mid, default to specific logic or just Mid?
    # User said: Intern / Junior / Mid / Senior / Staff+
    # If it doesn't match others, it's likely Mid (or just standard Engineer)
    return "Mid"

def _parse_discipline(title: str) -> str:
    title_lower = title.lower()
    for disc, keywords in DISCIPLINES.items():
        for kw in keywords:
            if kw in title_lower:
                return disc
    return "Other"

def _get_is_us_remote(job: Dict[str, Any]) -> bool:
    """
    Derived: remote & not clearly non-US.
    Suggestion: allow US-remote when any location is_remote and no location raw indicates non-US region.
    """
    locations = job.get("locations", [])
    if not locations:
        return False
        
    has_remote = False
    has_non_us = False
    
    for loc in locations:
        if isinstance(loc, dict):
            if loc.get("is_remote"):
                has_remote = True
            # Check if explicitly non-US (if is_us is explicit False, or country_code is not US)
            # We assume 'is_us' is the source of truth, but if it's missing/False, we check country_code.
            if not loc.get("is_us"): 
                # Covers explicit False or None (missing)
                cc = loc.get("country_code") or loc.get("country")
                if cc and str(cc).upper() not in ["US", "USA", "UNITED STATES"]:
                    has_non_us = True

    return has_remote and not has_non_us

def _get_is_us(job: Dict[str, Any]) -> bool:
    """True if any location is_us"""
    locations = job.get("locations", [])
    for loc in locations:
        if isinstance(loc, dict) and loc.get("is_us"):
            return True
    return False

def _create_job_card(job: Dict[str, Any]) -> Dict[str, Any]:
    """Transform a raw/normalized job into the analytic 'Card' shape."""
    title = job.get("title", "Unknown")
    posted_at = job.get("posted_at")
    
    # Fix: read canonical key (job_key > id)
    # If not present, fallback to URL (brittle but allowed fallback)
    job_key = job.get("job_key") or job.get("job_id") or job.get("id") or job.get("url")
    
    card = {
        "job_key": job_key,
        "req_id": job.get("req_id"), 
        "title": title,
        "url": job.get("url"),
        "locations": job.get("locations", []),
        "is_us": _get_is_us(job),
        "is_us_remote": _get_is_us_remote(job),
        "seniority": _parse_seniority(title),
        "discipline": _parse_discipline(title),
        "posted_at": posted_at,
        "first_seen_at": job.get("first_seen_at", posted_at),
        "last_seen_at": job.get("last_seen_at"), 
        "status": job.get("status", "open"),
    }
    
    # location_display fallback
    if "location_display" in job:
        card["location_display"] = job["location_display"]
    else:
        # Construct simple display using country_code
        loc_strs = []
        for l in card["locations"]:
            if isinstance(l, dict):
                parts = [p for p in [l.get("city"), l.get("state"), l.get("country_code")] if p]
                loc_strs.append(", ".join(parts))
        card["location_display"] = " | ".join(loc_strs)

    return card

def _normalize_title(t: str) -> str:
    return " ".join(t.lower().split())

def _compare_locations(locs1: List[Any], locs2: List[Any]) -> bool:
    """Return True if locations fit different semantic set."""
    
    def _loc_sig(l):
        # Create a signature for the location
        # Fix: use country_code
        if isinstance(l, str): return l.strip().lower()
        if isinstance(l, dict):
             return (
                 (l.get("city") or "").strip().lower(),
                 (l.get("state") or "").strip().lower(),
                 (l.get("country_code") or "").strip().lower(),
                 (l.get("raw") or "").strip().lower(),
                 l.get("is_remote", False),
                 l.get("is_us", False)
             )
        return str(l)
        
    s1 = set(_loc_sig(l) for l in locs1)
    s2 = set(_loc_sig(l) for l in locs2)
    return s1 != s2

def _detect_changes(prev: Dict[str, Any], curr: Dict[str, Any]) -> Optional[Dict[str, Dict[str, Any]]]:
    """
    Compare two cards (from prev and curr) and return changes dict if meaningful change detected.
    Returns None if no meaningful changes.
    """
    changes = {}
    
    # 1. Title
    if _normalize_title(prev["title"]) != _normalize_title(curr["title"]):
        changes["title"] = {"before": prev["title"], "after": curr["title"]}
        
    # 2. Locations
    if _compare_locations(prev["locations"], curr["locations"]):
        changes["locations"] = {"before": prev["locations"], "after": curr["locations"]}
        
    # 3. is_us_remote / is_us
    if prev["is_us_remote"] != curr["is_us_remote"]:
        changes["is_us_remote"] = {"before": prev["is_us_remote"], "after": curr["is_us_remote"]}
        
    # 4. Status
    if prev["status"] != curr["status"]:
        changes["status"] = {"before": prev["status"], "after": curr["status"]}
        
    # 5. posted_at
    # Only treat posted_at as changed if: previous.posted_at is null and current.posted_at is non-null.
    p_date = prev.get("posted_at")
    c_date = curr.get("posted_at")
    
    if p_date is None and c_date is not None:
        changes["posted_at"] = {"before": None, "after": c_date}
        
    if not changes:
        return None
        
    return changes

def get_previous_snapshot_path(snapshot_dir: str, current_ts: str) -> Optional[str]:
    """Find the most recent snapshot in snapshot_dir before current_ts."""
    # Pattern: {timestamp}.json (standard ISO format or similar)
    pattern = os.path.join(snapshot_dir, "*.json")
    files = glob.glob(pattern)
    
    valid_files = []
    for f in files:
        fname = os.path.basename(f)
        # Assuming filename IS the timestamp.json
        ts_str = fname.replace(".json", "")
        
        # Skip if it is the current one (if it exists)
        if ts_str == current_ts:
            continue
            
        try:
            if ts_str < current_ts:
                valid_files.append((ts_str, f))
        except:
            continue
            
    if not valid_files:
        return None
        
    # Sort by TS descending
    valid_files.sort(key=lambda x: x[0], reverse=True)
    return valid_files[0][1]

MAX_DIFF_GAP_DAYS = int(os.getenv("MAX_DIFF_GAP_DAYS", "3"))

def _parse_ts_date(ts_str: Optional[str]):
    if not ts_str:
        return None
    try:
        clean = ts_str.split("T")[0]
        return datetime.strptime(clean, "%Y-%m-%d").date()
    except Exception:
        return None

def _is_post_gap_restart() -> Tuple[bool, Optional[str]]:
    """
    Check if this is the first run after a scraping gap from metadata.
    Returns (is_gap_restart, gap_end_date) tuple.
    """
    try:
        import sqlite3
        db_path = database_path()
        if not os.path.exists(db_path):
            return False, None
            
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='run_metadata'")
        if not cursor.fetchone():
            conn.close()
            return False, None
        
        cursor.execute("SELECT value FROM run_metadata WHERE key='scraping_gap'")
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return False, None
            
        gap_info = json.loads(row[0])
        return True, gap_info.get("end_date")
    except Exception as e:
        print(f"Error checking gap status: {e}")
        return False, None

def _has_post_gap_baseline(company_slug: str) -> bool:
    """Check if we already have a post-gap baseline snapshot for this company in metadata."""
    try:
        import sqlite3
        db_path = database_path()
        if not os.path.exists(db_path):
            return False
            
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM run_metadata WHERE key='post_gap_baseline_companies'")
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return False
            
        baselines = json.loads(row[0])
        return company_slug in baselines
    except Exception:
        return False

def _mark_post_gap_baseline(company_slug: str):
    """Mark a company as having a post-gap baseline snapshot in metadata."""
    try:
        import sqlite3
        db_path = database_path()
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT value FROM run_metadata WHERE key='post_gap_baseline_companies'")
        row = cursor.fetchone()
        baselines = json.loads(row[0]) if row else []
        
        if company_slug not in baselines:
            baselines.append(company_slug)
            cursor.execute(
                "INSERT OR REPLACE INTO run_metadata (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
                ('post_gap_baseline_companies', json.dumps(baselines))
            )
            conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error marking baseline: {e}")

def generate_diff(company_slug, current_ts, current_snapshot_data, snapshot_dir, diff_dir, logger=None):
    """File adapter for legacy tools. New runs use the same comparison in SQLite."""
    prev_path = get_previous_snapshot_path(snapshot_dir, current_ts)
    prev_ts, previous = None, []
    if prev_path:
        prev_ts = os.path.splitext(os.path.basename(prev_path))[0]
        with open(prev_path, encoding="utf-8") as f:
            previous = json.load(f)
    result = build_diff(company_slug, current_ts, current_snapshot_data, prev_ts, previous, logger, check_epoch=True)
    os.makedirs(diff_dir, exist_ok=True)
    suffix = "_baseline" if result.get("gap_baseline") else ""
    path = os.path.join(diff_dir, f"jobs_diff_{company_slug}_{current_ts}{suffix}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    return path


def build_diff(company_slug, current_ts, current_snapshot_data, prev_ts, previous, logger=None,
               *, check_epoch=False):
    card_map_curr = {}
    for job in current_snapshot_data:
        card = _create_job_card(job)
        if card["job_key"]:
            card_map_curr[str(card["job_key"])] = card
    curr_d = _parse_ts_date(current_ts)
    prev_d = _parse_ts_date(prev_ts)
    gap_days = (curr_d - prev_d).days if curr_d and prev_d else None

    # Determine if this run should be a baseline:
    # 1. No previous snapshot exists
    # 2. Elapsed time between snapshots exceeds MAX_DIFF_GAP_DAYS
    # 3. Manual post-gap restart registered in run_metadata
    is_gap = False
    if prev_ts is None:
        is_gap = True
        gap_reason = "initial snapshot"
    elif gap_days is not None and gap_days > MAX_DIFF_GAP_DAYS:
        is_gap = True
        gap_reason = f"{gap_days}-day gap between snapshots ({prev_ts} -> {current_ts}, threshold {MAX_DIFF_GAP_DAYS}d)"
    elif check_epoch:
        is_gap_restart, gap_end_date = _is_post_gap_restart()
        has_baseline = _has_post_gap_baseline(company_slug)
        curr_d_str = str(curr_d) if curr_d else None
        if is_gap_restart and not has_baseline and (gap_end_date and curr_d_str == gap_end_date):
            is_gap = True
            gap_reason = "metadata epoch restart"
            _mark_post_gap_baseline(company_slug)

    if is_gap:
        msg = f"{company_slug}: Treating as fresh baseline ({gap_reason}) -- skipping diff to avoid phantom signals."
        if logger:
            logger.info(msg)
        else:
            print(msg)

        summary = {
            "added": len(card_map_curr),
            "removed": 0,
            "changed": 0,
            "us_added": sum(1 for c in card_map_curr.values() if c["is_us"]),
            "us_remote_added": sum(1 for c in card_map_curr.values() if c["is_us_remote"]),
            "senior_plus_added": sum(1 for c in card_map_curr.values() if c["seniority"] in ["Senior", "Staff+"]),
            "post_gap_baseline": True,
            "gap_days": gap_days,
        }

        diff_output = {
            "company_slug": company_slug,
            "current_snapshot_ts": current_ts,
            "previous_snapshot_ts": prev_ts,
            "gap_baseline": True,
            "gap_days": gap_days,
            "summary": summary,
            "added": list(card_map_curr.values()),
            "removed": [],
            "changed": []
        }

        return diff_output

    card_map_prev = {}
    for job in previous:
        card = _create_job_card(job)
        if card["job_key"]:
            card_map_prev[str(card["job_key"])] = card

    # Compute Diff
    curr_keys = set(card_map_curr.keys())
    prev_keys = set(card_map_prev.keys())
    
    added_keys = curr_keys - prev_keys
    removed_keys = prev_keys - curr_keys
    common_keys = curr_keys & prev_keys
    
    added_cards = [card_map_curr[k] for k in added_keys]
    removed_cards = [card_map_prev[k] for k in removed_keys]
    
    changed_cards = []
    
    for k in common_keys:
        prev_card = card_map_prev[k]
        curr_card = card_map_curr[k]
        
        changes = _detect_changes(prev_card, curr_card)
        if changes:
            c_copy = curr_card.copy()
            c_copy["changes"] = changes
            changed_cards.append(c_copy)
            
    # Analytics
    summary = {
        "added": len(added_cards),
        "removed": len(removed_cards),
        "changed": len(changed_cards),
        "us_added": sum(1 for c in added_cards if c["is_us"]),
        "us_remote_added": sum(1 for c in added_cards if c["is_us_remote"]),
        "senior_plus_added": sum(1 for c in added_cards if c["seniority"] in ["Senior", "Staff+"]),
    }
    
    diff_output = {
        "company_slug": company_slug,
        "current_snapshot_ts": current_ts,
        "previous_snapshot_ts": prev_ts,
        "summary": summary,
        "added": added_cards,
        "removed": removed_cards,
        "changed": changed_cards
    }
    
    return diff_output
