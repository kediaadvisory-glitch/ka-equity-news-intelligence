
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from google_news import collect_google_news


BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "data"
OUTPUT_FILE = OUTPUT_DIR / "google_news_test.json"


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    print("=" * 55)
    print("KA EQUITY NEWS INTELLIGENCE")
    print("Google News RSS Collection Test")
    print("=" * 55)

    started = datetime.now(timezone.utc)

    result = collect_google_news(
        max_workers=5
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=2
        )

    elapsed = (
        datetime.now(timezone.utc) - started
    ).total_seconds()

    print(f"Queries checked: {result['queries_checked']}")
    print(f"Successful queries: {result['successful_queries']}")
    print(f"Failed queries: {result['failed_queries']}")
    print(f"Unique articles: {result['total_articles']}")
    print(f"Execution time: {elapsed:.2f} seconds")
    print(f"Output file: {OUTPUT_FILE}")

    print("\nFirst five headlines:\n")

    for index, article in enumerate(
        result["articles"][:5],
        start=1
    ):
        print(
            f"{index}. {article['headline']}\n"
            f"   Published: {article['published_at']}\n"
            f"   Publisher: {article['publisher']}\n"
        )

    if result["failed_queries"]:
        print("\nFailed sources:")
        for source in result["source_results"]:
            if source["status"] == "ERROR":
                print(
                    f"- {source['query']}: {source['error']}"
                )


if __name__ == "__main__":
    main()
