import argparse
import json
import time

from pathlib import Path
from google_news import collect_google_news


BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "config" / "sectors.json"
OUTPUT_DIR = BASE_DIR / "data"


def collect_sector_news(hours=24):

    started = time.monotonic()

    sectors = json.loads(
        CONFIG_FILE.read_text(encoding="utf-8")
    )

    query_map = {
        f"India listed companies {terms} news": sector
        for sector, terms in sectors.items()
    }

    result = collect_google_news(
        queries=list(query_map.keys()),
        hours=hours,
        max_workers=5
    )

    sector_counts = {
        sector: 0 for sector in sectors
    }

    article_sectors = {}

    for source in result["source_results"]:

        sector = query_map.get(source["query"])

        if not sector:
            continue

        for article in source["articles"]:

            article_sectors.setdefault(
                article["id"], set()
            ).add(sector)

    for article in result["articles"]:

        matched = article_sectors.get(
            article["id"], set()
        )

        primary = query_map.get(
            article.get("search_query", ""),
            "Unclassified"
        )

        if primary != "Unclassified":
            matched.add(primary)

        article["sector"] = primary
        article["matched_sectors"] = sorted(matched)
        article["category"] = "Sector News"
        article["company"] = ""
        article["ticker"] = ""
        article["impact"] = "Unclassified"

        for sector in matched:
            sector_counts[sector] += 1

    result["sector_counts"] = sector_counts
    result["sectors_checked"] = len(sectors)
    result["execution_seconds"] = round(
        time.monotonic() - started, 2
    )

    return result


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--hours",
        type=int,
        choices=[24, 48, 168, 360],
        default=24
    )

    args = parser.parse_args()

    result = collect_sector_news(args.hours)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output = OUTPUT_DIR / "sector_news.json"

    output.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V4")
    print("20-SECTOR NEWS COLLECTION TEST")
    print("=" * 60)

    print("Status:", result["status"])
    print("Sectors checked:", result["sectors_checked"])
    print("Successful queries:", result["successful_queries"])
    print("Failed queries:", result["failed_queries"])
    print("Duplicates removed:", result["duplicates_removed"])
    print("Unique articles:", result["total_articles"])
    print("Execution time:", result["execution_seconds"], "seconds")

    print("\nSECTOR-WISE NEWS COVERAGE")
    print("-" * 60)

    for sector, count in sorted(
        result["sector_counts"].items(),
        key=lambda item: item[1],
        reverse=True
    ):
        print(f"{sector:25} | {count:4} articles")

    print("\nOutput saved:", output)

    if result["status"] == "FAILED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
