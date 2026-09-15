#!/usr/bin/env python3
"""
Initialize epoch tracking and mark the scraping gap in the database.
This script should be run once when resuming scraping after a long pause.
"""
import sqlite3
import json
from datetime import datetime

DB_PATH = "news.db"

def init_epoch_tracking():
    conn = sqlite3.connect(DB_PATH)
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
    
    today = datetime.utcnow().strftime("%Y-%m-%d")
    
    # Insert the gap marker
    gap_data = {
        "start_date": "2026-02-12",
        "end_date": today,
        "reason": "Paused - API rate limits",
        "duration_days": 41
    }
    cursor.execute('''
    INSERT OR REPLACE INTO run_metadata (key, value, created_at, updated_at)
    VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
    ''', ('scraping_gap', json.dumps(gap_data)))
    
    # Insert the new epoch marker (epoch 2)
    epoch2_data = {
        "epoch_id": 2,
        "start_date": today,
        "description": "Post-gap restart - fresh baseline",
        "notes": "First run after gap should not compute diffs against pre-gap data"
    }
    cursor.execute('''
    INSERT OR REPLACE INTO run_metadata (key, value, created_at, updated_at)
    VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
    ''', ('current_epoch', json.dumps(epoch2_data)))
    
    # Insert initial epoch record (epoch 1)
    epoch1_data = {
        "epoch_id": 1,
        "start_date": "2025-12-06",
        "end_date": "2026-02-12",
        "description": "Initial tracking period"
    }
    cursor.execute('''
    INSERT OR REPLACE INTO run_metadata (key, value, created_at, updated_at)
    VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
    ''', ('epoch_1', json.dumps(epoch1_data)))
    
    # Create a table to track which dates should NOT be used for diff computation
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS diff_exclusions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_slug TEXT NOT NULL,
        excluded_date TEXT NOT NULL,
        reason TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(company_slug, excluded_date)
    )
    ''')
    
    # Get the last pre-gap date
    cursor.execute('SELECT MAX(date) FROM job_diffs_daily')
    last_pre_gap = cursor.fetchone()[0]
    
    if last_pre_gap:
        print(f"Last pre-gap date: {last_pre_gap}")
        print(f"Gap period: {last_pre_gap} to {today}")
        print(f"Gap duration: 41 days")
    else:
        print("No pre-gap data found")
    
    conn.commit()
    
    # Verify
    cursor.execute('SELECT * FROM run_metadata')
    print('\nRun metadata table created:')
    for row in cursor.fetchall():
        print(f'  ID={row[0]}, key={row[1]}, value={row[2][:50]}...')
    
    conn.close()
    print("\n✓ Epoch tracking initialized successfully")

if __name__ == "__main__":
    init_epoch_tracking()
