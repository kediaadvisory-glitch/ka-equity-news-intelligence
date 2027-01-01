
import calendar
import hashlib
import html
import logging
import re
import time
import unicodedata

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import feedparser
import requests


logger = logging.getLogger(__name__)

BASE_URL = "https://news.google.com/rss/search"

MAX_WORKERS = 5
REQUEST_TIMEOUT = 15
DEFAULT_HOURS = 24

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

BLOCKED_PUBLISHERS = set()

HEADERS = {
    "User-Agent": "KA-Equity-News-Intelligence/2.0",
    "Accept": "application/rss+xml, application/xml, text/xml"
}


def build_feed_url(query, hours=DEFAULT_HOURS):
    days = max(1, (hours + 23) // 24)

    params = {
        "q": f"{query} when:{days}d",
        "hl": "en-IN",
        "gl": "IN",
        "ceid": "IN:en"
    }

    return BASE_URL + "?" + urlencode(params)


def clean_text(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_headline(headline):
    headline = unicodedata.normalize("NFKC", headline)
    headline = headline.casefold()
    headline = re.sub(r"[^\w\s]", " ", headline)
    return re.sub(r"\s+", " ", headline).strip()


def make_article_id(url):
    return hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:24]


def parse_date(entry):
    published = entry.get("published_parsed")

    if not published:
        return None

    try:
        timestamp = calendar.timegm(published)

        return datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc
        )

    except (ValueError, TypeError, OverflowError):
        return None


def fetch_google_news(
    query,
    timeout=REQUEST_TIMEOUT,
    hours=DEFAULT_HOURS
):
    started = time.monotonic()

    try:
        response = requests.get(
            build_feed_url(query, hours),
            headers=HEADERS,
            timeout=timeout
        )

        response.raise_for_status()

        feed = feedparser.parse(response.content)

        if feed.bozo and not feed.entries:
            raise ValueError(
                f"RSS parsing error: {feed.bozo_exception}"
            )

        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=hours)

        articles = []

        rejected = {
            "old_news": 0,
            "invalid_date": 0,
            "future_date": 0,
            "blocked_publisher": 0,
            "invalid_article": 0
        }

        for entry in feed.entries:

            title = clean_text(entry.get("title", ""))
            url = str(entry.get("link", "")).strip()

            source = entry.get("source") or {}

            publisher = clean_text(
                source.get("title", "")
                if isinstance(source, dict)
                else ""
            ) or "Unknown"

            if not title or not url.startswith(
                ("https://", "http://")
            ):
                rejected["invalid_article"] += 1
                continue

            if publisher.casefold() in {
                name.casefold()
                for name in BLOCKED_PUBLISHERS
            }:
                rejected["blocked_publisher"] += 1
                continue

            suffix = f" - {publisher}"

            if title.casefold().endswith(
                suffix.casefold()
            ):
                title = title[:-len(suffix)].strip()

            if not title:
                rejected["invalid_article"] += 1
                continue

            published = parse_date(entry)

            if published is None:
                rejected["invalid_date"] += 1
                continue

            if published > now:
                rejected["future_date"] += 1
                continue

            if published < cutoff:
                rejected["old_news"] += 1
                continue

            articles.append({
                "id": make_article_id(url),
                "headline": title,
                "summary": clean_text(
                    entry.get("summary", "")
                ),
                "publisher": publisher,
                "published_at": published.isoformat(),
                "url": url,
                "source_type": "Google News",
                "search_query": query,
                "collected_at": now.isoformat()
            })

        return {
            "query": query,
            "status": "SUCCESS" if articles else "EMPTY",
            "count": len(articles),
            "articles": articles,
            "rejected": rejected,
            "error": None,
            "duration": round(
                time.monotonic() - started, 2
            )
        }

    except Exception as exc:

        logger.error(
            "Feed failed: %s | %s",
            query,
            exc
        )

        return {
            "query": query,
            "status": "ERROR",
            "count": 0,
            "articles": [],
            "rejected": {},
            "error": str(exc),
            "duration": round(
                time.monotonic() - started, 2
            )
        }


def collect_google_news(
    queries=None,
    max_workers=MAX_WORKERS,
    hours=DEFAULT_HOURS
):

    if hours not in (24, 48, 168, 360):
        raise ValueError(
            "Supported hours: 24, 48, 168, 360"
        )

    if queries is None:
        queries = DEFAULT_QUERIES

    source_results = []
    all_articles = []

    with ThreadPoolExecutor(
        max_workers=max_workers
    ) as executor:

        futures = {
            executor.submit(
                fetch_google_news,
                query,
                REQUEST_TIMEOUT,
                hours
            ): query
            for query in queries
        }

        for future in as_completed(futures):

            result = future.result()

            source_results.append(result)

            all_articles.extend(
                result["articles"]
            )

    all_articles.sort(
        key=lambda article: article["published_at"],
        reverse=True
    )

    seen_urls = set()
    seen_headlines = set()
    unique_articles = []

    duplicates_removed = 0

    for article in all_articles:

        url = article["url"]

        headline_key = normalize_headline(
            article["headline"]
        )

        if (
            url in seen_urls
            or headline_key in seen_headlines
        ):
            duplicates_removed += 1
            continue

        seen_urls.add(url)
        seen_headlines.add(headline_key)

        unique_articles.append(article)

    successful = sum(
        result["status"] == "SUCCESS"
        for result in source_results
    )

    failed = sum(
        result["status"] == "ERROR"
        for result in source_results
    )

    empty = sum(
        result["status"] == "EMPTY"
        for result in source_results
    )

    if failed == len(queries) and queries:
        status = "FAILED"
    elif failed:
        status = "PARTIAL"
    else:
        status = "COMPLETED"

    return {
        "status": status,
        "hours": hours,
        "queries_checked": len(queries),
        "successful_queries": successful,
        "failed_queries": failed,
        "empty_queries": empty,
        "duplicates_removed": duplicates_removed,
        "total_articles": len(unique_articles),
        "articles": unique_articles,
        "source_results": source_results
    }
