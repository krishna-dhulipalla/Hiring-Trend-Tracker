"""Seed once from the bundled catalogue. Subsequent changes live in SQLite."""

import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import unquote, urlsplit

from src.news.models import database

CONFIG = Path(__file__).parent / "config"
HOSTS = {
    "jobs.lever.co": "lever",
    "job-boards.greenhouse.io": "greenhouse",
    "boards.greenhouse.io": "greenhouse",
    "jobs.ashbyhq.com": "ashby",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "careers.smartrecruiters.com": "smartrecruiters",
}
BOARDS = set(HOSTS.values()) | {"workday"}


def seed(conn):
    if conn.execute("SELECT 1 FROM companies LIMIT 1").fetchone():
        return
    workday = {
        c["company_slug"]: c
        for c in json.loads((CONFIG / "workday_companies.json").read_text(encoding="utf8"))
    }
    for c in json.loads((CONFIG / "companies.json").read_text(encoding="utf8")):
        config = workday.get(c["slug"], c.get("config", {}))
        conn.execute(
            "INSERT INTO companies VALUES (?,?,?,?,?,?)",
            (
                c["slug"],
                c["name"],
                c["ats"],
                c.get("ticker"),
                json.dumps(config),
                c.get("enabled", True),
            ),
        )


def companies(include_paused=False):
    with database() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT * FROM companies WHERE enabled=1 OR ? ORDER BY name COLLATE NOCASE
        """,
            (include_paused,),
        ).fetchall()
    return [dict(dict(r), config=json.loads(r["config"])) for r in rows]


def _slug(value):
    decoded = unquote(value)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,95}", decoded) or decoded.endswith(" "):
        raise ValueError("Use the board identifier from the company's careers URL.")
    return decoded.replace(" ", "%20")


def parse_board(value, ats="auto"):
    value = value.strip()
    if "://" not in value:
        if ats not in HOSTS.values():
            raise ValueError(
                "Paste a supported HTTPS job board URL or select a platform for a board ID."
            )
        return ats, _slug(value), {}
    url = urlsplit(value)
    if url.scheme != "https" or url.netloc.lower() != url.hostname:
        raise ValueError("Use an HTTPS job board URL without credentials or a port.")
    parts = url.path.strip("/").split("/")
    match = re.fullmatch(r"([a-z0-9-]+)\.wd\d+\.myworkdayjobs\.com", url.hostname)
    if match:
        if re.fullmatch(r"[a-zA-Z]{2}-[a-zA-Z]{2}", parts[0]):
            parts.pop(0)
        if not parts or not re.fullmatch(r"[a-zA-Z0-9_-]+", parts[0]):
            raise ValueError("Include the Workday career site name after the hostname.")
        tenant = _slug(match[1])
        return (
            "workday",
            tenant,
            {"company_slug": tenant, "host": url.hostname, "tenant": tenant, "site_slug": parts[0]},
        )
    if url.hostname not in HOSTS:
        raise ValueError("Supported boards are Greenhouse, Lever, Ashby, SmartRecruiters and Workday.")
    return HOSTS[url.hostname], _slug(parts[0]), {}


def save_company(name, ticker="", board="", ats="auto", original=None):
    name = name.strip()
    ticker = ticker.strip().upper()
    if not name or len(name) > 100 or not name.isprintable():
        raise ValueError("Enter a company name of 1–100 characters.")
    if ticker and not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,14}", ticker):
        raise ValueError("Use a valid ticker or leave it empty.")
    with database() as conn:
        if original:
            if not conn.execute(
                "UPDATE companies SET name=?, ticker=? WHERE slug=?", (name, ticker or None, original)
            ).rowcount:
                raise ValueError("Company no longer exists.")
            return original
        kind, slug, config = parse_board(board, ats)
        try:
            conn.execute(
                """INSERT INTO companies (slug, name, ats, ticker, config)
                            VALUES (?,?,?,?,?)""",
                (slug, name, kind, ticker or None, json.dumps(config)),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"{slug} is already tracked. Check the paused list too.") from exc
        return slug


def toggle(slug, field):
    with database() as conn:
        row = conn.execute("SELECT slug, ats FROM companies WHERE slug=?", (slug,)).fetchone()
        if not row:
            raise ValueError("Unknown company.")
        slug, ats = row
        if field == "enabled":
            if ats == "meta":
                raise ValueError("The legacy Meta connector required a browser session and is retired.")
            conn.execute("UPDATE companies SET enabled=1-enabled WHERE slug=?", (slug,))
        elif field == "star":
            if not conn.execute("DELETE FROM starred_companies WHERE company_slug=?", (slug,)).rowcount:
                conn.execute("INSERT INTO starred_companies (company_slug) VALUES (?)", (slug,))
        else:
            raise ValueError("Unknown setting.")
