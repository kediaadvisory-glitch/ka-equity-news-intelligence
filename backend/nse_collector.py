
import calendar
import hashlib
import html
import logging
import re
import time

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import feedparser
import requests


logger = logging.getLogger(__name__)

NSE_SOURCES = {
    "Corporate Announcements":
        "https://archives.nseindia.com/content/RSS/Online_announcements.xml",

    "Corporate Actions":
        "https://archives.nseindia.com/content/RSS/Corporate_action.xml",

    "Board Meetings":
        "https://archives.nseindia.com/content/RSS/Board_Meetings.xml",

    "Financial Results":
        "https://archives.nseindia.com/content/RSS/Financial_Results.xml",

    "Circulars":
        "https://archives.nseindia.com/content/RSS/Circulars.xml"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/rss+xml, application/xml, text/xml"
}


def clean_text(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_date(entry):
    from zoneinfo import ZoneInfo

    raw = str(
        entry.get("published")
        or entry.get("updated")
        or ""
    ).strip()

    if raw:
        try:
            parsed = datetime.strptime(
                raw,
                "%d-%b-%Y %H:%M:%S"
            )

            return parsed.replace(
                tzinfo=ZoneInfo("Asia/Kolkata")
            ).astimezone(timezone.utc)

        except ValueError:
            pass

    parsed = (
        entry.get("published_parsed")
        or entry.get("updated_parsed")
    )

    if not parsed:
        return None

    try:
        return datetime.fromtimestamp(
            calendar.timegm(parsed),
            tz=timezone.utc
        )
    except (ValueError, TypeError, OverflowError):
        return None


def fetch_nse_feed(category, url, hours=24):

    started = time.monotonic()

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=(5, 15)
        )

        response.raise_for_status()

        feed = feedparser.parse(response.content)

        if feed.bozo and not feed.entries:
            raise ValueError(
                f"Invalid RSS response: {feed.bozo_exception}"
            )

        if not feed.version and not feed.entries:
            raise ValueError("Response is not a recognised feed")

        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=hours)

        articles = []
        rejected_dates = 0

        for entry in feed.entries:

            title = clean_text(entry.get("title", ""))
            summary = clean_text(entry.get("summary", ""))
            link = str(entry.get("link", "")).strip()

            if not title or not link.startswith(
                ("https://", "http://")
            ):
                continue

            published = parse_date(entry)

            if published is None:
                rejected_dates += 1
                continue

            if published < cutoff or published > now:
                rejected_dates += 1
                continue

            identity = (
                str(entry.get("id", "")) + "|" +
                link + "|" + title + "|" +
                published.isoformat()
            )

            article_id = hashlib.sha256(
                identity.encode("utf-8")
            ).hexdigest()[:24]

            articles.append({
                "id": article_id,
                "headline": title,
                "summary": summary,
                "publisher": "NSE India",
                "published_at": published.isoformat(),
                "url": link,
                "source_type": "NSE",
                "category": category,
                "sector": "",
                "company": "",
                "ticker": "",
                "collected_at": now.isoformat()
            })

        return {
            "source": category,
            "status": "SUCCESS" if articles else "EMPTY",
            "http_code": response.status_code,
            "count": len(articles),
            "rejected_dates": rejected_dates,
            "articles": articles,
            "error": None,
            "duration": round(
                time.monotonic() - started, 2
            )
        }

    except Exception as exc:

        logger.error(
            "NSE feed failed: %s | %s",
            category,
            exc
        )

        return {
            "source": category,
            "status": "ERROR",
            "http_code": getattr(
                getattr(exc, "response", None),
                "status_code",
                None
            ),
            "count": 0,
            "rejected_dates": 0,
            "articles": [],
            "error": str(exc),
            "duration": round(
                time.monotonic() - started, 2
            )
        }


def collect_nse_news(hours=24, max_workers=5):

    results = []
    articles = []

    with ThreadPoolExecutor(
        max_workers=max_workers
    ) as executor:

        futures = {
            executor.submit(
                fetch_nse_feed,
                category,
                url,
                hours
            ): category
            for category, url in NSE_SOURCES.items()
        }

        for future in as_completed(futures):

            result = future.result()

            results.append(result)
            articles.extend(result["articles"])

    unique = {
        article["id"]: article
        for article in articles
    }

    articles = sorted(
        unique.values(),
        key=lambda item: item["published_at"],
        reverse=True
    )

    failed = sum(
        r["status"] == "ERROR"
        for r in results
    )

    return {
        "status": (
            "FAILED" if failed == len(NSE_SOURCES)
            else "PARTIAL" if failed
            else "COMPLETED"
        ),
        "sources_checked": len(NSE_SOURCES),
        "successful_sources": sum(
            r["status"] == "SUCCESS"
            for r in results
        ),
        "failed_sources": failed,
        "empty_sources": sum(
            r["status"] == "EMPTY"
            for r in results
        ),
        "total_articles": len(articles),
        "articles": articles,
        "source_results": results
    }


if __name__ == "__main__":

    import json
    from pathlib import Path

    started = time.monotonic()

    result = collect_nse_news(hours=24)

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE")
    print("NSE CORPORATE ANNOUNCEMENTS TEST")
    print("=" * 60)

    print("Status:", result["status"])
    print("Sources checked:", result["sources_checked"])
    print("Successful sources:", result["successful_sources"])
    print("Failed sources:", result["failed_sources"])
    print("Empty sources:", result["empty_sources"])
    print("Total articles:", result["total_articles"])

    for source in result["source_results"]:

        print(
            f"{source['status']} | "
            f"{source['source']} | "
            f"{source['count']} articles | "
            f"{source['duration']} seconds"
        )

        if source["error"]:
            print("Error:", source["error"])

    output = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "nse_news_test.json"
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print(
        f"Execution time: "
        f"{time.monotonic() - started:.2f} seconds"
    )

    print("Output saved:", output)
