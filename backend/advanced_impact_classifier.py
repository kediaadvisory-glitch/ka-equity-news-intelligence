import json
import re
import html
import time

from pathlib import Path
from collections import Counter

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"

EVENT_RULES = {
    "Earnings": r"\b(?:profit|revenue|ebitda|earnings|net income)\b",
    "Sales": r"\b(?:sales|deliveries|dispatches|wholesales)\b",
    "Order Win": r"\b(?:orders?|contracts?|order book)\b",
    "Expansion": r"\b(?:expansion|capex|capacity addition)\b",
    "Acquisition": r"\b(?:acquisition|merger|demerger|takeover)\b",
    "Fundraising": r"\b(?:fundraising|fund raising|preferential issue|qip|warrants|raises? funds)\b",
    "Credit Rating": r"\b(?:credit rating|debt rating|rating upgrade|rating downgrade)\b",
    "Dividend": r"\bdividend\b",
    "Buyback": r"\bbuyback\b",
    "Bonus Issue": r"\bbonus issue\b",
    "Promoter Transaction": r"\bpromoter\b",
    "Regulatory": r"\b(?:sebi|rbi|usfda|regulatory|penalty)\b",
    "Legal": r"\b(?:litigation|dispute|court order)\b",
    "Management Change": r"\b(?:appointment|resignation|cessation)\b",
    "Operational Disruption": r"\b(?:disruption|shutdown|cyberattack|cyber attack|services suspended)\b",
    "Production": r"\b(?:production|output|manufacturing)\b",
    "Debt and Financing": r"\b(?:debt|borrowings|loan book|bank lending)\b",
    "Brokerage Research": r"\b(?:brokerage|target price|bearish call|bullish call)\b",
    "Market Movement": r"\b(?:share price|stock price|shares rise|shares fall)\b",
    "Government Policy": r"\b(?:government policy|tariff|import duty|export duty)\b",
    "Trading Window": r"\btrading window\b",
    "Board Meeting": r"\bboard meeting\b",
    "Shareholder Meeting": r"\b(?:shareholders meeting|general meeting|postal ballot)\b",
    "Compliance": r"\b(?:disclosure|intimation|compliance)\b",
    "Press Release": r"\bpress release\b",
    "Market Outlook": r"\b(?:outlook|forecast|expectations)\b"
}

METRIC = (
    r"(?:net profit|operating profit|profit|revenue|"
    r"ebitda|earnings|net income|sales|deliveries|"
    r"dispatches|wholesales|production|output|"
    r"operating margins?|profit margins?|"
    r"ebitda margins?|bank lending|loan book)"
)

UP = (
    r"(?:rise|rises|rose|rising|grow|grows|grew|"
    r"grown|increase|increases|increased|"
    r"surge|surges|surged|jump|jumps|jumped|"
    r"climb|climbs|climbed|expand|expands|"
    r"expanded|improve|improves|improved|"
    r"double|doubles|doubled|up)"
)

DOWN = (
    r"(?:fall|falls|fell|fallen|decline|declines|"
    r"declined|drop|drops|dropped|slump|slumps|"
    r"slumped|plunge|plunges|plunged|"
    r"shrink|shrinks|shrank|contract|contracts|"
    r"contracted|down)"
)

LINK = (
    r"\s+(?:(?:has|have|had|was|were|is|are|"
    r"reportedly|sharply|strongly|marginally|"
    r"significantly|nearly)\s+){0,3}"
)

POSITIVE_RULES = {
    "Financial metric improvement":
        rf"\b{METRIC}\b{LINK}{UP}\b",

    "Growth in financial metric":
        rf"\b{UP}\b\s+(?:by\s+)?"
        rf"\d+(?:\.\d+)?\s*%\s+in\s+{METRIC}\b",

    "Order or contract win":
        r"\b(?:wins?|won|bags?|bagged|secures?|secured)"
        r"\b[^,;.!?]{0,65}\b(?:orders?|contracts?)\b",

    "Credit rating upgrade":
        r"\b(?:credit rating|debt rating)"
        r"\s+(?:has been\s+|was\s+)?upgraded\b",

    "Regulatory approval":
        r"\b(?:receives?|received|secures?|secured|gets?)"
        r"\b[^,;.!?]{0,40}\b"
        r"(?:usfda approval|drug approval|marketing approval)\b",

    "Debt reduction":
        r"\b(?:reduces?|reduced|repays?|repaid)"
        r"\s+(?:its\s+)?(?:net\s+)?debt\b",

    "Digital services restoration":
        r"\b(?:restores?|restored|resumes?|resumed)"
        r"\b[^,;.!?]{0,45}\b"
        r"(?:digital banking services|operations|online services)\b",

    "Promoter share purchase":
        r"\bpromoter\s+(?:acquires?|acquired|"
        r"purchases?|purchased|buys?|bought)\b"
        r"[^,;.!?]{0,45}\bshares\b"
}

