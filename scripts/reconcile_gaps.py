#!/usr/bin/env python3
"""
Reconcile Historical Date Gaps

Scans historical diff records and JSON files to detect runs that occurred after
a gap > MAX_DIFF_GAP_DAYS (e.g. 3 days). Marks them as `is_gap_baseline = 1`
in SQLite database and recomputes signals so historical dashboard analytics
are clean and free of phantom spikes.
"""

import os
import sys
from datetime import datetime

# Ensure repo root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.news.models import get_connection, init_db
from src.analytics.signal_engine import compute_and_store_signals

MAX_DIFF_GAP_DAYS = int(os.getenv("MAX_DIFF_GAP_DAYS", "3"))

def _parse_ts_date(ts_str):
    if not ts_str:
        return None
    try:
        clean = ts_str.split("T")[0]
        return datetime.strptime(clean, "%Y-%m-%d").date()
    except Exception:
        return None

def reconcile_gaps():
    print(f"Scanning job_diffs_daily for gaps > {MAX_DIFF_GAP_DAYS} days...")
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    query = """
    WITH DateDiffs AS (
        SELECT 
            rowid,
            company_slug,
            date,
            added_count,
            removed_count,
            is_gap_baseline,
            LAG(date) OVER (PARTITION BY company_slug ORDER BY date ASC) as prev_date
        FROM job_diffs_daily
    )
    SELECT rowid, company_slug, date, prev_date, added_count, removed_count
    FROM DateDiffs
    WHERE prev_date IS NOT NULL 
      AND (julianday(date) - julianday(prev_date)) > ?
      AND COALESCE(is_gap_baseline, 0) = 0
    """
    rows = cur.execute(query, (MAX_DIFF_GAP_DAYS,)).fetchall()
    print(f"Found {len(rows)} rows with > {MAX_DIFF_GAP_DAYS} day gap not marked as gap baseline.")

    affected_dates = set()
    for row_id, slug, dt, prev_dt, added, rem in rows:
        gap = int(round(datetime.strptime(dt, "%Y-%m-%d").timestamp() - datetime.strptime(prev_dt, "%Y-%m-%d").timestamp()) / 86400)
        cur.execute("UPDATE job_diffs_daily SET is_gap_baseline=1 WHERE rowid=?", (row_id,))
        cur.execute("DELETE FROM job_diffs_discipline_daily WHERE company_slug=? AND date=?", (slug, dt))
        affected_dates.add(dt)
        print(f"  Flagged {slug} on {dt} (gap: {gap}d from {prev_dt}, was +{added}/-{rem})")

    conn.commit()
    conn.close()

    print(f"\nUpdated {len(rows)} database rows as gap baselines.")
    
    # Recompute signals for affected dates
    if affected_dates:
        print(f"\nRecomputing signals for {len(affected_dates)} affected dates: {sorted(list(affected_dates))}")
        for date_str in sorted(list(affected_dates)):
            ts_str = f"{date_str}T12-00-00Z"
            try:
                compute_and_store_signals(ts_str, lookback_days=7)
                print(f"  [OK] Recomputed signals for {date_str}")
            except Exception as e:
                print(f"  [X] Failed signal recomputation for {date_str}: {e}")
                
    print("\n[OK] Gap reconciliation completed successfully!")

if __name__ == "__main__":
    reconcile_gaps()
