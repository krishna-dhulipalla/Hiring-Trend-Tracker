import uuid
from datetime import datetime, timezone
from src.news.models import database

# Categories buckets
CATEGORIES = {
    "layoff": [
        "layoff",
        "job cut",
        "reducing workforce",
        "hiring freeze",
        "downsizing",
        "let go",
        "reduction in force",
    ],
    "earnings": ["earnings", "revenue", "profit", "quarterly results", "financial results", "fiscal"],
    "funding": [
        "funding",
        "raised",
        "series a",
        "series b",
        "series c",
        "investment",
        "capital",
        "venture",
    ],
    "acquisition": ["acquire", "bought", "merger", "acquisition"],
    "ai_announcement": [
        "ai model",
        "artificial intelligence",
        "llm",
        "generative ai",
        "gpt",
        "chatbot",
        "gemini",
        "claude",
    ],
    "product": ["launch", "release", "new feature", "announced", "unveiled", "product"],
    "hiring": ["hiring", "expanding", "new roles", "growing team", "recruiting"],
    "regulatory": ["regulatory", "lawsuit", "compliance", "fine", "investigation", "gdpr", "ftc"],
}


class NewsProcessor:
    def categorize(self, text):
        text_lower = text.lower()
        for cat, keywords in CATEGORIES.items():
            if any(k in text_lower for k in keywords):
                return cat
        return "other"

    def process_and_store(self, articles, company_slug, source_name, company_name=None):
        """Keep one normalized copy of the content. Don't persist provider payloads twice."""
        now = datetime.now(timezone.utc).isoformat()
        count = 0
        with database() as db:
            for art in articles:
                url = art.get("url")
                if source_name == "gnews":
                    article_id = url
                    title = art.get("title")
                    desc = art.get("description")
                    published = art.get("publishedAt")
                    provider = (art.get("source") or {}).get("name")
                elif source_name == "finnhub":
                    article_id = art.get("id") or url
                    title = art.get("headline")
                    desc = art.get("summary")
                    published = datetime.fromtimestamp(art["datetime"], timezone.utc).isoformat()
                    provider = art.get("source")
                else:
                    raise ValueError("Unknown news provider")
                if not article_id or not title or not published:
                    continue
                raw_id = str(uuid.uuid4())
                inserted = db.execute(
                    """
                    INSERT INTO raw_news (id,source_id,source_article_id,ingested_at,source_domain)
                    VALUES (?,?,?,?,?) ON CONFLICT(source_id,source_article_id) DO NOTHING
                """,
                    (raw_id, source_name, str(article_id), now, provider),
                )
                if not inserted.rowcount:
                    continue
                db.execute(
                    """
                    INSERT INTO normalized_news
                    (id,raw_news_id,company_slug,company_name,news_category,published_at,
                     title,summary,source_url,processed_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                    (
                        str(uuid.uuid4()),
                        raw_id,
                        company_slug,
                        company_name,
                        self.categorize(f"{title}. {desc}"),
                        published,
                        title,
                        desc,
                        url,
                        now,
                    ),
                )
                count += 1
        return count
