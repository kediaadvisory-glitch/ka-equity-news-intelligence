import json
import re
import time

from pathlib import Path
from collections import Counter

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"
CONFIG = BASE_DIR / "config"

TIER_SCORES = {
    "A+": 100,
    "A": 90,
    "B": 80,
    "C": 70,
    "D": 50,
    "U": 40
}

REVIEW_PATTERNS = {
    "Generic price page":
        r"stock price live|share price live|stock price today",

    "Forecast or prediction":
        r"stock forecast|analyst predictions|price prediction",

    "Stock recommendation list":
        r"stocks to buy|top \d+ best",

    "Incomplete headline":
        r"^news by .+ on tradingview",

    "Generic price coverage":
        r"share price today"
}


def normalize(text):

    return re.sub(
        r"\s+", " ", str(text or "").casefold()
    ).strip()


def load_publishers():

    config = json.loads(
        (CONFIG / "publisher_quality.json").read_text(
            encoding="utf-8"
        )
    )

    lookup = {}

    for tier, publishers in config.items():

        for publisher in publishers:

            key = normalize(publisher)

            if key in lookup and lookup[key] != tier:
                raise ValueError(
                    "Conflicting publisher tiers: " + publisher
                )

            lookup[key] = tier

    return lookup


def classify_publisher(article, lookup):

    source = str(
        article.get("source_type", "")
    ).upper()

    if source in {"NSE", "BSE"}:
        return "A+"

    publisher = normalize(
        article.get("publisher")
    )

    if publisher in lookup:
        return lookup[publisher]

    if publisher.endswith(
        ".economictimes.indiatimes.com"
    ):
        return "C"

    return "U"


def classify_article(article, lookup):

    tier = classify_publisher(article, lookup)

    article["publisher_tier"] = tier
    article["publisher_score"] = TIER_SCORES[tier]

    source = str(
        article.get("source_type", "")
    ).upper()

    headline = normalize(
        article.get("headline")
    )

    reasons = []

    if source not in {"NSE", "BSE"}:

        for reason, pattern in REVIEW_PATTERNS.items():

            if re.search(pattern, headline):
                reasons.append(reason)

    article["quality_flags"] = reasons

    article["quality_status"] = (
        "REVIEW" if reasons else "ACCEPTED"
    )

    article["quality_score"] = max(
        0,
        TIER_SCORES[tier] - (30 if reasons else 0)
    )

    return article


def save_json(filename, records):

    path = DATA / filename

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            records,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temporary.replace(path)


def main():

    started = time.monotonic()

    lookup = load_publishers()

    articles = json.loads(
        (DATA / "clean_news.json").read_text(
            encoding="utf-8"
        )
    )

    accepted = []
    review = []
    classified = []

    tiers = Counter()
    unknown = Counter()
    reasons = Counter()

    for article in articles:

        article = classify_article(
            article, lookup
        )

        classified.append(article)

        tier = article["publisher_tier"]

        tiers[tier] += 1

        if tier == "U":
            unknown[
                article.get("publisher", "Unknown")
            ] += 1

        if article["quality_status"] == "REVIEW":

            review.append(article)

            reasons.update(
                article["quality_flags"]
            )

        else:
            accepted.append(article)

    official_before = sum(
        str(a.get("source_type", "")).upper()
        in {"NSE", "BSE"}
        for a in articles
    )

    official_after = sum(
        str(a.get("source_type", "")).upper()
        in {"NSE", "BSE"}
        for a in accepted
    )

    assert official_before == official_after
    assert len(accepted) + len(review) == len(articles)

    save_json("classified_news.json", classified)
    save_json("quality_news.json", accepted)
    save_json("quality_review.json", review)

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V10")
    print("PUBLISHER QUALITY FILTERING")
    print("=" * 60)

    print("Configured publishers:", len(lookup))
    print("Input records:", len(articles))
    print("Accepted records:", len(accepted))
    print("Records flagged for review:", len(review))
    print("Official records before:", official_before)
    print("Official records after:", official_after)

    print("\nPUBLISHER TIER DISTRIBUTION")
    print("-" * 60)

    for tier in TIER_SCORES:

        print(
            tier,
            "| Records:", tiers[tier],
            "| Priority:", TIER_SCORES[tier]
        )

    print("\nQUALITY REVIEW REASONS")

    for reason, count in reasons.most_common():
        print(reason, "|", count)

    print("\nTOP UNCLASSIFIED PUBLISHERS")

    for publisher, count in unknown.most_common(20):
        print(publisher, "|", count)

    print("\nSAMPLE FLAGGED NEWS")

    for article in review[:10]:

        print("-" * 50)
        print("Headline:", article.get("headline"))
        print("Publisher:", article.get("publisher"))
        print("Tier:", article["publisher_tier"])
        print("Reasons:", article["quality_flags"])

    print("\nExecution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("\nQUALITY FILTERING COMPLETED")


if __name__ == "__main__":
    main()
