import json
import re
import time
import html

from pathlib import Path
from collections import Counter

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"

POSITIVE_RULES = {
    "Order or contract win": (
        r"\b(?:wins?|won|secures?|secured|bags?|bagged|"
        r"awarded|receives?)\b.{0,90}"
        r"\b(?:orders?|contracts?|projects?)\b"
    ),
    "Sales growth": (
        r"\b(?:sales|deliveries|dispatches)\b.{0,60}"
        r"\b(?:rise[sn]?|rose|grow[s]?|grew|"
        r"increase[sd]?|jump[s]?|surge[sd]?)\b"
    ),
    "Earnings growth": (
        r"\b(?:profit|net income|earnings|revenue|ebitda)"
        r"\b.{0,45}\b(?:rises?|rose|grows?|grew|"
        r"jumps?|surges?|increases?|doubles?)\b"
    ),
    "Rating upgrade": (
        r"\b(?:credit rating|debt rating)\b.{0,50}"
        r"\b(?:upgrade|upgraded|upgrades)\b"
    ),
    "Regulatory approval": (
        r"\b(?:receives?|received|secures?|secured|"
        r"granted|gets?)\b.{0,60}"
        r"\b(?:usfda approval|drug approval|"
        r"marketing approval)\b"
    ),
    "Improved financial outlook": (
        r"\b(?:raises?|raised|increases?|increased)"
        r"\b.{0,35}\b(?:earnings guidance|"
        r"revenue guidance|profit guidance)\b"
    ),
    "Debt reduction": (
        r"\b(?:reduces?|reduced|cuts?|repaid)"
        r"\b.{0,30}\b(?:debt|borrowings)\b"
    ),
    "Margin improvement": (
        r"\b(?:operating margin|ebitda margin|"
        r"profit margin|margins)\b.{0,40}"
        r"\b(?:expand[s]?|expanded|improve[s]?|"
        r"improved|rise[s]?)\b"
    )
}

NEGATIVE_RULES = {
    "Sales decline": (
        r"\b(?:sales|deliveries|dispatches)\b.{0,60}"
        r"\b(?:falls?|fell|declines?|declined|"
        r"drops?|dropped|contracts?|slumps?)\b"
    ),
    "Earnings decline": (
        r"\b(?:profit|net income|earnings|revenue|ebitda)"
        r"\b.{0,45}\b(?:falls?|fell|declines?|"
        r"drops?|slumps?|shrinks?|plunges?)\b"
    ),
    "Credit rating downgrade": (
        r"\b(?:credit rating|debt rating)\b.{0,50}"
        r"\b(?:downgrade|downgraded|downgrades)\b"
    ),
    "Regulatory penalty": (
        r"\b(?:imposes?|imposed|levies|levied)"
        r"\b.{0,50}\b(?:penalty|fine|penalties)\b"
    ),
    "Order cancellation": (
        r"\b(?:order|contract|project)\b.{0,40}"
        r"\b(?:cancelled|canceled|terminated|revoked)\b"
    ),
    "Financial default": (
        r"\b(?:defaults? on|defaulted on|"
        r"missed repayment|payment default)\b"
    ),
    "Reduced financial outlook": (
        r"\b(?:cuts?|cut|lowers?|lowered|reduces?)"
        r"\b.{0,35}\b(?:earnings guidance|"
        r"revenue guidance|profit guidance)\b"
    ),
    "Margin deterioration": (
        r"\b(?:operating margin|ebitda margin|"
        r"profit margin|margins)\b.{0,40}"
        r"\b(?:contract[s]?|decline[s]?|"
        r"fall[s]?|shrink[s]?)\b"
    )
}

NEUTRAL_RULES = {
    "Trading window closure": (
        r"\btrading window\b"
    ),
    "Board meeting intimation": (
        r"\bboard meeting intimation\b|"
        r"\bboard meeting to be held\b"
    ),
    "Postal ballot notice": (
        r"\bpostal ballot notice\b"
    ),
    "Routine compliance disclosure": (
        r"\bdisclosure under regulation [67]\b|"
        r"\bauthorised personnel disclosure\b"
    ),
    "Investor meeting schedule": (
        r"\bschedule of analyst\b|"
        r"\binvestor meeting intimation\b"
    ),
    "Shareholder meeting notice": (
        r"\bnotice of annual general meeting\b|"
        r"\bnotice of extraordinary general meeting\b"
    )
}