NEGATIVE_RULES = {
    "Financial metric deterioration":
        rf"\b{METRIC}\b{LINK}{DOWN}\b",

    "Decline in financial metric":
        rf"\b{DOWN}\b\s+(?:by\s+)?"
        rf"\d+(?:\.\d+)?\s*%\s+in\s+{METRIC}\b",

    "Growth slowdown":
        r"\b(?:industry growth|revenue growth|"
        r"earnings growth|sales growth|growth)"
        r"\s+(?:slows|slowed|weakens|decelerates)\b",

    "Credit rating downgrade":
        r"\b(?:credit rating|debt rating)"
        r"\s+(?:has been\s+|was\s+)?downgraded\b",

    "Regulatory penalty":
        r"\b(?:imposes?|imposed|levies|levied)"
        r"\b[^,;.!?]{0,45}\b"
        r"(?:penalty|penalties|fine)\b",

    "Contract cancellation":
        r"\b(?:order|contract|project)"
        r"\s+(?:has been\s+|was\s+)?"
        r"(?:cancelled|canceled|terminated|revoked)\b",

    "Financial default":
        r"\b(?:defaults? on|defaulted on|"
        r"missed repayment|payment default)\b",

    "Operational shutdown":
        r"\b(?:services suspended|"
        r"digital banking shutdown|"
        r"operations suspended|"
        r"services face disruption)\b"
}

NEUTRAL_RULES = {
    "Trading window compliance":
        r"\btrading window\b",

    "Board meeting schedule":
        r"\b(?:board meeting intimation|"
        r"board meeting to be held)\b",

    "Postal ballot notice":
        r"\bpostal ballot notice\b",

    "Routine regulatory disclosure":
        r"\bdisclosure under regulation [67]\b",

    "Authorised personnel disclosure":
        r"\bauthorised personnel disclosure\b",

    "Shareholder meeting notice":
        r"\bnotice of (?:annual|extraordinary)"
        r"\s+general meeting\b",

    "Investor meeting schedule":
        r"\b(?:investor meeting intimation|"
        r"schedule of analyst meeting)\b"
}

CONTEXT_PATTERN = (
    r"\b(?:expected|expects|forecast|"
    r"could|might|may|projected|"
    r"estimated|unlikely|not|never|"
    r"denies|denied|rumour|rumor)\b"
)


def normalize(value):

    text = html.unescape(str(value or ""))

    text = re.sub(r"<[^>]+>", " ", text)

    text = re.sub(r"(?<=\d),(?=\d)", "", text)

    return re.sub(
        r"\s+", " ", text
    ).strip().casefold()


def prepare_text(article):

    headline = normalize(article.get("headline"))
    summary = normalize(article.get("summary"))
    publisher = normalize(article.get("publisher"))

    if publisher and summary.endswith(publisher):
        summary = summary[:-len(publisher)].strip()

    if summary == headline:
        summary = ""

    return headline, summary


def split_clauses(text):

    return [
        part.strip()
        for part in re.split(
            r"[;|!?]|(?<!\d)\.(?!\d)|"
            r",(?=\s)|\bbut\b|\bwhile\b|"
            r"\bwhereas\b|\bhowever\b",
            text
        )
        if part.strip()
    ]


def match_rules(clauses, rules):

    results = []
    seen = set()

    for clause in clauses:

        for reason, pattern in rules.items():

            for match in re.finditer(pattern, clause):

                evidence = match.group(0)

                key = (reason, evidence)

                if key in seen:
                    continue

                seen.add(key)

                results.append({
                    "reason": reason,
                    "evidence": evidence,
                    "context": clause,
                    "uncertain": bool(
                        re.search(CONTEXT_PATTERN, clause)
                    )
                })

    return results


def classify(article):

    record = dict(article)

    headline, summary = prepare_text(record)

    text = headline + " | " + summary

    clauses = (
        split_clauses(headline) +
        split_clauses(summary)
    )

    events = [
        event
        for event, pattern in EVENT_RULES.items()
        if re.search(pattern, text)
    ]

    positive = match_rules(
        clauses, POSITIVE_RULES
    )

    negative = match_rules(
        clauses, NEGATIVE_RULES
    )

    neutral = match_rules(
        clauses, NEUTRAL_RULES
    )

    confirmed_positive = [
        item for item in positive
        if not item["uncertain"]
    ]

    confirmed_negative = [
        item for item in negative
        if not item["uncertain"]
    ]

    uncertain = [
        item for item in positive + negative
        if item["uncertain"]
    ]

    restoration = any(
        item["reason"] == "Digital services restoration"
        for item in confirmed_positive
    )

    if restoration:

        confirmed_negative = [
            item for item in confirmed_negative
            if item["reason"] != "Operational shutdown"
        ]

    material_events = {
        "Acquisition",
        "Fundraising",
        "Legal",
        "Management Change",
        "Operational Disruption",
        "Credit Rating",
        "Promoter Transaction",
        "Earnings",
        "Sales",
        "Order Win"
    }

    if confirmed_positive and confirmed_negative:

        impact = "Mixed"
        evidence = confirmed_positive + confirmed_negative

    elif confirmed_positive:

        impact = "Bullish"
        evidence = confirmed_positive

    elif confirmed_negative:

        impact = "Bearish"
        evidence = confirmed_negative

    elif uncertain:

        impact = "Unclassified"
        evidence = uncertain

    elif neutral and not (
        set(events) & material_events
    ):

        impact = "Neutral"
        evidence = neutral

    else:

        impact = "Unclassified"
        evidence = []

    record["previous_impact"] = record.get("impact")
    record["impact"] = impact
    record["event_types"] = events or ["Other"]

    record["impact_reasons"] = sorted({
        item["reason"] for item in evidence
    })

    record["impact_evidence"] = evidence
    record["impact_method"] = "Advanced Rules V1.1"

    record["impact_scope"] = (
        "Article-level potential impact"
    )

    record["impact_review_required"] = True

    record["event_recognised"] = bool(events)

    return record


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


