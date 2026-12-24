"""Makes a shelf, the list of work, from reports brought in by fetch.py.

    PYTHONPATH=. python3 tools/make_shelf.py REPORTS.jsonl missingyears/shelf.jsonl.gz

The rule. Every table that statements.py finds in a yearly report filed from 1993 to 2008 is looked
at. If the plain machine reads all of it, its reading is given away with the list. If it closes at
least one real sum and its sums use at least half of the lines with amounts, but it cannot finish,
the table is work for agents; so is a note in which the last column is the sum of the others on at
least three lines and half of all. Everything else is left out, because nobody knows whether it can be
read at all. The same input gives the same file, byte for byte.
"""

import collections
import gzip
import json
import re
import sys
from multiprocessing import Pool

import machine
from missingyears.accounts import judge
from missingyears.reading import entries, is_amount_line, words
from missingyears.statements import KINDS, find_all


def years_printed(lines):
    return {y for s in lines if not is_amount_line(s) for y in re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", s)}


def wanted(t):
    """True if a table that the machine cannot finish is work for agents, by the rule above."""
    sums, part = machine.closes(t)
    if t["kind"] == "note":
        rows, of = machine.across(t)
        return sums >= 1 and part >= .5 or rows >= 3 and rows * 2 >= of
    return sums >= 2 and part >= .5 and bool(years_printed(t["lines"]))


def tables(report):
    """[(table, reading or None)] of one report; main statements first, as the notes are tied to them."""
    out, main = [], []
    for n, t in enumerate(sorted(find_all(report["text"]), key=lambda t: (t["kind"] == "note", KINDS.index(t["kind"])
                                                                          if t["kind"] != "note" else 0, t["start"]))):
        text = machine.reading(t, main)
        if text is None:
            if not wanted(t):
                out.append((None, t["kind"]))
                continue
        elif t["kind"] != "note":
            main.append((f"#{n}", judge(t, text)))
        out.append((t | {"n": n}, text))
    return report, out


def company_name(text):
    """What stands above "(Exact name of registrant ...)" on the first page."""
    lines = [words(s) for s in text[:9000].split("\n")]
    for i, s in enumerate(lines):
        if re.search(r"exact name of", s, re.I):
            for above in lines[max(0, i - 6):i][::-1]:
                if len(above) > 2 and not re.search(r"commission|file n|10-k|^\W*$|\d{4}", above, re.I):
                    return above[:80]
    return None


def main():
    source, target = sys.argv[1:]
    reports = sorted((json.loads(s) for s in open(source)), key=lambda r: (r["shelf_order"], r["filed"], r["accession"], r["sequence"]))
    count, number, seen, out = collections.Counter(), 0, set(), []
    names = {}
    for r in reports:
        found = company_name(r["text"])
        if found:
            names.setdefault(r["cik"], []).append(found)
    with Pool(4) as pool:
        for r, found in pool.imap(tables, reports, chunksize=2):
            r.pop("text")
            ids = {}
            for t, text in found:
                if t is None:
                    count["left out", text] += 1
                    continue
                print_ = (r["cik"], tuple(e.value for s in t["lines"] for e in entries(s)))
                if print_ in seen:
                    count["the same again"] += 1
                    continue
                seen.add(print_)
                number += 1
                ids[t.pop("n")] = f"p{number}"
                if text:
                    lost = [s for s in text.splitlines() if (m := re.search(r"#(\d+)", s)) and int(m[1]) not in ids]
                    text = "\n".join(re.sub(r"#(\d+)", lambda m: ids[int(m[1])], s) for s in text.splitlines() if s not in lost)
                p = {"id": f"p{number}", "cik": str(r["cik"]),
                     "company": r.get("name") or collections.Counter(names.get(r["cik"], ["?"])).most_common(1)[0][0],
                     "form": r["form"], "filed": r["filed"], "accession": r["accession"], "sequence": r["sequence"], **t}
                if text:
                    p["gift"] = text
                count["gift" if text else "work", t["kind"]] += 1
                out.append(json.dumps(p, sort_keys=True, ensure_ascii=False))
    with open(target, "wb") as raw, gzip.GzipFile("", "wb", 9, raw, mtime=0) as f:
        f.write("\n".join(out).encode())
    for k, v in sorted(count.items(), key=str):
        print(k, v)
    print(len(reports), "reports")


if __name__ == "__main__":
    main()
