# Hiring Trend Tracker

Track US engineering, data and AI openings across public job boards. The Windows desktop app runs scans, shows the changes since the previous day, and manages an optional background schedule. The CLI and the existing Streamlit views read the same local database.

## Download for Windows

**Windows 10 or 11 · x64 · Python included**

[Windows downloads and previews](docs/download.md) · [Latest stable installer (.exe)](https://github.com/krishna-dhulipalla/Hiring-Trend-Tracker/releases/latest/download/HiringTrendTracker-Setup-x64.exe)

Until the first stable release, use the preview instructions on the downloads page.

### First run

1. Close any running scans and tracker windows before upgrading. Run `HiringTrendTracker-Setup-x64.exe` with [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) installed. Setup installs the app for your Windows account.
2. Start **Hiring Trend Tracker** from Start or the desktop. No terminal or Streamlit server is needed.
3. **Existing users** should import their old `news.db` from **Storage → Choose database** before running a scan. See [Migrating](#migrating) below.
4. Open **Companies** to review the starter list, pause boards you don't want, or add a company. Press the play button on one company to try it first. **Run scan** checks every active board.
5. Open **Schedule** to choose a script, preview the next run and enable it. Disable any old batch-file or cron schedules to avoid redundant scans.

The first scan is an inventory. New and closed counts need another scan on a different UTC day. An opening that disappears from a board is counted as closed, which does not tell us whether anyone was hired.

## Use the desktop app

| View | What you can do |
| --- | --- |
| Overview | Compare 7, 14 or 30 days of changes, see missing observations, filter by growth and star companies. The momentum label always uses seven days. |
| Open roles | Search titles and locations, filter by company and open an HTTPS posting in the default browser. |
| Companies | Add a public board, edit its name or ticker, pause or resume scans, and inspect open, new, removed or edited listings by date. |
| Run history | Inspect results and per-company errors, stop after the current step, or open reports and logs. |
| Schedule | Choose a script, set a daily, weekday or cron schedule and preview the next run. |
| Storage | See database size, import legacy history, make a verified SQLite backup or reclaim free space. |

**Add company** accepts public careers URLs such as `https://jobs.ashbyhq.com/acme`, `https://jobs.lever.co/acme`, `https://job-boards.greenhouse.io/acme`, `https://careers.smartrecruiters.com/Acme` and `https://acme.wd5.myworkdayjobs.com/en-US/External`. These are examples. Use the company's actual board identifier, preserving case. For the first four providers you can also choose the platform and enter the ID. A URL checks the format locally. The first scan checks availability.

The company slug identifies a history across all providers. Workday uses the tenant as the slug and currently supports one site per tenant. Pausing preserves its records. The Google, Apple, Amazon, Uber, Netflix and 10x Genomics adapters are bundled custom integrations. They may need updates as those websites change. The old Meta adapter relied on a copied browser session and is retired.

### Upgrading from 2.0

Use **Storage → Back up now** and wait for active scans to finish. Close the app and install the update over the existing copy. The first launch refreshes built-in sources and adds 40 employers with active boards, including OpenAI, LangChain, Datadog, Waymo and Airbyte. Review newly enabled employers in **Companies** before your next scheduled scan. You can pause any you don't want to follow. Existing company names, tickers, pauses, stars, local history and schedules are preserved. A replacement board starts a new comparison baseline on its first complete scan.

### Recover a partial scan

Open **Run history → Details** and select **Retry failed boards** to scan only the failed companies that are still active. Use **Retry** for one company. For scans from 2.0 this works with job-only runs when the company name still matches exactly one entry. Run a full scan to include newly added boards.

A board with no listings is flagged for review. A board with listings but no roles matching your filters is a different result. Workday may ask for browser verification or limit requests. Use **Careers page** to check openings directly when this happens. The app keeps the last successful observation and never counts a failed request as a closure.

### Scripts and scheduling

Use the arrow beside **Run scan** for a jobs scan, jobs plus news, news only, signal recalculation or a JSON report. A scan updates the board, calculates signals and writes a report. Jobs run in a separate process and continue when the window closes. A per-user lock prevents overlapping runs, including from the CLI. Stop requests take effect at the next progress checkpoint.

One optional recurring task supports daily, weekdays and standard five-field cron in Windows local time. For example, `30 6 * * 1-5` runs at 6:30 AM Monday through Friday, and `0 */6 * * *` runs every six hours. Windows Task Scheduler checks once a minute while the user is signed in. Windows power and task policies apply. On the next available check, a missed deadline runs once. Disabling the schedule removes the registered task.

News is optional. Open **Storage → Open folder** and save the following in a file named `.env`. Set only the keys you use. Restart the app to refresh the status. Finnhub needs a ticker. Keep this file private.

```dotenv
GNEWS_API_KEY=
FINNHUB_API_KEY=
```

## Migrating

**Copy your old database and any accompanying `data` directory outside the repository before switching branches or pulling.** The new tree no longer tracks databases or run output. An unchanged tracked database will disappear from the checkout when switching to this version. Do not overwrite a newer local database with the repository's older copy.

- If needed, the [previously committed news.db](https://github.com/krishna-dhulipalla/Hiring-Trend-Tracker/blob/0936133a0dd1de698389f958fa1ec015f161c439/news.db) and [February archive](https://github.com/krishna-dhulipalla/Hiring-Trend-Tracker/blob/0936133a0dd1de698389f958fa1ec015f161c439/news_2026_02_12_archive.db) remain in Git history.
- Choose the old `news.db` in **Storage** before the first scan. The import reads the source without modifying it and copies known analytics, news, lifecycle and starred-company columns into an empty database. It also reads the last two filtered snapshots per known board, if present in `data/filtered/<platform>/<slug>` beside the file.
- Previous JSON diff files and custom configuration edits are not imported. Add extra boards in the app. With only a database, the app uses last-seen roles where available. The next scan establishes a new comparison baseline if there is no matching snapshot.

## Storage and recovery

The default location is `%LOCALAPPDATA%\HiringTrendTracker` on Windows and `$XDG_DATA_HOME/HiringTrendTracker` (normally `~/.local/share/HiringTrendTracker`) on Linux. To use a different local directory set `HTT_HOME` to an absolute path before launching. Use the same value for all entry points. Disable the schedule before changing the data folder, then enable it again in the new location.

| Data | Retention |
| --- | --- |
| `news.db` | Companies, preferences, schedule, news, daily totals, lifecycle and signal history |
| Compressed snapshots inside SQLite | Latest two scan days for each company |
| Detailed changes | 90 calendar days relative to that board's latest successful scan |
| Run history and individual outcomes | 90 days, pruned on subsequent runs |
| `logs/`, `reports/` | Up to 30 daily logs and 60 generated reports |
| `backups/` | User-initiated SQLite copies, kept until you remove them |

SQLite uses WAL and commits one company at a time. Use **Back up now** while the app is open so outstanding WAL changes are included. Keep a second copy on a separate drive. To restore a full backup, disable scheduling, finish any scans and exit the app. Move the current `news.db`, `news.db-wal` and `news.db-shm` files together into a separate safety folder if present. Copy the backup into the data directory as `news.db`, then reopen and review the schedule. API keys and report files are separate. Uninstalling preserves this data directory.

## Run from source

Use Python 3.12 or 3.13. Install `requirements-core.txt` for the CLI only or `requirements.txt` for both dashboards on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python tracker.py
```

```sh
python -m src.main --init-db
python -m src.main --jobs --company anthropic
python -m src.main --all --days 7
python -m src.main --signals
python -m src.main --report
python -m streamlit run dashboard/Overview.py
```

CLI exit codes are 0 for success, 1 for failure, 2 for partial results, 3 for cancellation and 4 for a busy worker. The optional Linux notification script requires an explicit `CHAT_ID`. It is never invoked by the desktop.

## Test and build the offline installer

```sh
python -m pip install -r requirements-core.txt pytest
python -m pytest -q
python packaging/build_windows.py
```

Building requires Internet access and NSIS 3 (`makensis` on PATH or set `MAKENSIS` to the executable path). The builder verifies the Python embeddable distribution against a pinned SHA-256, installs pinned Windows packages, stages application files only and writes `dist/HiringTrendTracker-Setup-x64.exe`. It can cross-build on Linux. Use `packaging/check_windows.py` with the installed `app\python.exe` on a Windows test account to check task registration, execution and WebView2 startup. The test creates and removes a temporary task.

Filtering is defined in `src/config/__init__.py` and `src/utils.py`. A break longer than `MAX_DIFF_GAP_DAYS` (default 3) starts a new baseline. A failed page or an unexpected zero after a non-empty scan keeps the last good data and appears in Run history. Inspect the board before relying on old counts. Repeated scans on the same UTC date replace that day's comparison against the previous scan day.

## Project information

[Privacy policy](PRIVACY.md) · [Code signing policy](docs/code-signing.md) · [Release guide](docs/windows-releases.md) · [MIT license](LICENSE)
