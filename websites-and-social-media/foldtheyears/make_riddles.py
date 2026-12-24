#!/usr/bin/env python3
"""Fetches the kept versions of the riddles from the Internet Archive and writes web/riddles.json.

    python3 make_riddles.py <folder for what was fetched>

Slow on purpose, about an hour from nothing: one request at a time. What lies in the folder is not asked for again.
Left out: versions the Archive saved empty or, for Facebook, in another language than English."""
import datetime, json, os, re, sys, time

import archive

RIDDLES = [
    {"name": "fb", "page": "facebook.com/", "years": (2012, 2020), "from": "20120101", "to": "20200531", "days": 14,
     "close": ("20190728", "20190816"), "start": "^Sign Up$", "before": 0, "count": 7, "least": 5,
     "ask": "Is the promise gone?", "words": "free and always will be", "after": ""},
    {"name": "oai", "page": "openai.com/policies/usage-policies", "years": (2023, 2024), "from": "20230325", "to": "20241231", "days": 5,
     "close": ("20240103", "20240120"), "start": "^Weapons development|develop or use weapons|Weapons development;", "before": 1, "count": 6, "least": 60,
     "ask": "Is “Military and warfare” off the forbidden list?", "words": "Military and warfare", "after": ""},
    {"name": "goog", "page": "abc.xyz/investor/other/google-code-of-conduct.html", "years": (2016, 2019), "from": "20160101", "to": "20191231", "days": 0,
     "close": ("0", "0"), "start": "^Preface$", "before": 1, "count": 5, "least": 60,
     "ask": "Is “Don’t be evil” gone from the first lines?", "words": "Don't be evil", "after": ""},
]


def day(stamp):
    return datetime.datetime.strptime(stamp[:8], "%Y%m%d")


def patient(ask, *what):
    for wait in (10, 60, None):
        try:
            return ask(*what)
        except archive.Trouble as e:
            print(*what, e, flush=True)
            if e.lost or wait is None:
                return None
            time.sleep(wait)


def excerpt(r, lines):
    """The few lines around the place, or None if this version does not show it."""
    at = next((i for i, x in enumerate(lines) if re.search(r["start"], x)), None)
    if at is None or len(lines) < r["least"]:
        return None
    first = max(0, at - r["before"])
    return [x if len(x) < 260 else x[:240].rsplit(" ", 1)[0] + " …" for x in lines[first:first + r["count"]]]


def riddle(r, folder):
    path = os.path.join(folder, r["name"] + ".json")
    kept = json.load(open(path)) if os.path.exists(path) else {}
    days = kept.setdefault("days", {})
    for year in range(r["years"][0], r["years"][1] + 1):
        if str(year) not in days:
            days[str(year)] = patient(archive.versions, r["page"], str(year), str(year)) or []
    stamps = [s for y in sorted(days) for s in days[y] if r["from"] <= s[:8] <= r["to"]]
    last, texts, versions = None, [], []
    for k, s in enumerate(stamps):
        if last and (day(s) - day(last)).days < r["days"] and not r["close"][0] <= s[:8] <= r["close"][1]:
            continue
        for t in stamps[k:k + 3]:  # if this one shows nothing, one of the next two days
            if t not in kept:
                got = patient(archive.page, r["page"], t)
                if got is None:
                    continue  # not remembered, so the next run asks again
                kept[t] = got[1] if got[0][:8] == t[:8] else []
                json.dump(kept, open(path, "w"))
            words = excerpt(r, kept[t])
            if words and (not versions or t > versions[-1][0]):
                if words not in texts:
                    texts.append(words)
                versions.append([t, texts.index(words)])
                break
        last = s
    return {k: r[k] for k in ("page", "ask", "words", "after")} | {"versions": versions, "texts": texts}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    os.makedirs(sys.argv[1], exist_ok=True)
    out = [riddle(r, sys.argv[1]) for r in RIDDLES]
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "riddles.json")
    with open(here, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    for r in out:
        print(r["page"], len(r["versions"]), "versions,", len(r["texts"]), "texts")
