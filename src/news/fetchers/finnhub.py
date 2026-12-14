import os
from datetime import date, timedelta

import requests


class FinnhubFetcher:
    def __init__(self):
        self.api_key = os.getenv("FINNHUB_API_KEY")

    def fetch_company_news(self, ticker: str, days_back: int = 7):
        if not self.api_key or not ticker:
            return []
        today = date.today()
        response = requests.get(
            "https://finnhub.io/api/v1/company-news",
            params={"symbol": ticker, "from": today - timedelta(days=days_back), "to": today},
            headers={"X-Finnhub-Token": self.api_key},
            timeout=(6, 20),
        )
        response.raise_for_status()
        articles = response.json()
        if not isinstance(articles, list):
            raise ValueError("Unexpected Finnhub response")
        return articles
