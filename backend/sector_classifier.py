import json
import re
import time

from pathlib import Path
from collections import Counter

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"
CONFIG = BASE_DIR / "config"

KEYWORDS = {
    "Oil & Gas": [
        "crude oil", "natural gas", "oil refinery",
        "petroleum", "lng", "oil production"
    ],
    "Realty": [
        "real estate", "housing sales",
        "property sales", "commercial property", "reit"
    ],
    "Power": [
        "power generation", "electricity",
        "solar power", "wind power", "renewable energy"
    ],
    "Pharma & Health": [
        "pharmaceutical", "pharma", "usfda",
        "hospital", "healthcare", "clinical trial"
    ],
    "Services": [
        "logistics", "warehousing", "courier services",
        "freight forwarding"
    ],
    "Banks": [
        "banking sector", "bank deposits",
        "bank credit", "bank lending",
        "banking system", "banking stocks"
    ],
    "Construction": [
        "construction sector", "road construction",
        "highway project", "epc contract"
    ],
    "Auto": [
        "automobile", "auto sales", "electric vehicle",
        "vehicle sales", "passenger vehicles",
        "commercial vehicles", "two wheeler"
    ],
    "Telecom": [
        "telecom", "spectrum auction",
        "mobile subscribers", "5g network"
    ],
    "Consumer Services": [
        "retail sector", "hotel industry",
        "restaurant chain", "hospitality sector"
    ],
    "Capital Goods": [
        "capital goods", "industrial machinery",
        "engineering equipment", "machine tools"
    ],
    "Financial Services": [
        "nbfc", "mutual fund", "insurance sector",
        "asset management", "stock broking",
        "housing finance"
    ],
    "Metals": [
        "steel", "aluminium", "copper",
        "zinc", "iron ore", "metal production"
    ],
    "Consumer Durables": [
        "consumer durables", "home appliances",
        "air conditioner", "refrigerator"
    ],
    "Cement & Materials": [
        "cement", "clinker", "building materials"
    ],
    "IT": [
        "information technology", "software services",
        "it sector", "it services", "it spending"
    ],
    "Chemicals": [
        "specialty chemicals", "chemical industry",
        "fertilizer", "petrochemicals", "agrochemicals"
    ],
    "FMCG": [
        "fmcg", "fast moving consumer goods",
        "packaged foods", "consumer staples"
    ],
    "Media": [
        "broadcasting", "media industry",
        "advertising revenue", "film industry"
    ],
    "Textiles": [
        "textile", "garment", "cotton yarn",
        "apparel exports", "textile exports"
    ],
    "Diversified": []
}


def load_json(path):
    return json.loads(
        path.read_text(encoding="utf-8")
    )


def normalize(value):
    return str(value or "").strip().casefold()


def build_lookup(mapping):

    return {
        normalize(alias): sector
        for sector, aliases in mapping.items()
        for alias in aliases + [sector]
    }


def classify_article(article, master, lookup):

    company_sectors = set()
    collection_sectors = set()
    keyword_sectors = set()

    for company in article.get("matched_companies", []):

        record = master.get(company.get("isin"))

        if record:

            sector = record.get(
                "standard_sector", "Unclassified"
            )

            company["original_sector"] = record.get(
                "original_sector", "Unclassified"
            )

            company["sector"] = sector

            if sector != "Unclassified":
                company_sectors.add(sector)

    existing = list(
        article.get("matched_sectors") or []
    )

    existing.append(article.get("sector", ""))

    for sector in existing:

        standard = lookup.get(normalize(sector))

        if standard:
            collection_sectors.add(standard)

    headline = normalize(article.get("headline"))

    for sector, keywords in KEYWORDS.items():

        for keyword in keywords:

            pattern = (
                r"(?<!\w)" +
                re.escape(keyword) +
                r"(?!\w)"
            )

            if re.search(pattern, headline):

                keyword_sectors.add(sector)
                break

    all_sectors = (
        company_sectors |
        collection_sectors |
        keyword_sectors
    )

    article["company_sectors"] = sorted(company_sectors)
    article["collection_sectors"] = sorted(collection_sectors)
    article["keyword_sectors"] = sorted(keyword_sectors)

    article["standard_sectors"] = sorted(all_sectors)

    article["original_news_sector"] = article.get("sector")
    article["original_matched_sectors"] = existing[:-1]

    article["matched_sectors"] = sorted(all_sectors)

    if len(company_sectors) == 1:

        primary = next(iter(company_sectors))
        source = "Company Master"

    elif len(company_sectors) > 1:

        primary = "Multi-Sector"
        source = "Company Master"

    elif len(collection_sectors) == 1:

        primary = next(iter(collection_sectors))
        source = "Collection Tag"

    elif len(collection_sectors) > 1:

        primary = "Multi-Sector"
        source = "Collection Tag"

    elif len(keyword_sectors) == 1:

        primary = next(iter(keyword_sectors))
        source = "Headline Keyword"

    elif len(keyword_sectors) > 1:

        primary = "Multi-Sector"
        source = "Headline Keyword"

    else:

        primary = "Unclassified"
        source = "Pending"

    article["sector"] = primary
    article["sector_source"] = source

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

    companies = load_json(
        DATA / "sector_company_master.json"
    )

    articles = load_json(
        DATA / "quality_news.json"
    )

    mapping = load_json(
        CONFIG / "sector_mapping.json"
    )

    master = {
        company["isin"]: company
        for company in companies
    }

    lookup = build_lookup(mapping)

    results = []
    pending = []

    counts = Counter()
    sources = Counter()

    for article in articles:

        record = classify_article(
            article, master, lookup
        )

        results.append(record)

        counts.update(record["standard_sectors"])
        sources[record["sector_source"]] += 1

        if not record["standard_sectors"]:
            pending.append(record)

    assert len(results) == len(articles)

    save_json("sector_classified_news.json", results)
    save_json("unclassified_news.json", pending)

    classified = len(results) - len(pending)

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V12")
    print("AUTOMATIC NEWS SECTOR CLASSIFICATION")
    print("=" * 60)

    print("Company master securities:", len(master))
    print("Input news records:", len(articles))
    print("Classified news:", classified)
    print("Unclassified news:", len(pending))

    print("Classification coverage:",
          round(classified / max(len(results), 1) * 100, 2),
          "%")

    print("\nCLASSIFICATION SOURCES")
    print("-" * 60)

    for source, count in sources.most_common():
        print(source, "|", count)

    print("\nSTANDARD SECTOR NEWS DISTRIBUTION")
    print("-" * 60)

    for sector, count in counts.most_common():
        print(sector, "|", count)

    print("\nSAMPLE UNCLASSIFIED NEWS")
    print("-" * 60)

    for article in pending[:10]:

        print("Headline:", article.get("headline"))
        print("Publisher:", article.get("publisher"))
        print()

    print("Execution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("\nNEWS SECTOR CLASSIFICATION COMPLETED")


if __name__ == "__main__":
    main()
