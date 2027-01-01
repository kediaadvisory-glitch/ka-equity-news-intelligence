
import concurrent.futures
import hashlib
import logging
from datetime import datetime, timezone
from urllib.parse import quote

import feedparser
import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://news.google.com/rss/search"

DEFAULT_QUERIES = [
    "India stock market listed companies",
    "India corporate announcements",
    "India company quarterly results earnings",
    "India listed companies order wins acquisitions",
    "India IPO QIP fundraising",
    "India RBI SEBI capital markets",
    "India banking financial services news",
    "India automobile industry listed companies",
    "India IT sector listed companies",
    "India pharmaceutical industry listed companies",
]

HEADERS = {
    "User-Agent": "KA-Equity-News-Intelligence/1.0"
}


def build_feed_url(query: str) -> str:
    """Build a Google News RSS search URL."""
    return (
        f"{BASE_URL}?q={quote(query)}"
        "&hl=en-IN&gl=IN&ceid=IN:en"
    )


def make_article_id(url: str) -> str:
    """Generate a stable identifier from the article URL."""
    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:24]


def parse_date(entry) -> str:
    """Return publication date in ISO 8601 format."""
    published = getattr(entry, "published_parsed", None)

    if published:
        try:
            from time import struct_time, mktime
            from datetime import datetime, timezone

            return datetime.fromtimestamp(
                mktime(published),
                tz=timezone.utc
            ).isoformat()
        except (ValueError, OverflowError, TypeError):
            pass

    return ""


def fetch_google_news(query: str, timeout: int = 20) -> dict:
    """Fetch and parse one Google News RSS query."""

    try:
        response = requests.get(
            build_feed_url(query),
            headers=HEADERS,
            timeout=timeout
        )

        response.raise_for_status()

        feed = feedparser.parse(response.content)

        if feed.bozo and not feed.entries:
            raise ValueError(
                "RSS parsing failed: "
                + str(feed.bozo_exception)
            )

        articles = []

        for entry in feed.entries:
            title = str(
                getattr(entry, "title", "")
            ).strip()

            url = str(
                getattr(entry, "link", "")
            ).strip()

            if not title or not url.startswith("http"):
                continue

            publisher = str(
                getattr(entry, "source", {}).get("title", "")
                if isinstance(getattr(entry, "source", {}), dict)
                else ""
            ).strip()

            articles.append({
                "id": make_article_id(url),
                "headline": title,
                "summary": str(
                    getattr(entry, "summary", "")
                ),
                "publisher": publisher or "Google News",
                "published_at": parse_date(entry),
                "url": url,
                "source_type": "Google News",
                "search_query": query,
                "collected_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            })

        return {
            "query": query,
            "status": "SUCCESS" if articles else "EMPTY",
            "count": len(articles),
            "articles": articles,
            "error": None,
        }

    except requests.RequestException as exc:
        logger.exception("Google News request failed")
        return {
            "query": query,
            "status": "ERROR",
            "count": 0,
            "articles": [],
            "error": str(exc),
        }

    except Exception as exc:
        logger.exception("Google News parsing failed")
        return {
            "query": query,
            "status": "ERROR",
            "count": 0,
            "articles": [],
            "error": str(exc),
        }


def collect_google_news(
    queries: list[str] | None = None,
    max_workers: int = 5
) -> dict:
    """Fetch multiple Google News feeds concurrently."""

    queries = queries or DEFAULT_QUERIES
    all_articles = []
    source_results = []

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=max_workers
    ) as executor:

        futures = {
            executor.submit(fetch_google_news, query): query
            for query in queries
        }

        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            source_results.append(result)
            all_articles.extend(result["articles"])

    unique_articles = {}
    for article in all_articles:
        unique_articles[article["id"]] = article

    articles = list(unique_articles.values())

    return {
        "status": "COMPLETED",
        "queries_checked": len(queries),
        "successful_queries": sum(
            r["status"] == "SUCCESS"
            for r in source_results
        ),
        "failed_queries": sum(
            r["status"] == "ERROR"
            for r in source_results
        ),
        "total_articles": len(articles),
        "articles": articles,
        "source_results": source_results,
    }
