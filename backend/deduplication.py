import json
import re
import time
import unicodedata

from pathlib import Path
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"

SIMILARITY_THRESHOLD = 0.85
MAX_TIME_DIFFERENCE = 24 * 3600


def normalize(text):

    text = unicodedata.normalize(
        "NFKC", str(text or "")
    ).casefold()

    text = re.sub(r"[^\w\s]", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def timestamp(article):

    return datetime.fromisoformat(
        article["published_at"]
    ).timestamp()


def is_official(article):

    return str(
        article.get("source_type", "")
    ).upper() in {"NSE", "BSE"}


def source_details(article):

    return {
        "id": article.get("id"),
        "headline": article.get("headline"),
        "publisher": article.get("publisher"),
        "url": article.get("url"),
        "published_at": article.get("published_at")
    }


def merge_metadata(target, duplicate):

    target.setdefault(
        "alternative_sources", []
    ).append(source_details(duplicate))

    companies = {}

    for article in [target, duplicate]:

        for company in article.get(
            "matched_companies", []
        ):

            companies[company["isin"]] = company

    target["matched_companies"] = list(
        companies.values()
    )

    target["company_count"] = len(companies)

    target["nifty500_news"] = any(
        company.get("nifty500", False)
        for company in companies.values()
    )

    sectors = set()

    for article in [target, duplicate]:

        sectors.update(
            article.get("matched_sectors", []) or []
        )

        if article.get("sector"):
            sectors.add(article["sector"])

    target["matched_sectors"] = sorted(sectors)

    target["duplicate_count"] = len(
        target["alternative_sources"]
    )


def deduplicate(articles):

    unique = []
    seen_ids = {}
    headlines = defaultdict(list)

    id_duplicates = 0
    exact_duplicates = 0

    articles = sorted(
        articles,
        key=timestamp,
        reverse=True
    )

    for article in articles:

        article_id = article["id"]

        if article_id in seen_ids:

            merge_metadata(
                seen_ids[article_id], article
            )

            id_duplicates += 1
            continue

        headline = normalize(
            article.get("headline")
        )

        duplicate = None

        if not is_official(article) and headline:

            for existing in headlines[headline]:

                difference = abs(
                    timestamp(existing)
                    - timestamp(article)
                )

                if difference <= MAX_TIME_DIFFERENCE:
                    duplicate = existing
                    break

        if duplicate is not None:

            merge_metadata(duplicate, article)

            seen_ids[article_id] = duplicate

            exact_duplicates += 1
            continue

        unique.append(article)

        seen_ids[article_id] = article

        if not is_official(article) and headline:
            headlines[headline].append(article)

    return unique, id_duplicates, exact_duplicates


def find_similar_headlines(articles):

    media = [
        article for article in articles
        if not is_official(article)
    ]

    media.sort(key=timestamp, reverse=True)

    prepared = []

    for article in media:

        headline = normalize(
            article.get("headline")
        )

        if len(headline.split()) < 5:
            continue

        prepared.append((
            article,
            headline,
            set(headline.split()),
            timestamp(article)
        ))

    candidates = []

    for i, (a, h1, w1, t1) in enumerate(prepared):

        for j in range(i + 1, len(prepared)):

            b, h2, w2, t2 = prepared[j]

            if t1 - t2 > MAX_TIME_DIFFERENCE:
                break

            overlap = len(w1 & w2) / len(w1 | w2)

            if overlap < 0.60:
                continue

            similarity = SequenceMatcher(
                None, h1, h2
            ).ratio()

            if similarity >= SIMILARITY_THRESHOLD:

                candidates.append({
                    "similarity": round(
                        similarity * 100, 2
                    ),
                    "article_1": source_details(a),
                    "article_2": source_details(b)
                })

    return sorted(
        candidates,
        key=lambda x: x["similarity"],
        reverse=True
    )


def main():

    started = time.monotonic()

    articles = json.loads(
        (DATA / "company_news.json").read_text(
            encoding="utf-8"
        )
    )

    original_count = len(articles)

    official_before = sum(
        is_official(a) for a in articles
    )

    unique, id_removed, exact_removed = (
        deduplicate(articles)
    )

    similar = find_similar_headlines(unique)

    official_after = sum(
        is_official(a) for a in unique
    )

    output = DATA / "clean_news.json"

    output.write_text(
        json.dumps(
            unique,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    review = DATA / "similar_news_review.json"

    review.write_text(
        json.dumps(
            similar,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V9")
    print("INTELLIGENT NEWS DEDUPLICATION")
    print("=" * 60)

    print("Original articles:", original_count)
    print("Article ID duplicates:", id_removed)
    print("Exact headline duplicates:", exact_removed)
    print("Clean news records:", len(unique))
    print("Official records before:", official_before)
    print("Official records after:", official_after)
    print("Similar headline pairs:", len(similar))

    print("\nTOP SIMILAR NEWS PAIRS")

    for item in similar[:10]:

        print("-" * 50)
        print("Similarity:", item["similarity"], "%")
        print("Headline 1:",
              item["article_1"]["headline"])
        print("Headline 2:",
              item["article_2"]["headline"])

    print("\nExecution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("Clean news saved:", output)
    print("Review file saved:", review)


if __name__ == "__main__":
    main()
