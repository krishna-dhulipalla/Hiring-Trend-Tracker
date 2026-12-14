import os
import requests
import time
import random
from datetime import datetime, timezone, timedelta


class GNewsAPIError(Exception):
    pass


class GNewsQuotaExceeded(GNewsAPIError):
    pass


class GNewsFetcher:
    def __init__(self):
        self.api_key = os.getenv("GNEWS_API_KEY")
        self.base_url = "https://gnews.io/api/v4/search"  # v4 is current
        self.session = requests.Session()

        # GNews often enforces short-window rate limits in addition to daily quotas.
        # Default is conservative to avoid burst 429s when looping many companies.
        try:
            rpm = float(os.getenv("GNEWS_REQUESTS_PER_MINUTE", "18"))
            self.min_interval_seconds = 60.0 / max(rpm, 1.0)
        except ValueError:
            self.min_interval_seconds = 60.0 / 18.0

        try:
            self.max_retries = int(os.getenv("GNEWS_MAX_RETRIES", "3"))
        except ValueError:
            self.max_retries = 3

        self._last_request_at = 0.0

    def _throttle(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if elapsed < self.min_interval_seconds:
            time.sleep(self.min_interval_seconds - elapsed)
        self._last_request_at = time.monotonic()

    def _extract_error_text(self, resp: requests.Response) -> str:
        try:
            payload = resp.json()
            if isinstance(payload, dict):
                # GNews commonly returns {"errors": [...]} or {"message": "..."}.
                if "message" in payload and isinstance(payload["message"], str):
                    return payload["message"]
                if "errors" in payload:
                    return str(payload["errors"])
            return str(payload)
        except Exception:
            return (resp.text or "").strip()

    def _looks_like_daily_quota(self, text: str) -> bool:
        t = (text or "").lower()
        # Avoid treating short-window throttling as "quota exhausted".
        return ("quota" in t) or ("daily" in t) or ("per day" in t)

    def fetch_company_news(self, company_name: str, days_back: int = 7):
        if not self.api_key:
            print("No GNews API Key")
            return []

        from_date = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )

        # Query: "Company Name" AND (funding OR layoff OR ...)
        # Using strict phrases can help
        keywords = "funding OR layoff OR acquisition OR launch OR hiring OR raised"
        q = f'"{company_name}" AND ({keywords})'

        params = {
            "q": q,
            "apikey": self.api_key,
            "lang": "en",
            "country": "us",
            "max": 10,
            "sortby": "publishedAt",
            "from": from_date,
        }

        for attempt in range(max(0, self.max_retries) + 1):
            self._throttle()
            try:
                resp = self.session.get(self.base_url, params=params, timeout=(6, 15))
            except requests.RequestException:
                # Request URLs can include a private API key.
                raise GNewsAPIError("Network error contacting GNews") from None
            if resp.status_code == 429:
                if self._looks_like_daily_quota(self._extract_error_text(resp)):
                    raise GNewsQuotaExceeded("Daily quota exhausted")
                if attempt >= self.max_retries:
                    raise GNewsAPIError("GNews rate limited")
                try:
                    wait = float(resp.headers.get("Retry-After", 2**attempt + random.random()))
                except ValueError:
                    wait = 5
                time.sleep(min(60, max(0, wait)))
                continue
            if not resp.ok:
                raise GNewsAPIError(f"GNews HTTP {resp.status_code}")
            return resp.json()["articles"]