def run_tests():

    tests = [
        (
            "UFO Moviez India Ltd ad revenue surges 33%, net debtors fall",
            "Bullish"
        ),
        (
            "Force Motors December sales rise 28%",
            "Bullish"
        ),
        (
            "Company revenue drops 20%",
            "Bearish"
        ),
        (
            "Company revenue rises 15%, profit falls 10%",
            "Mixed"
        ),
        (
            "Company profit may rise next quarter",
            "Unclassified"
        ),
        (
            "Trading window closure",
            "Neutral"
        ),
        (
            "ICICI Bank restores digital banking services after technical disruption",
            "Bullish"
        ),
        (
            "Bank of India cyber attack triggers digital banking shutdown",
            "Bearish"
        ),
        (
            "Promoter acquires 18,525 shares",
            "Bullish"
        ),
        (
            "Company discloses pending litigation",
            "Unclassified"
        ),
        (
            "Company raises funds through preferential issue",
            "Unclassified"
        ),
        (
            "Company profit has not increased",
            "Unclassified"
        )
    ]

    passed = 0

    print("\nCLASSIFICATION QUALITY TESTS")
    print("-" * 60)

    for headline, expected in tests:

        result = classify({
            "headline": headline,
            "summary": "",
            "publisher": ""
        })

        actual = result["impact"]

        success = actual == expected

        if success:
            passed += 1

        print(
            "PASS" if success else "FAIL",
            "| Expected:", expected,
            "| Actual:", actual,
            "|", headline
        )

    print("\nTests passed:", passed, "/", len(tests))

    return passed == len(tests)


def main():

    started = time.monotonic()

    articles = json.loads(
        (DATA / "impact_classified_news.json")
        .read_text(encoding="utf-8")
    )

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V13.1")
    print("ADVANCED EVENT AND IMPACT CLASSIFICATION")
    print("=" * 60)

    tests_passed = run_tests()

    if not tests_passed:
        raise SystemExit(
            "Quality tests failed. Outputs not saved."
        )

    results = [
        classify(article)
        for article in articles
    ]

    old_counts = Counter(
        article.get("impact")
        for article in articles
    )

    new_counts = Counter(
        article["impact"]
        for article in results
    )

    event_counts = Counter()

    for article in results:
        event_counts.update(article["event_types"])

    recognised = sum(
        article["event_recognised"]
        for article in results
    )

    changed = sum(
        article["previous_impact"] != article["impact"]
        for article in results
    )

    assert len(results) == len(articles)

    save_json(
        "advanced_impact_news.json",
        results
    )

    print("\nTOTAL NEWS:", len(results))

    print("\nV13 VS V13.1 COMPARISON")
    print("-" * 60)

    for impact in [
        "Bullish",
        "Bearish",
        "Neutral",
        "Mixed",
        "Unclassified"
    ]:

        print(
            impact,
            "| V13:", old_counts[impact],
            "| V13.1:", new_counts[impact],
            "| Change:",
            new_counts[impact] - old_counts[impact]
        )

    print("\nEVENT RECOGNITION")
    print("-" * 60)

    print("Recognised events:", recognised)
    print("Other news:", len(results) - recognised)
    print("Impact classifications changed:", changed)

    print("Event coverage:",
          round(
              recognised / max(len(results), 1) * 100,
              2
          ), "%")

    for event, count in event_counts.most_common():
        print(event, "|", count)

    for impact in [
        "Bullish", "Bearish", "Neutral",
        "Mixed", "Unclassified"
    ]:

        print("\nSAMPLE", impact.upper(), "NEWS")
        print("-" * 60)

        samples = [
            article for article in results
            if article["impact"] == impact
        ][:5]

        for article in samples:

            print("Headline:", article.get("headline"))
            print("Publisher:", article.get("publisher"))
            print("Events:", article["event_types"])
            print("Reasons:", article["impact_reasons"])
            print("Evidence:", article["impact_evidence"])
            print()

    print("Execution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("\nADVANCED IMPACT CLASSIFICATION COMPLETED")


if __name__ == "__main__":
    main()
