"""Fetch counted public search results without committing incomplete snapshots."""

import time

import requests


def collect(url, parameters, results, count, key):
    jobs = {}
    offset = 0
    total = None
    with requests.Session() as session:
        for page in range(1, 501):
            response = session.get(url, params=parameters(page, offset), timeout=(6, 25))
            response.raise_for_status()
            data = response.json()
            if total is None:
                total = int(data[count])
            batch = data[results]
            if not isinstance(batch, list) or total < 0 or data.get("page", page) != page:
                raise ValueError("Invalid careers search page.")
            for item in batch:
                if not item.get(key) or item[key] in jobs:
                    raise ValueError("Missing or repeated job ID. Retry the scan later.")
                jobs[item[key]] = item
            offset += len(batch)
            if offset == total:
                return list(jobs.values())
            if not batch or offset > total:
                raise ValueError("Careers search did not match the advertised total.")
            time.sleep(0.65)
    raise ValueError("Careers search exceeded the page limit.")
