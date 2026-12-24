"""Makes onegoesunder/companies.json from the public books of the SEC: which American companies went
bankrupt (form 8-K, item 1.03), and what every company's yearly report said (XBRL frames).

    python3 tools/make_companies.py CACHE_FOLDER

About 1000 requests, three a second, each kept in the folder. Needs only Python. The SEC asks
automated clients to name a contact: whoever runs this puts their own into AGENT."""

import calendar
import datetime
import json
import pathlib
import random
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from onegoesunder.house import danger

FIRST, LAST = 2010, 2019             # years whose books are shown
SALES = 100e6                        # smaller companies are left out
LIVES, UNDER_FROM, UNDER_TO = 3, 60, 550     # years a survivor must go on reporting; days after the books
AGENT = "generic-research-client/1.0"
CACHE = pathlib.Path(sys.argv[1])
TAGS = {
    "sales": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
              "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "profit": ["NetIncomeLoss", "ProfitLoss"], "flow": ["NetCashProvidedByUsedInOperatingActivities",
              "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "interest": ["InterestExpense", "InterestExpenseDebt", "InterestExpenseNonoperating", "InterestPaidNet", "InterestPaid"],
    "owns": ["Assets"], "owes": ["Liabilities"], "equity": ["StockholdersEquity",
              "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"]}
AT_END = {"owns", "owes", "equity", "cash"}


def get(url):
    kept = CACHE / (url.split("//")[1].replace("/", "_").replace("?", "_") + ".json")
    if kept.exists():
        return json.loads(kept.read_text())
    time.sleep(0.3)
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=20) as answer:
                text = answer.read().decode()
            break
        except OSError as error:
            if getattr(error, "code", None) == 404:
                text = '{"data": []}'
                break
            print(error, url, flush=True)
            time.sleep(2 + attempt)
    else:
        raise TimeoutError(url)
    kept.write_text(text)
    return json.loads(text)


def notices(first, last):
    """All notices of a span of days that tell of a bankruptcy (item 1.03)."""
    found, start = [], 0
    try:
        while True:
            page = get("https://efts.sec.gov/LATEST/search-index?q=bankruptcy%20%22chapter%2011%22&forms=8-K"
                       f"&startdt={first}&enddt={last}&from={start}")
            hits = page["hits"]["hits"]
            found += [hit["_source"] for hit in hits if "1.03" in (hit["_source"].get("items") or [])]
            start += len(hits)
            if len(hits) < 100 or start >= 900:
                return found
    except TimeoutError:
        # Some spans fail every time; halves of them work.
        middle = first + (last - first) / 2
        if first == last:
            print("given up:", first, flush=True)
            return found
        return notices(first, middle) + notices(middle + datetime.timedelta(1), last)


def bankruptcies():
    """cik -> the first day a bankruptcy was reported"""
    found = {}
    for year in range(FIRST + 1, LAST + 3):
        for month in range(1, 13):
            for notice in notices(datetime.date(year, month, 1),
                                  datetime.date(year, month, calendar.monthrange(year, month)[1])):
                for cik in notice["ciks"]:
                    found[cik] = min(found.get(cik, "9"), notice["file_date"])
        print(year, len(found), flush=True)
    return found


def books():
    """(cik, year) -> figures in dollars, with the day the books were closed"""
    all_books = {}
    for year in range(FIRST - 1, LAST + LIVES + 1):
        for what, tags in TAGS.items():
            when = f"CY{year}Q4I" if what in AT_END else f"CY{year}"
            for tag in tags:
                for row in get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{when}.json").get("data", []):
                    book = all_books.setdefault((row["cik"], year), {})
                    if what == "sales":
                        book[what] = max(book.get(what, 0), row["val"])
                    else:
                        book.setdefault(what, row["val"])
                    book["name"] = row["entityName"]
                    if what == "owns":
                        book["end"] = row["end"]
    return all_books


def page(book, before):
    """The figures as the players see them: for every 100 dollars of sales."""
    if "owes" not in book and "equity" in book and "owns" in book:
        book["owes"] = book["owns"] - book["equity"]
    need = ("sales", "profit", "flow", "owns", "owes", "cash", "end")
    if any(k not in book for k in need) or book["sales"] < SALES or not before or not before.get("sales"):
        return None
    scale = 100 / book["sales"]
    figures = {k: round(book[k] * scale) for k in ("profit", "flow", "owns", "owes", "cash")}
    figures["interest"] = round(abs(book["interest"]) * scale) if "interest" in book else None
    figures["before"] = round(before["sales"] * scale)
    if figures["owns"] > 1500 or not 20 <= figures["before"] <= 400:
        return None
    return figures


def main():
    fallen, every = bankruptcies(), books()
    pool, seen = [], set()
    for (cik, year), book in sorted(every.items()):
        if not FIRST <= year <= LAST:
            continue
        figures = page(book, every.get((cik, year - 1)))
        if not figures:
            continue
        end = datetime.date.fromisoformat(book["end"])
        if book["name"].startswith("Energy Future"):
            continue      # bankrupt since 2014, but the search finds only a later notice
        gone = fallen.get(f"{cik:010}")
        entry = {"cik": cik, "name": book["name"], "year": year, "sales": round(book["sales"] / 1e6),
                 "figures": figures}
        goes_on = all("owns" in every.get((cik, year + n), {}) for n in range(1, LIVES + 1))
        if gone and goes_on and (datetime.date.fromisoformat(gone) - end).days <= UNDER_TO + 700:
            continue      # often only a daughter company fell, and the parent had to tell
        if gone:
            days = (datetime.date.fromisoformat(gone) - end).days
            if UNDER_FROM <= days <= UNDER_TO:
                pool.append(entry | {"under": gone})
            elif days > UNDER_TO + 700:
                pool.append(entry | {"under": None})
        elif goes_on:
            pool.append(entry | {"under": None})
    # Of a company that fell, only the last books before the fall.
    last = {}
    for entry in pool:
        if entry["under"]:
            last[entry["cik"]] = entry
    pool = [e for e in pool if not e["under"] or last[e["cik"]] is e]
    # Of the survivors of a year most are chosen among the third whose books look worst.
    chance, chosen = random.Random("one goes under"), [e for e in pool if e["under"]]
    for year in range(FIRST, LAST + 1):
        fine = sorted((e for e in pool if e["year"] == year and not e["under"]),
                      key=lambda e: danger(e["figures"]), reverse=True)
        third = len(fine) // 3
        chosen += chance.sample(fine[:third], min(34, third)) + chance.sample(fine[third:], 8)
    for entry in chosen:
        about = get(f"https://data.sec.gov/submissions/CIK{entry.pop('cik'):010}.json")
        entry["trade"] = (about.get("sicDescription") or "not said").replace("&amp;", "&")
    print(len(chosen), "companies,", sum(bool(e["under"]) for e in chosen), "went under")
    (pathlib.Path(__file__).parent.parent / "onegoesunder" / "companies.json").write_text(
        "[\n" + ",\n".join(json.dumps(e, sort_keys=True) for e in chosen) + "\n]\n")


if __name__ == "__main__":
    main()
