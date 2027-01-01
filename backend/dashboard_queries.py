import json
import sqlite3
import time

from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"
DB_PATH = DATA / "ka_equity_news.db"

VALID_HOURS = [0, 24, 48, 168, 360]

VALID_IMPACTS = [
    "Bullish", "Bearish", "Neutral",
    "Mixed", "Unclassified"
]

VALID_SORTS = {
    "latest": "n.published_at DESC, n.id ASC",
    "oldest": "n.published_at ASC, n.id ASC",
    "quality": "n.quality_score DESC, n.published_at DESC, n.id ASC"
}


def connect():

    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)

    connection = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True,
        timeout=30
    )

    connection.row_factory = sqlite3.Row

    return connection


def build_filters(
    hours=360,
    sector=None,
    isin=None,
    impact=None,
    publisher=None,
    publisher_tier=None,
    source_type=None,
    event_type=None,
    category=None,
    nifty500=False,
    keyword=None
):

    conditions = []
    parameters = []

    hours = int(hours)

    if hours not in VALID_HOURS:
        raise ValueError("Invalid publication period")

    if hours:

        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=hours)

        conditions.append(
            "julianday(n.published_at) >= julianday(?)"
        )
        parameters.append(cutoff.isoformat())

        conditions.append(
            "julianday(n.published_at) <= julianday(?)"
        )
        parameters.append(now.isoformat())

    if sector:

        if sector in ["Unclassified", "Multi-Sector"]:

            conditions.append("n.sector = ?")

        else:

            conditions.append("""
                EXISTS (
                    SELECT 1 FROM news_sectors s
                    WHERE s.news_id = n.id
                    AND s.sector = ?
                )
            """)

        parameters.append(sector)

    if isin:

        conditions.append("""
            EXISTS (
                SELECT 1 FROM news_companies c
                WHERE c.news_id = n.id
                AND c.isin = ?
            )
        """)

        parameters.append(isin)

    if impact and impact not in VALID_IMPACTS:
        raise ValueError("Invalid impact")

    exact_filters = {
        "impact": impact,
        "publisher": publisher,
        "publisher_tier": publisher_tier,
        "source_type": source_type,
        "category": category
    }

    for column, value in exact_filters.items():

        if value:
            conditions.append(f"n.{column} = ?")
            parameters.append(value)

    if event_type:

        conditions.append("""
            EXISTS (
                SELECT 1 FROM news_events e
                WHERE e.news_id = n.id
                AND e.event_type = ?
            )
        """)

        parameters.append(event_type)

    if nifty500:
        conditions.append("n.nifty500_news = 1")

    if keyword:

        conditions.append("""
            (
                instr(
                    lower(COALESCE(n.headline, '')),
                    lower(?)
                ) > 0
                OR
                instr(
                    lower(COALESCE(n.summary, '')),
                    lower(?)
                ) > 0
            )
        """)

        parameters.extend([keyword, keyword])

    where = (
        " WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    return where, parameters


def get_news(
    page=1,
    page_size=25,
    sort="latest",
    **filters
):

    page = int(page)
    page_size = int(page_size)

    if page < 1:
        raise ValueError("Invalid page")

    if page_size not in [25, 50, 100]:
        raise ValueError("Invalid page size")

    if sort not in VALID_SORTS:
        raise ValueError("Invalid sorting option")

    where, parameters = build_filters(**filters)

    offset = (page - 1) * page_size

    connection = connect()

    try:

        connection.execute("BEGIN")

        total = connection.execute(
            "SELECT COUNT(*) FROM news n" + where,
            parameters
        ).fetchone()[0]

        rows = connection.execute(
            "SELECT n.raw_json FROM news n"
            + where
            + " ORDER BY "
            + VALID_SORTS[sort]
            + " LIMIT ? OFFSET ?",
            parameters + [page_size, offset]
        ).fetchall()

        articles = [
            json.loads(row["raw_json"])
            for row in rows
        ]

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (
                total + page_size - 1
            ) // page_size,
            "articles": articles
        }

    finally:

        connection.close()


def get_dashboard_summary(**filters):

    where, parameters = build_filters(**filters)

    connection = connect()

    try:

        connection.execute("BEGIN")

        total = connection.execute(
            "SELECT COUNT(*) FROM news n" + where,
            parameters
        ).fetchone()[0]

        impacts = {
            impact: 0
            for impact in VALID_IMPACTS
        }

        rows = connection.execute(
            "SELECT n.impact, COUNT(*) AS count "
            "FROM news n"
            + where
            + " GROUP BY n.impact",
            parameters
        ).fetchall()

        for row in rows:
            impacts[row["impact"]] = row["count"]

        sectors = connection.execute(
            """
            SELECT s.sector, COUNT(*) AS count
            FROM news n
            JOIN news_sectors s
            ON s.news_id = n.id
            """
            + where
            + " GROUP BY s.sector"
            + " ORDER BY count DESC",
            parameters
        ).fetchall()

        publishers = connection.execute(
            """
            SELECT n.publisher, COUNT(*) AS count
            FROM news n
            """
            + where
            + " GROUP BY n.publisher"
            + " ORDER BY count DESC LIMIT 15",
            parameters
        ).fetchall()

        sources = connection.execute(
            """
            SELECT n.source_type, COUNT(*) AS count
            FROM news n
            """
            + where
            + " GROUP BY n.source_type",
            parameters
        ).fetchall()

        return {
            "total_news": total,
            "impacts": impacts,
            "sectors": [dict(row) for row in sectors],
            "publishers": [
                dict(row) for row in publishers
            ],
            "sources": [
                dict(row) for row in sources
            ]
        }

    finally:

        connection.close()