CONTEXT_RULES = {
    "Management change": (
        r"\b(?:cessation|resignation|appointment)\b"
    ),
    "Legal or regulatory matter": (
        r"\b(?:litigation|dispute|show cause notice)\b"
    ),
    "Corporate restructuring": (
        r"\b(?:scheme of arrangement|demerger|merger)\b"
    ),
    "Capital raising": (
        r"\b(?:preferential issue|rights issue|"
        r"qualified institutional placement|warrants)\b"
    )
}


def normalize(value):

    text = html.unescape(str(value or ""))

    text = re.sub(r"<[^>]+>", " ", text)

    return re.sub(
        r"\s+", " ", text
    ).strip().casefold()


def find_rules(text, rules):

    matches = []

    for reason, pattern in rules.items():

        match = re.search(pattern, text)

        if match:

            matches.append({
                "reason": reason,
                "evidence": match.group(0)
            })

    return matches


def classify(article):

    headline = normalize(
        article.get("headline")
    )

    summary = normalize(
        article.get("summary")
    )

    publisher = normalize(
        article.get("publisher")
    )

    if publisher and summary.endswith(publisher):
        summary = summary[:-len(publisher)].strip()

    if summary == headline:
        summary = ""

    text = headline + " | " + summary

    positive = find_rules(text, POSITIVE_RULES)
    negative = find_rules(text, NEGATIVE_RULES)
    neutral = find_rules(text, NEUTRAL_RULES)
    context = find_rules(text, CONTEXT_RULES)

    if positive and negative:

        impact = "Mixed"
        evidence = positive + negative

    elif positive:

        impact = "Bullish"
        evidence = positive

    elif negative:

        impact = "Bearish"
        evidence = negative

    elif context:

        impact = "Unclassified"
        evidence = context

    elif neutral:

        impact = "Neutral"
        evidence = neutral

    else:

        impact = "Unclassified"
        evidence = []

    article["original_impact"] = article.get("impact")
    article["impact"] = impact

    article["impact_reasons"] = [
        item["reason"] for item in evidence
    ]

    article["impact_evidence"] = evidence

    article["impact_method"] = "Rule Based V1"

    article["impact_review_required"] = (
        impact != "Neutral"
    )

    article["impact_scope"] = (
        "Article-level potential impact"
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

    articles = json.loads(
        (DATA / "sector_classified_news.json")
        .read_text(encoding="utf-8")
    )

    results = []
    counts = Counter()
    reasons = Counter()

    for article in articles:

        record = classify(article)

        results.append(record)

        counts[record["impact"]] += 1

        reasons.update(
            record["impact_reasons"]
        )

    assert len(results) == len(articles)

    save_json("impact_classified_news.json", results)

    save_json(
        "impact_review.json",
        [
            a for a in results
            if a["impact_review_required"]
        ]
    )

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V13")
    print("NEWS IMPACT CLASSIFICATION")
    print("=" * 60)

    print("Total news records:", len(results))

    print("\nIMPACT DISTRIBUTION")
    print("-" * 60)

    for impact in [
        "Bullish", "Bearish", "Neutral",
        "Mixed", "Unclassified"
    ]:

        count = counts[impact]

        percentage = round(
            count / max(len(results), 1) * 100,
            2
        )

        print(
            impact,
            "| Records:", count,
            "| Percentage:", percentage
        )

    print("\nIMPACT REASONS")
    print("-" * 60)

    for reason, count in reasons.most_common():
        print(reason, "|", count)

    for impact in [
        "Bullish", "Bearish", "Neutral",
        "Mixed", "Unclassified"
    ]:

        print("\nSAMPLE", impact.upper(), "NEWS")
        print("-" * 60)

        samples = [
            a for a in results
            if a["impact"] == impact
        ][:5]

        for article in samples:

            print("Headline:", article.get("headline"))
            print("Publisher:", article.get("publisher"))
            print("Reasons:", article["impact_reasons"])
            print("Evidence:", article["impact_evidence"])
            print()

    print("Execution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("\nNEWS IMPACT CLASSIFICATION COMPLETED")


if __name__ == "__main__":
    main()
