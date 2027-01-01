
import argparse
import json
import logging
import time

from pathlib import Path
from google_news import collect_google_news


BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "data"


def main():

    parser = argparse.ArgumentParser(
        description="KA Equity News Intelligence"
    )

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

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V2")
    print(f"News collection period: {args.hours} hours")
    print("=" * 60)

    started = time.monotonic()

    result = collect_google_news(
        max_workers=5,
        hours=args.hours
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_file = OUTPUT_DIR / (
        f"google_news_{args.hours}h.json"
    )

    with output_file.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=2
        )

    elapsed = time.monotonic() - started

    print(f"Collection status: {result['status']}")
    print(f"Queries checked: {result['queries_checked']}")
    print(f"Successful queries: {result['successful_queries']}")
    print(f"Failed queries: {result['failed_queries']}")
    print(f"Empty queries: {result['empty_queries']}")
    print(f"Duplicates removed: {result['duplicates_removed']}")
    print(f"Unique articles: {result['total_articles']}")
    print(f"Execution time: {elapsed:.2f} seconds")

    print("\nSOURCE HEALTH")
    print("-" * 60)

    for source in result["source_results"]:

        print(
            f"{source['status']:8} | "
            f"{source['count']:3} articles | "
            f"{source['duration']:5.2f}s | "
            f"{source['query']}"
        )

        if source["error"]:
            print(f"  Error: {source['error']}")

    print("\nLATEST 10 HEADLINES")
    print("-" * 60)

    for index, article in enumerate(
        result["articles"][:10],
        start=1
    ):

        print(f"\n{index}. {article['headline']}")
        print(f"   Publisher: {article['publisher']}")
        print(f"   Published: {article['published_at']}")

    print(f"\nOutput saved: {output_file}")

    if result["status"] == "FAILED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
