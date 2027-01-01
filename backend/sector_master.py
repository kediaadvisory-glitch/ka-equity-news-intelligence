import json
import csv
import time

from pathlib import Path
from collections import defaultdict, Counter

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = BASE_DIR / "data"
CONFIG = BASE_DIR / "config"


def load_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def normalize(value):

    return str(value or "").strip().casefold()


def build_sector_lookup():

    mapping = load_json(
        CONFIG / "sector_mapping.json"
    )

    lookup = {}

    for sector, aliases in mapping.items():

        for alias in aliases:

            key = normalize(alias)

            if key in lookup and lookup[key] != sector:
                raise ValueError(
                    "Conflicting sector alias: " + alias
                )

            lookup[key] = sector

    return lookup, set(mapping)


def build_overrides(companies, valid_sectors):

    config = load_json(
        CONFIG / "company_sector_overrides.json"
    )

    index = defaultdict(set)

    for company in companies:

        for exchange in ["NSE", "BSE"]:

            for symbol in company.get(
                exchange.lower() + "_symbols", []
            ):

                index[
                    (exchange, symbol.upper())
                ].add(company["isin"])

    overrides = {}

    for sector, exchanges in config.items():

        if sector not in valid_sectors:
            raise ValueError("Invalid sector: " + sector)

        for exchange, symbols in exchanges.items():

            for symbol in symbols:

                matches = index.get(
                    (exchange, symbol.upper()), set()
                )

                if len(matches) != 1:
                    raise ValueError(
                        f"Missing or ambiguous symbol: "
                        f"{exchange}:{symbol}"
                    )

                isin = next(iter(matches))

                if isin in overrides:
                    if overrides[isin] != sector:
                        raise ValueError(
                            "Conflicting override: " + isin
                        )

                overrides[isin] = sector

    return overrides


def main():

    started = time.monotonic()

    companies = load_json(
        DATA / "company_master.json"
    )

    lookup, valid_sectors = build_sector_lookup()

    overrides = build_overrides(
        companies, valid_sectors
    )

    counts = Counter()
    sources = Counter()
    classified = []
    unclassified = []

    for company in companies:

        record = dict(company)

        original = company.get(
            "sector"
        ) or "Unclassified"

        standard = lookup.get(
            normalize(original),
            "Unclassified"
        )

        isin = company["isin"]

        if isin in overrides:

            sector = overrides[isin]
            source = "Company Override"

        elif standard != "Unclassified":

            sector = standard
            source = "Existing Master"

        else:

            sector = "Unclassified"
            source = "Pending"

        record["original_sector"] = original
        record["standard_sector"] = sector
        record["sector"] = sector
        record["sector_source"] = source

        counts[sector] += 1
        sources[source] += 1

        classified.append(record)

        if sector == "Unclassified":
            unclassified.append(record)

    assert len(classified) == len(companies)

    assert len({
        c["isin"] for c in classified
    }) == len(companies)

    output = DATA / "sector_company_master.json"

    temporary = output.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            classified,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temporary.replace(output)

    pending_file = DATA / "unclassified_companies.csv"

    with pending_file.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "ISIN",
            "Company",
            "NSE Symbols",
            "BSE Symbols",
            "Instrument Type",
            "Sector"
        ])

        for company in unclassified:

            writer.writerow([
                company["isin"],
                company["company"],
                ",".join(company.get("nse_symbols", [])),
                ",".join(company.get("bse_symbols", [])),
                company.get("instrument_type", ""),
                ""
            ])

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V11")
    print("STANDARDIZED COMPANY SECTOR MASTER")
    print("=" * 60)

    print("Total securities:", len(companies))
    print("Standard sector categories:", len(valid_sectors))
    print("Company overrides:", len(overrides))
    print("Classified securities:",
          len(companies) - len(unclassified))
    print("Unclassified securities:", len(unclassified))

    print("\nCLASSIFICATION SOURCES")
    print("-" * 60)

    for source, count in sources.most_common():
        print(source, "|", count)

    print("\nSTANDARD SECTOR DISTRIBUTION")
    print("-" * 60)

    for sector, count in counts.most_common():
        print(sector, "|", count)

    print("\nExecution time:",
          round(time.monotonic() - started, 2),
          "seconds")

    print("Sector master saved:", output)
    print("Pending companies saved:", pending_file)

    print("\nSECTOR MASTER COMPLETED")


if __name__ == "__main__":
    main()
