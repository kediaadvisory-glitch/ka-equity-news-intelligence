import json
import re
import time
import unicodedata
from pathlib import Path
from collections import defaultdict, Counter

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"

STOP_WORDS = {
    "india", "indian", "limited", "company",
    "bank", "power", "energy", "capital",
    "global", "national", "international",
    "industries", "enterprise", "finance",
    "investment", "services", "market",
    "stock", "auto", "media", "steel",
    "oil", "gas", "cement", "gold",
    "silver", "trust", "group", "today",
    "share", "shares", "first", "new"
}


def normalize(text):
    text = unicodedata.normalize(
        "NFKC", str(text or "")
    ).casefold()

    text = text.replace("&", " and ")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def clean_company_name(name):
    name = normalize(name)

    return re.sub(
        r"\s+(limited|ltd|private limited|pvt ltd)$",
        "",
        name
    ).strip()


def build_index(companies):
    index = defaultdict(set)
    by_isin = {}

    for company in companies:
        isin = company["isin"]
        by_isin[isin] = company

        names = set(company.get("aliases", []))
        names.add(company["company"])

        for name in names:
            alias = clean_company_name(name)

            if len(alias) < 5 or alias in STOP_WORDS:
                continue

            if len(alias.split()) < 2:
                continue

            index[alias].add(isin)

    unique_index = {
        alias: next(iter(isins))
        for alias, isins in index.items()
        if len(isins) == 1
    }

    return unique_index, by_isin



def load_custom_aliases(companies, index):

    config = BASE_DIR / "config" / "company_aliases.json"

    aliases = json.loads(
        config.read_text(encoding="utf-8")
    )

    symbols = defaultdict(set)

    for company in companies:
        for symbol in company["nse_symbols"]:
            symbols[symbol.upper()].add(company["isin"])

    custom = defaultdict(set)
    uppercase_rules = {}

    for symbol, names in aliases.items():

        isins = symbols.get(symbol, set())

        if len(isins) != 1:
            continue

        isin = next(iter(isins))

        for name in names:

            alias = normalize(name)

            if not alias:
                continue

            custom[alias].add(isin)

            if name.isupper():
                uppercase_rules[alias] = name

    added = 0

    for alias, isins in custom.items():

        if len(isins) != 1:
            continue

        isin = next(iter(isins))

        if alias in index and index[alias] != isin:
            continue

        if alias not in index:
            index[alias] = isin
            added += 1

    return uppercase_rules, added


def match_article(article, index, by_isin):

    headline = normalize(
        article.get("headline", "")
    )

    summary = normalize(
        article.get("summary", "")
    )

    text = headline + " " + summary
    candidates = []

    words = list(re.finditer(r"\S+", text))

    max_words = MAX_ALIAS_WORDS

    for i, word in enumerate(words):

        for length in range(
            1, min(max_words, len(words) - i) + 1
        ):

            start = word.start()
            end = words[i + length - 1].end()

            alias = text[start:end]
            isin = index.get(alias)

            if isin and alias in UPPERCASE_RULES:

                original = str(
                    article.get("headline", "")
                )

                rule = UPPERCASE_RULES[alias]

                pattern = (
                    r"(?<!\w)" +
                    re.escape(rule) +
                    r"(?!\w)"
                )

                if not re.search(pattern, original):
                    continue

            if isin:
                candidates.append((
                    start, end, isin, alias
                ))

    candidates.sort(
        key=lambda x: (-(x[1] - x[0]), x[0])
    )

    accepted = []
    matched = {}

    for start, end, isin, alias in candidates:

        if any(
            start < e and end > s
            for s, e in accepted
        ):
            continue

        accepted.append((start, end))

        company = by_isin[isin]

        matched[isin] = {
            "company": company["company"],
            "isin": isin,
            "nse_symbols": company["nse_symbols"],
            "bse_symbols": company["bse_symbols"],
            "sector": company["sector"],
            "nifty500": company["nifty500"],
            "instrument_type": company.get(
                "instrument_type", "Unknown"
            ),
            "matched_alias": alias
        }

    article["matched_companies"] = list(
        matched.values()
    )

    article["company_count"] = len(matched)

    article["nifty500_news"] = any(
        c["nifty500"] for c in matched.values()
    )

    return article


def main():

    started = time.monotonic()

    companies = json.loads(
        (DATA / "company_master.json").read_text(
            encoding="utf-8"
        )
    )

    global MAX_ALIAS_WORDS

    global UPPERCASE_RULES

    index, by_isin = build_index(companies)

    UPPERCASE_RULES, added = load_custom_aliases(
        companies, index
    )

    print("Custom aliases added:", added)


    MAX_ALIAS_WORDS = max(
        (len(alias.split()) for alias in index),
        default=2
    )

    print("Company index ready:", len(index),
          "aliases", flush=True)


    articles = {}

    for filename in [
        "combined_news.json",
        "sector_news.json"
    ]:

        path = DATA / filename

        if not path.exists():
            print("Missing input:", filename)
            continue

        result = json.loads(
            path.read_text(encoding="utf-8")
        )

        for article in result["articles"]:
            articles.setdefault(
                article["id"], article
            )

    if not articles:
        raise SystemExit("No news articles available.")

    enriched = []
    company_counts = Counter()

    for article in articles.values():

        result = match_article(
            article, index, by_isin
        )

        enriched.append(result)

        for company in result["matched_companies"]:
            company_counts[company["isin"]] += 1

    matched_count = sum(
        bool(a["matched_companies"])
        for a in enriched
    )

    output = DATA / "company_news.json"

    output.write_text(
        json.dumps(
            enriched,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V6")
    print("COMPANY NEWS RECOGNITION")
    print("=" * 60)

    print("Master ISINs:", len(companies))
    print("Searchable aliases:", len(index))
    print("Articles processed:", len(enriched))
    print("Matched articles:", matched_count)
    print("Unmatched articles:",
          len(enriched) - matched_count)

    print("Matching rate:",
          round(matched_count / len(enriched) * 100, 2),
          "%")

    print("Unique securities identified:",
          len(company_counts))

    print("Nifty 500 news articles:", sum(
        a["nifty500_news"] for a in enriched
    ))

    print("\nTOP 20 COMPANIES BY NEWS COUNT")
    print("-" * 60)

    for isin, count in company_counts.most_common(20):
        print(by_isin[isin]["company"], "|", count)

    print("\nSAMPLE MATCHED ARTICLES")
    print("-" * 60)

    samples = [
        a for a in enriched
        if a["matched_companies"]
    ][:10]

    for article in samples:
        print("\nHeadline:", article["headline"])
        print("Companies:", ", ".join(
            c["company"]
            for c in article["matched_companies"]
        ))

    print("\nExecution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("Output saved:", output)


if __name__ == "__main__":
    main()
