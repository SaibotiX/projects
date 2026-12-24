"""Makes library/ from the texts fetched by fetch.py: python3 tools/build.py <folder with texts> [company ...]"""

import gzip
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).parent))
from lives import follow
from sentences import sentences, words

LIBRARY = Path(__file__).resolve().parents[1] / "library"


def companies() -> list[dict]:
    out = []
    for line in (LIBRARY / "companies.txt").read_text().splitlines():
        if line and line[0] != "#":
            slug, name, trade, numbers, free, end = line.split("|")
            spans = []
            for part in numbers.split(","):
                cik, _, years = part.partition(":")
                start, _, stop = years.partition("-")
                spans.append((int(cik), int(start or 0), int(stop or 9999)))
            out.append({"slug": slug, "name": name, "trade": trade, "spans": spans, "free": bool(free), "end": end})
    return out


def reports(company: dict, texts: Path) -> list[dict]:
    """One report a year: of several, the longest. found.json is written by fetch.py."""
    best = {}
    for filing in json.loads((texts / "found.json").read_text())[company["slug"]]:
        year = int(filing["date"][:4])
        if not any(cik == filing["cik"] and start <= year <= stop for cik, start, stop in company["spans"]):
            continue
        kept, whole = [], []
        for part in filing["parts"]:
            with gzip.open(texts / part["file"], "rt") as packed:
                text = packed.read()
            marked = "<PAGE>" not in text and bool(re.search(r"^\|[ :|-]+\|$", text, re.M))
            kept += sentences(text, marked, part["type"].startswith("EX"))
            whole.append(text)
        number = filing["accession"].replace("-", "")
        name = filing["parts"][0]["name"] if year > 2001 else ""      # before, the whole filing is one text there
        url = f"https://www.sec.gov/Archives/edgar/data/{filing['cik']}/" + (f"{number}/{name}" if name else f"{filing['accession']}.txt")
        report = {"year": year, "date": filing["date"], "url": url, "sentences": list(dict.fromkeys(kept)), "whole": "\n".join(whole)}
        if year not in best or len(report["whole"]) > len(best[year]["whole"]):
            best[year] = report
    return [best[year] for year in sorted(best)]


def build(company: dict, texts: Path) -> dict:
    found = reports(company, texts)
    sizes = [len(report["sentences"]) for report in found]
    thin = {i for i, size in enumerate(sizes)      # the words are elsewhere, in a paper report that was not filed as text
            if size < 0.45 * median(sizes[max(0, i - 2) : i] + sizes[i + 1 : i + 3] or [size])}
    used = [report for i, report in enumerate(found) if i not in thin]
    told = follow(used)
    count = len(used)
    first = {}
    for at, order in enumerate(told["order"]):
        for wording in order:
            first.setdefault(wording, at)
    changed = {at: [] for at in range(count)}      # new figures alone are no new wording
    for life in told["lives"]:
        for before, after in zip(life["w"], life["w"][1:]):
            if words(told["texts"][before]) != words(told["texts"][after]):
                changed[first[after]].append(after)
    per = []
    for at, report in enumerate(used):
        new = sum(1 for life in told["lives"] if life["born"] == at)
        gone = sum(1 for life in told["lives"] if life["last"] == at - 1)
        other = len(changed[at])
        per.append([report["year"], len(told["order"][at]), new, other, gone])
    pack = {
        "slug": company["slug"],
        "reports": [{"year": r["year"], "date": r["date"], "url": r["url"]} for r in used],
        "left_out": [found[i]["year"] for i in sorted(thin)],
        "texts": told["texts"], "order": told["order"],
        "lives": [[life["born"], life["last"], life.get("kept", 0), life["w"]] for life in told["lives"]],
        "could": told["true"],
    }
    (LIBRARY / "companies").mkdir(exist_ok=True)
    (LIBRARY / "companies" / f"{company['slug']}.json.gz").write_bytes(
        gzip.compress(json.dumps(pack, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))
    latest = [life for life in told["lives"] if life["last"] == count - 1]
    old = sum(1 for life in latest if used[-1]["year"] - used[life["born"]]["year"] >= 10)
    return {"slug": company["slug"], "name": company["name"], "trade": company["trade"], "free": company["free"], "end": company["end"],
            "per": per, "old": round(100 * old / max(1, len(latest))), "could": len(told["true"])}


if __name__ == "__main__":
    texts, only = Path(sys.argv[1]), set(sys.argv[2:])
    path = LIBRARY / "catalogue.json"
    catalogue = {entry["slug"]: entry for entry in json.loads(path.read_text())} if path.exists() and only else {}
    chosen = [company for company in companies() if not only or company["slug"] in only]
    with ProcessPoolExecutor(3) as pool:
        for entry in pool.map(build, chosen, [texts] * len(chosen)):
            catalogue[entry["slug"]] = entry
            print(entry["slug"], len(entry["per"]), "reports", flush=True)
    path.write_text(json.dumps(sorted(catalogue.values(), key=lambda e: e["name"].lower()), ensure_ascii=False, separators=(",", ":")))