def get_filter_options():

    connection = connect()

    try:

        options = {}

        for column in [
            "publisher",
            "publisher_tier",
            "source_type",
            "category"
        ]:

            rows = connection.execute(
                f"SELECT DISTINCT {column} FROM news "
                f"WHERE {column} IS NOT NULL "
                f"AND {column} != '' "
                f"ORDER BY {column}"
            ).fetchall()

            options[column] = [
                row[0] for row in rows
            ]

        options["sectors"] = [
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT sector "
                "FROM news_sectors ORDER BY sector"
            )
        ]

        options["events"] = [
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT event_type "
                "FROM news_events ORDER BY event_type"
            )
        ]

        options["impacts"] = VALID_IMPACTS
        options["hours"] = VALID_HOURS

        return options

    finally:

        connection.close()


def search_companies(
    keyword="",
    exchange=None,
    nifty500=False,
    limit=25
):

    companies = json.loads(
        (DATA / "sector_company_master.json")
        .read_text(encoding="utf-8")
    )

    keyword = str(keyword).strip().casefold()

    if exchange not in [None, "NSE", "BSE"]:
        raise ValueError("Invalid exchange")

    results = []

    for company in companies:

        nse = company.get("nse_symbols") or []
        bse = company.get("bse_symbols") or []

        if exchange == "NSE" and not nse:
            continue

        if exchange == "BSE" and not bse:
            continue

        if nifty500 and not company.get("nifty500"):
            continue

        values = [
            company.get("company", ""),
            company.get("isin", "")
        ] + nse + bse + (
            company.get("aliases") or []
        )

        if keyword and not any(
            keyword in str(value).casefold()
            for value in values
        ):
            continue

        exact = any(
            keyword == str(value).casefold()
            for value in values
        )

        results.append((
            0 if exact else 1,
            company
        ))

    results.sort(
        key=lambda item: (
            item[0],
            str(
                item[1].get("company", "")
            ).casefold()
        )
    )

    return [
        company
        for _, company in results[
            :max(1, min(int(limit), 100))
        ]
    ]


def main():

    started = time.monotonic()

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V15")
    print("DASHBOARD DATA ACCESS ENGINE")
    print("=" * 60)

    print("\nPUBLICATION PERIOD TESTS")

    for hours in [24, 48, 168, 360, 0]:

        result = get_news(hours=hours)

        print(
            "All history" if hours == 0
            else f"{hours} hours",
            "| Records:", result["total"]
        )

    print("\nIMPACT FILTER TESTS")

    for impact in VALID_IMPACTS:

        result = get_news(
            hours=0,
            impact=impact
        )

        print(impact, "|", result["total"])

        assert all(
            a["impact"] == impact
            for a in result["articles"]
        )

    print("\nSECTOR FILTER TESTS")

    for sector in [
        "Banks", "Auto", "IT",
        "Metals", "Pharma & Health"
    ]:

        result = get_news(
            hours=0,
            sector=sector
        )

        print(sector, "|", result["total"])

        assert all(
            sector in a.get("standard_sectors", [])
            for a in result["articles"]
        )

    print("\nCOMPANY SEARCH TESTS")

    for keyword in [
        "RELIANCE", "SBIN", "TCS",
        "HDFCBANK", "TATAMOTORS"
    ]:

        companies = search_companies(
            keyword,
            limit=3
        )

        print("\nSearch:", keyword)

        for company in companies:

            news = get_news(
                hours=0,
                isin=company["isin"]
            )

            print(
                company["company"],
                "| ISIN:", company["isin"],
                "| News:", news["total"]
            )

    print("\nEXCHANGE SEARCH TESTS")

    for exchange in ["NSE", "BSE"]:

        results = search_companies(
            "RELIANCE",
            exchange=exchange
        )

        print(exchange, "| Matches:", len(results))

    print("\nNIFTY500 FILTER")

    result = get_news(
        hours=0,
        nifty500=True
    )

    print("Nifty500 news:", result["total"])

    print("\nKEYWORD SEARCH TESTS")

    for keyword in [
        "order", "profit", "sales", "dividend"
    ]:

        result = get_news(
            hours=0,
            keyword=keyword
        )

        print(keyword, "|", result["total"])

    print("\nCOMBINED FILTER TEST")

    result = get_news(
        hours=0,
        sector="Auto",
        impact="Bullish"
    )

    print("Bullish Auto news:", result["total"])

    print("\nPAGINATION TEST")

    first = get_news(
        hours=0,
        page=1,
        page_size=25
    )

    second = get_news(
        hours=0,
        page=2,
        page_size=25
    )

    first_ids = {
        a["id"] for a in first["articles"]
    }

    second_ids = {
        a["id"] for a in second["articles"]
    }

    overlap = first_ids & second_ids

    print("Page 1 records:", len(first_ids))
    print("Page 2 records:", len(second_ids))
    print("Total pages:", first["total_pages"])
    print("Page overlap:", len(overlap))

    assert not overlap

    print("\nDYNAMIC FILTER OPTIONS")

    options = get_filter_options()

    for name, values in options.items():
        print(name, "| Options:", len(values))

    print("\nDASHBOARD SUMMARY")

    summary = get_dashboard_summary(hours=0)

    print(json.dumps(
        summary,
        indent=2,
        ensure_ascii=False
    ))

    assert sum(
        summary["impacts"].values()
    ) == summary["total_news"]

    assert first["total"] == summary["total_news"]

    print("\nExecution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("\nDASHBOARD DATA ACCESS COMPLETED")


if __name__ == "__main__":
    main()
