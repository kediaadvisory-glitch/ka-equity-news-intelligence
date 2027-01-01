import json
import sqlite3
import time

from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"

DB_PATH = DATA / "ka_equity_news.db"
INPUT_PATH = DATA / "advanced_impact_news.json"


def utc_now():

    return datetime.now(timezone.utc).isoformat()


def create_database(connection):

    connection.executescript("""
        CREATE TABLE IF NOT EXISTS news (
            id TEXT PRIMARY KEY,
            headline TEXT NOT NULL,
            summary TEXT,
            publisher TEXT,
            source_type TEXT,
            source_url TEXT,
            published_at TEXT,
            category TEXT,
            sector TEXT,
            impact TEXT,
            publisher_tier TEXT,
            quality_score REAL,
            nifty500_news INTEGER DEFAULT 0,
            company_count INTEGER DEFAULT 0,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            raw_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_news_date
        ON news(published_at);

        CREATE INDEX IF NOT EXISTS idx_news_sector
        ON news(sector);

        CREATE INDEX IF NOT EXISTS idx_news_impact
        ON news(impact);

        CREATE INDEX IF NOT EXISTS idx_news_publisher
        ON news(publisher);

        CREATE TABLE IF NOT EXISTS news_companies (
            news_id TEXT NOT NULL,
            isin TEXT NOT NULL,
            company TEXT,
            PRIMARY KEY(news_id, isin),
            FOREIGN KEY(news_id)
                REFERENCES news(id)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_company_isin
        ON news_companies(isin);

        CREATE TABLE IF NOT EXISTS news_sectors (
            news_id TEXT NOT NULL,
            sector TEXT NOT NULL,
            PRIMARY KEY(news_id, sector),
            FOREIGN KEY(news_id)
                REFERENCES news(id)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_sector_name
        ON news_sectors(sector);

        CREATE TABLE IF NOT EXISTS news_events (
            news_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            PRIMARY KEY(news_id, event_type),
            FOREIGN KEY(news_id)
                REFERENCES news(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS import_log (
            run_id INTEGER PRIMARY KEY AUTOINCREMENT,
            imported_at TEXT NOT NULL,
            input_records INTEGER,
            new_records INTEGER,
            existing_records INTEGER,
            total_records INTEGER
        );
    """)


def normalize_date(value):

    if not value:
        return None

    try:

        date = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if date.tzinfo is None:
            return None

        return date.astimezone(
            timezone.utc
        ).isoformat()

    except (ValueError, TypeError):

        return None


def import_news(connection, articles):

    inserted = 0
    updated = 0

    timestamp = utc_now()

    for article in articles:

        article_id = article["id"]

        exists = connection.execute(
            "SELECT 1 FROM news WHERE id = ?",
            (article_id,)
        ).fetchone()

        if exists:
            updated += 1
        else:
            inserted += 1

        connection.execute("""
            INSERT INTO news (
                id, headline, summary,
                publisher, source_type,
                source_url, published_at,
                category, sector, impact,
                publisher_tier, quality_score,
                nifty500_news, company_count,
                first_seen, last_seen, raw_json
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(id) DO UPDATE SET
                headline = excluded.headline,
                summary = excluded.summary,
                publisher = excluded.publisher,
                source_type = excluded.source_type,
                source_url = excluded.source_url,
                published_at = excluded.published_at,
                category = excluded.category,
                sector = excluded.sector,
                impact = excluded.impact,
                publisher_tier = excluded.publisher_tier,
                quality_score = excluded.quality_score,
                nifty500_news = excluded.nifty500_news,
                company_count = excluded.company_count,
                last_seen = excluded.last_seen,
                raw_json = excluded.raw_json
        """, (
            article_id,
            article.get("headline") or "",
            article.get("summary"),
            article.get("publisher"),
            article.get("source_type"),
            article.get("url"),
            normalize_date(
                article.get("published_at")
            ),
            article.get("category"),
            article.get("sector"),
            article.get("impact"),
            article.get("publisher_tier"),
            article.get("quality_score"),
            int(bool(article.get("nifty500_news"))),
            len(article.get("matched_companies") or []),
            timestamp,
            timestamp,
            json.dumps(article, ensure_ascii=False)
        ))

        for table in [
            "news_companies",
            "news_sectors",
            "news_events"
        ]:

            connection.execute(
                f"DELETE FROM {table} WHERE news_id = ?",
                (article_id,)
            )

        for company in article.get(
            "matched_companies"
        ) or []:

            isin = company.get("isin")

            if isin:

                connection.execute("""
                    INSERT OR IGNORE INTO news_companies
                    (news_id, isin, company)
                    VALUES (?, ?, ?)
                """, (
                    article_id,
                    isin,
                    company.get("company")
                ))

        for sector in article.get(
            "standard_sectors"
        ) or []:

            connection.execute("""
                INSERT OR IGNORE INTO news_sectors
                (news_id, sector)
                VALUES (?, ?)
            """, (article_id, sector))

        for event in article.get(
            "event_types"
        ) or []:

            connection.execute("""
                INSERT OR IGNORE INTO news_events
                (news_id, event_type)
                VALUES (?, ?)
            """, (article_id, event))

    total = connection.execute(
        "SELECT COUNT(*) FROM news"
    ).fetchone()[0]

    connection.execute("""
        INSERT INTO import_log (
            imported_at,
            input_records,
            new_records,
            existing_records,
            total_records
        )
        VALUES (?, ?, ?, ?, ?)
    """, (
        timestamp,
        len(articles),
        inserted,
        updated,
        total
    ))

    return inserted, updated, total


