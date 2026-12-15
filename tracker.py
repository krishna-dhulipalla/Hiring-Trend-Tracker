"""Windowed entry point used by the installer, shortcuts and scheduled task."""

import argparse
import os
import sys
import traceback
from datetime import datetime


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tick", action="store_true")
    parser.add_argument("--run")
    parser.add_argument("--company")
    parser.add_argument("--home")
    parser.add_argument("--retry-run", type=int)
    parser.add_argument("--disable-schedule", action="store_true")
    args = parser.parse_args()
    if args.home:
        os.environ["HTT_HOME"] = args.home

    from src.news.models import db_path, home
    from src import runner, schedule

    if sys.stdout is None or sys.stderr is None:
        sys.stderr = sys.stdout = open(os.devnull, "w")
    try:
        if args.disable_schedule:
            if db_path().exists() and schedule.read_schedule()["enabled"]:
                schedule.configure("jobs", "30 6 * * *", False)
        elif args.tick:
            if db_path().exists():
                return runner.run(None, origin="schedule")
        elif args.run:
            return runner.run(
                args.run, origin="desktop", slug=args.company, retry_run=args.retry_run
            )
        else:
            from src.desktop.service import start

            start()
    except runner.Busy:
        return 0 if args.tick else 4
    except Exception as exc:
        home().mkdir(parents=True, exist_ok=True)
        with open(home() / "startup.log", "a", encoding="utf-8") as log:
            print(datetime.now().isoformat(), file=log)
            traceback.print_exc(file=log)
        if os.name == "nt" and not (args.tick or args.run or args.disable_schedule):
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None, f"{exc}\n\nSee {home() / 'startup.log'}", "Hiring Trend Tracker", 16
            )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
