"""10x Genomics publishes its complete board as server-rendered Kula cards."""

import re

import requests
from bs4 import BeautifulSoup

from src.utils import parse_location

URL = "https://careers.kula.ai/10xgenomics"


def fetch_jobs(config):
    response = requests.get(URL, timeout=(6, 25))
    response.raise_for_status()
    page = BeautifulSoup(response.content, "html.parser")
    cards = page.select(".chakra-card")
    if not cards or page.select_one('[rel="next"]'):
        raise ValueError("Could not verify a complete Kula board.")
    jobs = []
    for card in cards:
        link = card.select_one('a[href^="/10xgenomics/"]')
        path = link["href"] if link else ""
        match = re.fullmatch(r"/10xgenomics/(\d+)(?:-[^/?#]+)?", path)
        fields = [p.get_text(" ", strip=True) for p in card.select("p")]
        if not match or len(fields) < 2:
            raise ValueError("Incomplete Kula listing. Check the careers page.")
        jobs.append(
            {
                "job_key": match[1],
                "title": fields[0],
                "url": "https://careers.kula.ai" + path,
                "locations": [parse_location(fields[1])],
            }
        )
    return jobs
