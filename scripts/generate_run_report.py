#!/usr/bin/env python3
import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / 'news.db'
REPORT_DIR = ROOT / 'reports'


def q(conn, sql, params=()):
    cur = conn.cursor()
    cur.execute(sql, params)
    cols = [d[0] for d in cur.description] if cur.description else []
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def latest_date(conn, table):
    cur = conn.cursor()
    row = cur.execute(f"SELECT MAX(date) FROM {table}").fetchone()
    return row[0] if row and row[0] else None


def build_report(run_date=None, lookback_days=7):
    conn = sqlite3.connect(DB_PATH)
    try:
        if run_date is None:
            run_date = latest_date(conn, 'company_signals_daily') or latest_date(conn, 'job_diffs_daily')
        if run_date is None:
            raise SystemExit('No analytics data found in news.db')

        start = datetime.strptime(run_date, '%Y-%m-%d')
        # keep SQL simple; use SQLite date arithmetic

        board = q(conn, """
            SELECT
                s.company_slug,
                s.date,
                s.lookback_days,
                s.momentum_label,
                s.momentum_state,
                s.momentum_score,
                s.is_mover,
                s.mover_reason,
                s.timing_hint,
                s.timing_confidence,
                s.headline_title,
                s.headline_url,
                COALESCE(w.added_window, 0) AS added_window,
                COALESCE(w.removed_window, 0) AS removed_window,
                COALESCE(w.changed_window, 0) AS changed_window,
                COALESCE(w.added_window, 0) - COALESCE(w.removed_window, 0) AS net_window,
                COALESCE(o.open_now_count, 0) AS open_now_count
            FROM company_signals_daily s
            LEFT JOIN (
                SELECT
                    company_slug,
                    SUM(added_count) AS added_window,
                    SUM(removed_count) AS removed_window,
                    SUM(changed_count) AS changed_window
                FROM job_diffs_daily
                WHERE date >= date(?, ?) AND date <= ?
                  AND COALESCE(is_gap_baseline, 0) = 0
                GROUP BY company_slug
            ) w ON w.company_slug = s.company_slug
            LEFT JOIN company_open_now_daily o
              ON o.company_slug = s.company_slug AND o.date = s.date
            WHERE s.date = ? AND s.lookback_days = ?
            ORDER BY s.momentum_score DESC, s.company_slug ASC
        """, (run_date, f'-{lookback_days-1} days', run_date, run_date, int(lookback_days)))

        gap_rows = q(conn, """
            SELECT company_slug, date, added_count, removed_count, changed_count
            FROM job_diffs_daily
            WHERE date = ? AND COALESCE(is_gap_baseline, 0) = 1
            ORDER BY added_count DESC, company_slug ASC
        """, (run_date,))

        movers = [r for r in board if int(r.get('is_mover') or 0) == 1]
        top_movers = movers[:15]
        top_scores = board[:15]

        report = {
            'report_type': 'hiring-trend-tracker-run-report',
            'generated_at': datetime.utcnow().isoformat() + 'Z',
            'run_date': run_date,
            'lookback_days': int(lookback_days),
            'summary': {
                'companies_in_board': len(board),
                'movers': len(movers),
                'gap_baselines_today': len(gap_rows),
                'top_score_companies': [r['company_slug'] for r in top_scores[:5]],
                'top_movers': [r['company_slug'] for r in top_movers[:5]],
            },
            'checks': {
                'gap_baselines_excluded_from_windows': True,
                'dashboard_should_ignore_gap_baselines_in_job_diffs_daily': True,
                'signal_engine_should_ignore_gap_baselines': True,
            },
            'top_movers': top_movers,
            'top_scores': top_scores,
            'gap_baselines_today': gap_rows,
        }
        return report
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser(description='Generate agent-friendly run report from Hiring Trend Tracker analytics DB')
    ap.add_argument('--date', dest='run_date', help='Run date in YYYY-MM-DD')
    ap.add_argument('--lookback-days', type=int, default=7)
    ap.add_argument('--output', help='Output JSON path')
    args = ap.parse_args()

    report = build_report(run_date=args.run_date, lookback_days=args.lookback_days)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = Path(args.output) if args.output else REPORT_DIR / f"run-report-{report['run_date']}.json"
    out.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(str(out))


if __name__ == '__main__':
    main()
