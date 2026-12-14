# Hiring Trend Tracker privacy policy

This policy covers the Windows desktop app and its scheduled worker. You can use the app without a tracker account. The app has no tracker-operated analytics or crash reporting service and does not upload your database to the maintainer.

## On your PC

Company selections, starred companies, job history, schedules, run results and optional news are stored locally. Logs, reports, backups and optional news API keys are also local. The default location is `%LOCALAPPDATA%\HiringTrendTracker`. Use **Storage → Open folder** to find it if you changed the location.

Keep the data folder private. API keys in `.env` are plain text. Before sharing a report, log or screenshot, check for keys, local paths, company selections and other information you want to keep private.

## Network requests

- Manual and scheduled scans contact the selected employers' public job boards. Requests include the board identifier and any search or paging parameters. The employer or job board can see the network address making the request. Its own privacy policy applies. Pause a company to exclude it from scheduled scans.
- Optional news requests send company search terms or stock tickers, dates and the corresponding API key to [GNews](https://gnews.io/legal/privacy-policy) or [Finnhub](https://finnhub.io/). Leave keys unset to disable those integrations.
- Opening a posting launches the linked site in your browser. That site may collect data under its own policies. The tracker does not handle job applications.
- Downloads are hosted by [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement). Windows and the WebView2 runtime are covered by [Microsoft's privacy statement](https://www.microsoft.com/privacy/privacystatement).

## Control and deletion

Disable **Schedule** to stop future background checks. Finish active scans and close the app before removing local files. Uninstalling preserves the data folder so you can reinstall without losing history. Delete that folder and any separately saved backups to remove local tracker data. See [storage and recovery](README.md#storage-and-recovery) for retention periods.

For questions, [open an issue](https://github.com/krishna-dhulipalla/Hiring-Trend-Tracker/issues) without personal information, private logs or credentials.