def main():

    started = time.monotonic()

    articles = json.loads(
        INPUT_PATH.read_text(encoding="utf-8")
    )

    if not isinstance(articles, list):
        raise ValueError("Expected a news article list")

    if not articles:
        raise ValueError("Input news list is empty")

    ids = [article.get("id") for article in articles]

    if any(not value for value in ids):
        raise ValueError("Missing article ID")

    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate input article IDs")

    DATA.mkdir(exist_ok=True)

    connection = sqlite3.connect(
        DB_PATH, timeout=30
    )

    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")

    try:

        create_database(connection)

        with connection:

            inserted, updated, total = import_news(
                connection, articles
            )

        print("=" * 60)
        print("KA EQUITY NEWS INTELLIGENCE V14")
        print("HISTORICAL NEWS DATABASE")
        print("=" * 60)

        print("Input news:", len(articles))
        print("New records inserted:", inserted)
        print("Existing records updated:", updated)
        print("Total historical records:", total)

        print("\nDATABASE TABLES")
        print("-" * 60)

        for table in [
            "news",
            "news_companies",
            "news_sectors",
            "news_events",
            "import_log"
        ]:

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(table, "|", count)

        print("\nIMPACT DISTRIBUTION")
        print("-" * 60)

        for impact, count in connection.execute("""
            SELECT impact, COUNT(*)
            FROM news
            GROUP BY impact
            ORDER BY COUNT(*) DESC
        """):

            print(impact, "|", count)

        print("\nHISTORICAL DATE COVERAGE")

        oldest, latest = connection.execute("""
            SELECT MIN(published_at),
                   MAX(published_at)
            FROM news
        """).fetchone()

        print("Oldest publication:", oldest)
        print("Latest publication:", latest)

        print("\nPUBLICATION PERIOD FILTERS")

        for hours in [24, 48, 168, 360]:

            count = connection.execute("""
                SELECT COUNT(*)
                FROM news
                WHERE julianday(published_at)
                    >= julianday('now', ?)
                AND julianday(published_at)
                    <= julianday('now')
            """, (f"-{hours} hours",)).fetchone()[0]

            print(hours, "hours |", count)

        invalid_dates = connection.execute("""
            SELECT COUNT(*) FROM news
            WHERE published_at IS NULL
        """).fetchone()[0]

        print("\nInvalid publication dates:", invalid_dates)

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        print("Database integrity:", integrity)
        print("Foreign key errors:", len(foreign_errors))

        assert integrity == "ok"
        assert not foreign_errors

        connection.execute(
            "PRAGMA wal_checkpoint(TRUNCATE)"
        )

        print("Database location:", DB_PATH)

        print("Database size:",
              round(DB_PATH.stat().st_size / 1024, 2),
              "KB")

        print("Execution time:",
              round(time.monotonic() - started, 2),
              "seconds")

        print("\nHISTORICAL DATABASE COMPLETED")

    finally:

        connection.close()


if __name__ == "__main__":
    main()
