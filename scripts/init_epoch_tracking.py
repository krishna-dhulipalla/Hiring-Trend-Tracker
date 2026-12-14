#!/usr/bin/env python3
"""
Initialize epoch tracking and mark the scraping gap in the database.
This script should be run once when resuming scraping after a long pause.
"""
import json
from datetime import datetime, timezone

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.news.models import init_db, get_connection

def init_epoch_tracking():
    init_db()
    conn = get_connection()
    cursor = conn.cursor()

    # Create metadata table for tracking epochs and gaps
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS run_metadata (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT UNIQUE NOT NULL,
        value TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    last = cursor.execute("SELECT MAX(date) FROM job_diffs_daily WHERE date < ?", (today,)).fetchone()[0]
    if not last:
        conn.close()
        print("No previous snapshot found.")
        return
    for key, value in (
        ("scraping_gap", {"start_date": last, "end_date": today}),
        ("post_gap_baseline_companies", []),
    ):
        cursor.execute("""INSERT OR REPLACE INTO run_metadata (key,value,updated_at)
                       VALUES (?,?,CURRENT_TIMESTAMP)""", (key,json.dumps(value)))
    conn.commit()
    conn.close()
    print(f"Recorded legacy snapshot gap from {last} to {today}.")


if __name__ == "__main__":
    init_epoch_tracking()
