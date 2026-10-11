import os
import sys
import json
import shutil
import tempfile
import sqlite3
from datetime import datetime, timedelta

# Ensure src is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.jobs import diff
from src.analytics import daily_sync, lifespan, signal_engine
from src.news.models import init_db, get_connection

def test_gap_safety_suite():
    print("=== Running Gap Safety Test Suite ===")
    
    # Create temporary directories for test snapshots and diffs
    test_dir = tempfile.mkdtemp(prefix="test_gap_safety_")
    snapshot_dir = os.path.join(test_dir, "snapshots")
    diff_dir = os.path.join(test_dir, "diffs")
    os.makedirs(snapshot_dir)
    os.makedirs(diff_dir)
    
    slug = "test-corp"
    
    # 1. Initial snapshot on Day 1
    t1 = "2026-01-01T12-00-00Z"
    jobs_day1 = [
        {"job_key": "job-1", "title": "Software Engineer", "url": "http://test.com/1", "locations": [{"city": "Seattle", "is_us": True}]},
        {"job_key": "job-2", "title": "Machine Learning Engineer", "url": "http://test.com/2", "locations": [{"city": "Seattle", "is_us": True}]}
    ]
    with open(os.path.join(snapshot_dir, f"{t1}.json"), "w", encoding="utf-8") as f:
        json.dump(jobs_day1, f)
        
    diff_path1 = diff.generate_diff(slug, t1, jobs_day1, snapshot_dir, diff_dir)
    with open(diff_path1, "r", encoding="utf-8") as f:
        d1 = json.load(f)
    assert d1.get("gap_baseline") is True, "First run should be a baseline"
    assert d1["summary"]["added"] == 2
    assert d1["summary"]["removed"] == 0
    print("[OK] Initial snapshot treated as baseline")
    
    # 2. Consecutive day snapshot on Day 2 (1 day gap)
    t2 = "2026-01-02T12-00-00Z"
    jobs_day2 = [
        {"job_key": "job-1", "title": "Software Engineer", "url": "http://test.com/1", "locations": [{"city": "Seattle", "is_us": True}]},
        {"job_key": "job-3", "title": "Data Scientist", "url": "http://test.com/3", "locations": [{"city": "Seattle", "is_us": True}]}
    ]
    with open(os.path.join(snapshot_dir, f"{t2}.json"), "w", encoding="utf-8") as f:
        json.dump(jobs_day2, f)
        
    diff_path2 = diff.generate_diff(slug, t2, jobs_day2, snapshot_dir, diff_dir)
    with open(diff_path2, "r", encoding="utf-8") as f:
        d2 = json.load(f)
    assert d2.get("gap_baseline") is not True, "1-day gap should NOT be a baseline"
    assert d2["summary"]["added"] == 1, "job-3 should be added"
    assert d2["summary"]["removed"] == 1, "job-2 should be removed"
    print("[OK] Consecutive day correctly computes regular diff (+1, -1)")
    
    # 3. Snapshot after a long hiatus: Day 20 (18-day gap)
    t3 = "2026-01-20T12-00-00Z"
    jobs_day20 = [
        {"job_key": "job-1", "title": "Software Engineer", "url": "http://test.com/1", "locations": [{"city": "Seattle", "is_us": True}]},
        {"job_key": "job-4", "title": "AI Researcher", "url": "http://test.com/4", "locations": [{"city": "Seattle", "is_us": True}]}
    ]
    with open(os.path.join(snapshot_dir, f"{t3}.json"), "w", encoding="utf-8") as f:
        json.dump(jobs_day20, f)
        
    diff_path3 = diff.generate_diff(slug, t3, jobs_day20, snapshot_dir, diff_dir)
    with open(diff_path3, "r", encoding="utf-8") as f:
        d3 = json.load(f)
    assert d3.get("gap_baseline") is True, "18-day gap must be detected as a baseline!"
    assert d3.get("gap_days") == 18
    assert d3["summary"]["removed"] == 0, "Gap baseline must NOT report phantom removals"
    assert len(d3["removed"]) == 0
    print("[OK] 18-day gap automatically detected and treated as baseline (no phantom removals)")
    
    # 4. Verify lifespan lifecycle sync doesn't close jobs on gap baseline
    lifespan.sync_job_lifecycle(slug, t3, jobs_day20, d3)
    conn = get_connection()
    c = conn.cursor()
    # job-3 was removed in the gap, but because t3 was a gap baseline, job-3 should NOT be closed as of 2026-01-20!
    closed_date = c.execute("SELECT closed_date FROM job_lifecycle WHERE company_slug=? AND job_key='job-3'", (slug,)).fetchone()
    if closed_date:
        assert closed_date[0] != "2026-01-20", "Job removed during hiatus must not be falsely stamped with closed_date=resumption date"
    conn.close()
    print("[OK] Lifespan protection verified: missing jobs not falsely closed on resumption date")
    
    # Clean up temp files and test DB rows
    shutil.rmtree(test_dir, ignore_errors=True)
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM job_diffs_daily WHERE company_slug=?", (slug,))
    c.execute("DELETE FROM job_lifecycle WHERE company_slug=?", (slug,))
    c.execute("DELETE FROM company_open_now_daily WHERE company_slug=?", (slug,))
    c.execute("DELETE FROM company_signals_daily WHERE company_slug=?", (slug,))
    conn.commit()
    conn.close()
    
    print("\n=== ALL GAP SAFETY TESTS PASSED! ===")

if __name__ == "__main__":
    test_gap_safety_suite()
