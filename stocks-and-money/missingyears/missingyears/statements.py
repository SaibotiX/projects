"""Finds the tables in the text of a yearly report: the three main statements, and all others.

Balance sheet, income statement and cash flow statement are found by their headings and closing
lines, the tables of the notes by runs of lines with amounts. What is not found is not on the list.
"""

import re

from .reading import entries, is_amount_line, label_of, words

KINDS = ("balance", "income", "cash")
SHORTEST_NOTE, LONGEST_NOTE, WIDEST_GAP, ABOVE_NOTE = 5, 120, 7, 14
HEADING = {
    "balance": re.compile(r"\b(balance sheets?|statements? of (consolidated )?(financial (condition|position)|condition))\b", re.I),
    "income": re.compile(r"\b(statements? of (consolidated )?(\w+ (and|&) )?(net )?(operations|income|earnings|loss|losses)\b|(income|earnings) statements?\b)", re.I),
    "cash": re.compile(r"\bstatements? of (consolidated )?cash ?flows?\b", re.I),
}
OTHER_HEADING = re.compile(r"\bstatements? of (consolidated )?(changes in )?(stock|share|partner|member|owner|common)[\w']* ?\w*|"
                           r"\bnotes to (the )?(consolidated |combined )?financial|\bauditor'?s'? report|"
                           r"report of independent|accompanying notes|see notes to", re.I)
LAST = {
    "balance": re.compile(r"\bliabilities\b.{0,90}(equity|deficit|deficiency|capital|investment|interest|owner)|"
                          r"^(total )?liabilities,? and\b", re.I),
    "income": re.compile(r"\b(net|comprehensive)\b.{0,40}\b(income|loss|earnings)|\bper\b.{0,40}\b(share|unit)|shares|outstanding|diluted|basic", re.I),
    "cash": re.compile(r"\b(end|close|ending)\b", re.I),
}
MUST = {
    "balance": [re.compile(r"\bassets\b", re.I), re.compile(r"\bliabilit", re.I),
                re.compile(r"equity|deficit|deficiency|capital", re.I)],
    "income": [re.compile(r"\bnet\b.{0,30}(income|loss|earnings)", re.I), re.compile(r"revenue|sales|income|fees", re.I)],
    "cash": [re.compile(r"operating", re.I), re.compile(r"investing", re.I), re.compile(r"financing", re.I),
             re.compile(r"cash", re.I)],
}
LONGEST = {"balance": 170, "income": 120, "cash": 190}
NOT_MAIN = re.compile(r"parent|effect|average|analysis|summary|see |off-balance|condensed|pro ?forma|unaudited|selected|schedule|continued|page|index|item ", re.I)


def is_title(text):
    """True for a line set as a heading: every longer word begins with a capital."""
    return not text.endswith((".", ",", ";")) and all(
        w[0].isupper() or not w[0].isalpha() or w in ("of", "and", "the", "for", "in", "to", "at", "ended")
        for w in text.split())


def last_line(area, kind):
    """(number of the line that ends the statement, how many lines with amounts there are)."""
    seen, last, before = 0, None, []
    for j, line in enumerate(area[1:], 1):
        if is_amount_line(line):
            seen += 1
            values = [e.value for e in entries(line)]
            if seen >= 6:
                label = label_of(area, j + 1)
                if kind == "balance":
                    # The balance sheet ends where the total of the assets is printed again.
                    if any(values) and values in before[:-1] and not re.search(r"\bassets\b", label, re.I):
                        return j, seen
                elif LAST[kind].search(label):
                    last = j
                    if kind == "cash" and seen >= 8:
                        return j, seen
            before.append(values)
        elif seen >= 8 and len(line) < 200 and (
                last and j - last > 8 or OTHER_HEADING.search(line) and (last or kind == "income") or
                any(HEADING[k].search(line) and is_title(words(line)) for k in KINDS if k != kind)):
            break
    return last, seen


def find(lines, kind):
    """Line numbers, from 0, of the first good statement of this kind: (first, heading, last)."""
    for i, line in enumerate(lines):
        if len(line) > 400 or not ("statement" in line.lower() or "balance sheet" in line.lower()):
            continue
        if len(line) > 160 and "|" not in line or not HEADING[kind].search(line):
            continue
        w = words(line)
        if len(w) > 110 or is_amount_line(line) or NOT_MAIN.search(w) or not is_title(w):
            continue
        area = lines[i:i + LONGEST[kind]]
        last, seen = last_line(area, kind)
        if last is None or not any(is_amount_line(l) for l in area[1:30]):
            continue        # a table of contents, or the words of an auditor
        body = "\n".join(area[:last + 1])
        if seen >= 8 and all(p.search(body) for p in MUST[kind]):
            return max(0, i - 3), i, min(len(lines) - 1, i + last + (14 if kind == "income" else 6))
    return None


def find_notes(lines, taken):
    """(first, last) of every run of lines with amounts outside the main statements."""
    out, run = [], []
    for i, line in enumerate(lines + ["<PAGE>"]):
        inside = any(a <= i <= b for a, b in taken)
        if not inside and is_amount_line(line):
            if run and i - run[-1] > WIDEST_GAP:
                out.append(run)
                run = []
            run.append(i)
        if run and (inside or re.search(r"</TABLE>|<PAGE>", line, re.I)):
            out.append(run)
            run = []
    return [(r[0], r[-1]) for r in out if len(r) >= SHORTEST_NOTE and r[-1] - r[0] < LONGEST_NOTE]


def find_all(text):
    """The tables of a report, in order: [{"kind", "start": number of its first line in the text,
    "heading": number of the heading in "lines", "lines"}], numbers from 1."""
    lines = [s.rstrip().expandtabs(8) for s in text.split("\n")]
    out, taken = [], []
    for kind in KINDS:
        at = find(lines, kind)
        if at:
            first, heading, last = at
            taken.append((heading, last))
            out.append({"kind": kind, "start": first + 1, "heading": heading - first + 1,
                        "lines": lines[first:last + 1]})
    before = 0
    for first, last in find_notes(lines, taken):
        top = max(before, first - ABOVE_NOTE, *(b + 1 for a, b in taken if b < first), 0)
        out.append({"kind": "note", "start": top + 1, "heading": 1, "lines": lines[top:last + 3]})
        before = last + 1
    return sorted(out, key=lambda t: t["start"])
