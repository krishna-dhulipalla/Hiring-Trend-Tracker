"""Compatibility entry point for scripts and the daily scheduler."""

import argparse

from src.companies import companies
from src.news.models import init_db, db_path
from src.runner import run, Busy


def load_companies():
    init_db()
    return companies()


def main():
    parser = argparse.ArgumentParser(description="Hiring Trend Tracker")
    for task in ("jobs", "news", "signals", "report", "all"):
        parser.add_argument("--" + task, action="store_true")
    parser.add_argument("--init-db", action="store_true")
    parser.add_argument("--days", type=int, default=7, help="Days of news to request")
    parser.add_argument("--company", help="Only scan this active board ID")
    args = parser.parse_args()
    tasks = [task for task in ("jobs", "news", "signals", "report", "all") if getattr(args, task)]
    if args.init_db:
        init_db()
        print(f"Initialized {db_path()}")
        if not tasks:
            return 0
    if len(tasks) > 1 and set(tasks) != {"jobs", "news"}:
        parser.error("Select a single task or use --all.")
    task = tasks[0] if len(tasks) == 1 else "all"
    try:
        return run(task, slug=args.company, days=args.days)
    except Busy as exc:
        print(exc)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
