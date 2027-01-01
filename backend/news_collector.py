
import argparse
import json
import logging
import time

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from google_news import collect_google_news
from nse_collector import collect_nse_news


BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "data"


def collect_all_news(hours=24):

    started = time.monotonic()

    with ThreadPoolExecutor(max_workers=2) as executor:

        google_future = executor.submit(
            collect_google_news,
            hours=hours,
            max_workers=5
        )

        nse_future = executor.submit(
            collect_nse_news,
            hours=hours,
            max_workers=5
        )

        google_result = google_future.result()
        nse_result = nse_future.result()

    articles = []

    for item in google_result["articles"]:

        article = dict(item)

        article.setdefault("category", "Market News")
        article.setdefault("sector", "")
        article.setdefault("company", "")
        article.setdefault("ticker", "")
        article.setdefault("impact", "Unclassified")

        articles.append(article)

    for item in nse_result["articles"]:

        article = dict(item)

        article.setdefault("search_query", "")
        article.setdefault("impact", "Unclassified")

        articles.append(article)

    unique_articles = {}

    for article in articles:

        unique_articles[article["id"]] = article

    articles = sorted(
        unique_articles.values(),
        key=lambda article: article["published_at"],
        reverse=True
    )

    total_sources = (
        google_result["queries_checked"]
        + nse_result["sources_checked"]
    )

    failed_sources = (
        google_result["failed_queries"]
        + nse_result["failed_sources"]
    )

    successful_sources = (
        google_result["successful_queries"]
        + nse_result["successful_sources"]
    )

    empty_sources = (
        google_result["empty_queries"]
        + nse_result["empty_sources"]
    )

    status = (
        "FAILED" if failed_sources == total_sources
        else "PARTIAL" if failed_sources
        else "COMPLETED"
    )

    return {
        "status": status,
        "collection_time": datetime.now(
            timezone.utc
        ).isoformat(),
        "hours": hours,
        "total_sources": total_sources,
        "successful_sources": successful_sources,
        "failed_sources": failed_sources,
        "empty_sources": empty_sources,
        "google_articles": google_result["total_articles"],
        "nse_articles": nse_result["total_articles"],
        "total_articles": len(articles),
        "execution_seconds": round(
            time.monotonic() - started, 2
        ),
        "articles": articles,
        "source_health": {
            "google_news": [
                {
                    k: v for k, v in source.items()
                    if k != "articles"
                }
                for source in google_result["source_results"]
            ],
            "nse": [
                {
                    k: v for k, v in source.items()
                    if k != "articles"
                }
                for source in nse_result["source_results"]
            ]
        }
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--hours",
        type=int,
        choices=[24, 48, 168, 360],
        default=24
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    result = collect_all_news(hours=args.hours)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_file = OUTPUT_DIR / "combined_news.json"
    temp_file = OUTPUT_DIR / "combined_news.tmp"

    temp_file.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temp_file.replace(output_file)

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V3")
    print("UNIFIED NEWS COLLECTION ENGINE")
    print("=" * 60)

    print("Status:", result["status"])
    print("Collection period:", args.hours, "hours")
    print("Total sources:", result["total_sources"])
    print("Successful sources:", result["successful_sources"])
    print("Failed sources:", result["failed_sources"])
    print("Empty sources:", result["empty_sources"])
    print("Google News articles:", result["google_articles"])
    print("NSE articles:", result["nse_articles"])
    print("Total unique records:", result["total_articles"])
    print("Execution time:", result["execution_seconds"], "seconds")

    print("\nLATEST 10 RECORDS")
    print("-" * 60)

    for index, article in enumerate(
        result["articles"][:10],
        start=1
    ):

        print(f"\n{index}. {article['headline']}")
        print("   Source:", article["publisher"])
        print("   Type:", article["source_type"])
        print("   Category:", article["category"])
        print("   Published:", article["published_at"])

    print("\nOutput saved:", output_file)

    if result["status"] == "FAILED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
