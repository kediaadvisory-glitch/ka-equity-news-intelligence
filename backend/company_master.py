import csv
import json
import re
from pathlib import Path
from collections import Counter, defaultdict

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG = BASE_DIR / "config"
DATA = BASE_DIR / "data"


def read_csv(filename):
    with (CONFIG / filename).open(
        encoding="utf-8-sig", newline=""
    ) as f:
        return list(csv.DictReader(f))


def clean(value):
    return str(value or "").strip()


def build_company_master():

    stocks = read_csv("all_listed_stocks.csv")
    nifty = read_csv("nifty500.csv")

    nifty_map = {
        clean(r["Symbol"]).upper(): r
        for r in nifty
    }

    grouped = defaultdict(list)
    excluded = []

    for stock in stocks:

        isin = clean(stock["ISIN"]).upper()

        if not re.fullmatch(
            r"INE[A-Z0-9]{4}(?:01|25|23)[0-9]{3}", isin
        ):
            excluded.append(stock)
            continue

        grouped[isin].append(stock)

    companies = []
    missing_names = []

    for isin, listings in grouped.items():

        names = set()
        nse_symbols = set()
        bse_symbols = set()
        sectors = set()
        nifty500 = False
        sme_candidate = False

        for listing in listings:

            exchange = clean(listing["Exchange"]).upper()
            symbol = clean(listing["Symbol"]).upper()
            name = clean(listing["Company Name"])
            series = clean(listing["Series"]).upper()

            if name:
                names.add(name)

            if exchange == "NSE":

                if symbol:
                    nse_symbols.add(symbol)

                if series in {"SM", "ST"}:
                    sme_candidate = True

                if symbol in nifty_map:

                    nifty500 = True
                    reference = nifty_map[symbol]

                    if clean(reference["Company"]):
                        names.add(clean(reference["Company"]))

                    if clean(reference["Sector"]):
                        sectors.add(clean(reference["Sector"]))

            elif exchange == "BSE":

                if symbol:
                    bse_symbols.add(symbol)

                if series in {"M", "MT"}:
                    sme_candidate = True

        company = {
            "isin": isin,
            "instrument_type": (
                "Equity" if isin[7:9] == "01"
                else "Trust Unit Candidate"
            ),
            "company": max(
                sorted(names), key=len, default=""
            ),
            "aliases": sorted(names),
            "nse_symbols": sorted(nse_symbols),
            "bse_symbols": sorted(bse_symbols),
            "exchanges": sorted({
                clean(r["Exchange"]) for r in listings
            }),
            "sector": sorted(sectors)[0]
                      if len(sectors) == 1
                      else "Unclassified",
            "nifty500": nifty500,
            "sme_candidate": sme_candidate,
            "listing_count": len(listings),
            "listings": listings
        }

        if not company["company"]:
            missing_names.append(company)

        companies.append(company)

    companies.sort(
        key=lambda r: (r["company"].lower(), r["isin"])
    )

    DATA.mkdir(parents=True, exist_ok=True)

    outputs = {
        "company_master.json": companies,
        "missing_company_names.json": missing_names,
        "excluded_instruments.json": excluded
    }

    for filename, records in outputs.items():
        (DATA / filename).write_text(
            json.dumps(records, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    print("=" * 60)
    print("KA EQUITY NEWS INTELLIGENCE V5")
    print("NSE + BSE COMPANY MASTER")
    print("=" * 60)

    print("Original records:", len(stocks))
    print("Excluded instrument records:", len(excluded))
    print("Equity candidate listings:",
          sum(len(v) for v in grouped.values()))
    print("Unique equity candidate ISINs:", len(companies))

    print("NSE only:", sum(
        bool(c["nse_symbols"]) and not c["bse_symbols"]
        for c in companies
    ))

    print("BSE only:", sum(
        bool(c["bse_symbols"]) and not c["nse_symbols"]
        for c in companies
    ))

    print("Dual listed:", sum(
        bool(c["nse_symbols"]) and bool(c["bse_symbols"])
        for c in companies
    ))

    print("Nifty 500 mapped:", sum(
        c["nifty500"] for c in companies
    ))

    print("SME candidates:", sum(
        c["sme_candidate"] for c in companies
    ))

    print("Missing company names:", len(missing_names))

    print("\nSECTOR DISTRIBUTION")

    for sector, count in Counter(
        c["sector"] for c in companies
    ).most_common():
        print(sector, ":", count)

    print("\nOUTPUT FILES")

    for filename in outputs:
        print(DATA / filename)

    print("\nCOMPANY MASTER COMPLETED")

    return companies


if __name__ == "__main__":
    build_company_master()
