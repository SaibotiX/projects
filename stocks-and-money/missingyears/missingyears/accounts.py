"""Judges a reading: the short text in which a miner says how a typed statement is built.

Nothing in a reading is run or believed. Every number is taken from the original line, every sum is
added again here, and every line with an amount has to be used or openly set aside.
"""

import re

from .reading import entries, is_amount_line, label_of, words
from .statements import HEADING

SHARE = re.compile(r"\bper\b.{0,60}\b(share|unit)|\bshares?\b|\bunits\b|\boptions?\b|\bgrants?\b|\b(basic|diluted|primary)\b", re.I)
UNITS = {"dollars": (0, None), "unsaid": (0, None), "other": (0, None),
         "thousands": (3, re.compile(r"thousand|\b000'?s\b|\(\$?000\)|000 omitted", re.I)),
         "millions": (6, re.compile(r"million", re.I))}
SAYS_UNIT = re.compile(r"\(.{0,40}\b(thousands|millions)\b|\bin (thousands|millions)\b|\(\$?000'?s?\b|000 omitted", re.I)
MEASURE = re.compile(r"%|\b(percent\w*|shares?|options?|units?|warrants?|rights|barrels?|bbls?|m?mbbls?|[mbt]?cfe?|m?mcfe?|"
                     r"[bmt]*btue?\w*|therms?|acres?|acreage|wells?|tons?|tonnes?|pounds?|lbs|ounces?|gallons?|liters?|miles?|"
                     r"feet|foot|metres|meters|inches|hours?|days?|months?|years?|megawatts?|[mkg]wh?|employees?|people|"
                     r"stores?|restaurants?|shops?|theat\w+|hotels?|rooms?|screens?|locations?|customers?|subscribers?|"
                     r"members?|homes?|lines?|seats?|passengers?|aircraft|planes?|vehicles?|cars?|trucks?|ships?|loans?|"
                     r"copies|visitors|yen|euros?|pounds sterling|francs?|marks?|pesos?|cents)\b", re.I)
NET = re.compile(r"\bnet\b.{0,60}\b(income|loss|earnings|profit)|\b(income|loss|earnings|profit)\b.{0,40}\bnet\b|"
                 r"\bprofit for\b", re.I)
END = re.compile(r"\bend(ing)?\b|\bclose\b", re.I)
MAX_TEXT, MAX_OTHER = 20_000, 3
MAIN = {"balance": "balance A = B   (line of total assets, line of total liabilities and equity)",
        "income": "net N   (line of the net income or loss)",
        "cash": "end N   (line of the cash at the end of the year)",
        "note": "title N or N-M   (line or lines with the title of the table)"}


class Refused(Exception):
    """A reading, block or request is not accepted; the text says why, for whoever sent it."""


class Row:
    """One line of the statement: "values" has one number for each column, in units of 10**-places
    of the printed unit."""

    def __init__(self, line, label, values):
        self.line, self.label, self.values = line, label, values
        self.parts = []


class Accounts:
    """A reading that was found right."""

    def __init__(self, kind, unit, places, columns, rows, main, misprint, facts, asides, across, ties, unit_words, unused):
        self.kind, self.unit, self.places, self.columns = kind, unit, places, columns
        self.rows, self.main, self.misprint, self.facts = rows, main, misprint, facts
        self.asides = asides        # {line: reason} of the lines that are in no sum
        self.unit_words = unit_words    # the printed unit if it is not money, such as "barrels"
        self.unused = unused        # how many printed amounts of the used lines are in no column
        self.across = across        # [(column, [(sign, column)])]: columns that are sums of others
        self.ties = ties            # claims for the ledger: [(line, column or None, piece, its line, year)]

    @property
    def others_aside(self):
        return sum(why == "other" for why in self.asides.values())



def numbers(text, lines, what):
    """"3 5-7" as [3, 5, 6, 7]."""
    out = []
    for part in text.replace(",", " ").split():
        m = re.fullmatch(r"(\d{1,4})(?:-(\d{1,4}))?", part)
        if not m:
            raise Refused(f"{what}: {part!r} is not a line number")
        a, b = int(m[1]), int(m[2] or m[1])
        if not 1 <= a <= b <= len(lines):
            raise Refused(f"{what}: there is no line {part}")
        out += range(a, b + 1)
    return out


def slip(a, b):
    """True if one typing slip lies between two printed numbers: a digit wrong, missing or too
    many, two neighbours swapped, or a sign or brackets lost."""
    if a == -b:
        return True
    if (a < 0) != (b < 0) and a and b:
        return False
    s, t = str(abs(a)), str(abs(b))
    if len(s) == len(t):
        d = [i for i in range(len(s)) if s[i] != t[i]]
        return len(d) == 1 or len(d) == 2 and d[1] == d[0] + 1 and s[d[0]] == t[d[1]] and s[d[1]] == t[d[0]]
    if abs(len(s) - len(t)) != 1:
        return False
    longer, shorter = (s, t) if len(s) > len(t) else (t, s)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


def allowed(n):
    """How far a sum of n rounded numbers may be from the printed total."""
    return 1 + n // 6


def parse(text):
    """The statements of a reading as (word, rest) and sums as ("=", (sign, line, [(sign, line)]))."""
    if len(text) > MAX_TEXT:
        raise Refused(f"a reading has at most {MAX_TEXT} characters")
    out = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if "#" in s:
            raise Refused("a reading holds no comments: every word in it is checked against the original")
        m = re.fullmatch(r"(-?)\s*(\d{1,4})\s*=\s*([-+]?\s*\d{1,4}(?:\s*[-+]\s*\d{1,4})*)", s)
        if m:
            parts = [(-1 if a == "-" else 1, int(b)) for a, b in re.findall(r"([-+]?)\s*(\d+)", m[3])]
            out.append(("=", (-1 if m[1] else 1, int(m[2]), parts)))
            continue
        word, _, rest = s.partition(" ")
        if word not in ("unit", "columns", "take", "label", "skip", "misprint", "balance", "net", "end", "title",
                        "heading", "col", "tie", "use"):
            raise Refused(f"cannot read this line: {s[:80]!r}")
        out.append((word, rest.strip()))
    return out


def one(said, word, kind):
    found = [r for w, r in said if w == word]
    if len(found) != 1:
        raise Refused(f"say once: {MAIN[kind] if word in ('balance', 'net', 'end', 'title') else word}")
    return found[0]


def read_unit(said, lines, kind):
    """(unit, printed words of a unit that is not money)"""
    rest = one(said, "unit", kind)
    m = re.fullmatch(r'other\s+"([^"]{1,60})"\s*@\s*(\d{1,4})(?:-(\d{1,4}))?', rest)
    if m and kind == "note":
        printed_words(m[1], lines, int(m[2]), int(m[3] or m[2]), "unit")
        if not MEASURE.search(m[1]):
            raise Refused(f"unit: {m[1]!r} is no measure this program knows. If the amounts are no money and no such "
                          "word is printed, say: unit unsaid")
        return "other", m[1].strip()
    m = re.fullmatch(r"(dollars|thousands|millions|unsaid)(?:\s*@\s*(\d{1,4})(?:-(\d{1,4}))?)?", rest)
    if not m:
        raise Refused("unit is one of: unit dollars | unit thousands @LINE | unit millions @LINE | unit unsaid"
                      + (' | unit other "barrels" @LINE' if kind == "note" else ""))
    printed = [(i, s) for i, s in enumerate(lines, 1) if SAYS_UNIT.search(s) and not is_amount_line(s)]
    if m[1] in ("dollars", "unsaid"):
        if printed:
            raise Refused(f"unit: line {printed[0][0]} says another unit: {words(printed[0][1])[:80]!r}")
    elif not m[2] or int(m[2]) not in range(1, len(lines) + 1) or not UNITS[m[1]][1].search(
            " ".join(lines[int(m[2]) - 1:min(int(m[3] or m[2]), int(m[2]) + 5)])):
        raise Refused(f"unit: name the line on which {m[1]!r} is printed, as in: unit {m[1]} @5")
    return m[1], ""


def printed_words(text, lines, a, b, what):
    """Checks that every word stands on one of the lines a to b; [(line, place)] of each word."""
    if not 1 <= a <= b <= len(lines) or b - a > 12:
        raise Refused(f"{what}: there are no lines @{a}-{b} near each other")
    out = []
    for word in re.findall(r"[^\W_]+", text.lower()):
        at = [(n, x.start() + len(word) / 2) for n in range(a, b + 1)
              for x in re.finditer(rf"(?<![^\W_]){re.escape(word)}(?![^\W_])", lines[n - 1].lower())]
        if not at:
            raise Refused(f"{what}: {word!r} is not printed on the lines @{a}-{b}")
        out.append(at)
    if not out:
        raise Refused(f"{what}: {text!r} has no words")
    return out


COLUMN = re.compile(r'\s*(?:((?:19|20)\d\d)(p?))?\s*(?:"([^"]{1,60})")?\s*@(\d{1,4})(?:-(\d{1,4}))?')


def read_columns(said, lines, kind):
    """[(year or None, is it a part of a year, printed heading)] and the lines each was read on."""
    rest, out, where, at = one(said, "columns", kind), [], [], 0
    while at < len(rest):
        m = COLUMN.match(rest, at)
        if not m or not (m[1] or m[3]) or kind != "note" and (m[3] or not m[1]):
            raise Refused("columns: write for each column from left to right its year and the line on which that is "
                          "printed, as in: columns 1996@7 1995@7" + (
                              '. In a note also its printed heading in quotes, alone or after the year, with one @ for '
                              'both, as in: columns 1996 "North America"@5-7 1996 "Europe"@5-7' if kind == "note" else ""))
        out.append((int(m[1]) if m[1] else None, bool(m[2]), (m[3] or "").strip()))
        where.append((int(m[4]), int(m[5] or m[4])))
        if not 1 <= where[-1][0] <= where[-1][1] <= len(lines) or where[-1][1] - where[-1][0] > 12:
            raise Refused(f"columns: there are no lines @{m[4]}{'-' + m[5] if m[5] else ''} near each other")
        at = m.end()
    if not 1 <= len(out) <= (12 if kind == "note" else 6):
        raise Refused("columns: one to six columns, in a note up to twelve")
    if kind == "note" and len(set(out)) != len(out):
        raise Refused("columns: two columns have the same name; add the printed heading that tells them apart, with "
                      'one @ for year and heading: 1996 "Europe"@5-7')
    whole = [c[0] for c in out if not c[1]]
    if kind != "note" and len(set(whole)) != len(whole):
        raise Refused("columns: two columns have the same year; mark a part of a year with p, as in 1995p@7")
    return out, where


def years_on(line):
    """[(year, place of its middle)] of all years printed on a line; '96 and 12/31/96 count too."""
    full = [(int(m[0]), m.start() + 2) for m in re.finditer(r"(?<!\d)(?:19|20)\d\d(?!\d)", line)]
    return full or [((1900 if int(m[1]) > 50 else 2000) + int(m[1]), m.start(1) + 1)
                    for m in re.finditer(r"(?:'|/|-)(\d\d)(?!\d)", line)]


def can_head(line, barred, count):
    """False for a sentence, and in a table with bars for a line outside it: neither names columns."""
    w = words(line)
    return not (w.endswith(".") or len(w) > 130) or "|" in line if not barred or count == 1 and len(line) < 160 else "|" in line


def headings_fit(columns, where, values, used, lines):
    """Checks that years and headings stand above the amounts for which they are claimed."""
    barred = "|" in lines[min(used) - 1]
    for a, b in set(where):
        if not all(can_head(lines[n - 1], barred, len(columns)) for n in range(a, b + 1) if lines[n - 1].strip()):
            raise Refused(f"columns: line {a}{f'-{b}' if b > a else ''} is a sentence or stands outside the table; name the "
                          "line on which the headings of the columns are printed")
    middle = []
    for c in range(len(columns)):
        places = sorted((e.start + e.end) / 2 for n in used if (e := values[n][c]))
        middle.append(places[len(places) // 2] if places else None)
    for a, b in set(where):
        mine = [c for c in range(len(columns)) if where[c] == (a, b) and columns[c][0]]
        if not mine:
            continue
        for n in range(a, b + 1):
            printed = years_on(lines[n - 1])
            if [y for y, _ in printed] == [columns[c][0] for c in mine]:
                break       # as many years as columns, in the same order
            if printed and "|" not in lines[n - 1] and all(
                    middle[c] is not None and min(printed, key=lambda p: abs(p[1] - middle[c]))[0] == columns[c][0]
                    for c in mine):
                break       # each year is the nearest one above its column
            order = iter(y for y, _ in printed)
            if "|" in lines[n - 1] and all(columns[c][0] in {y for y, _ in printed} for c in mine) and \
                    all(y in order for y in dict.fromkeys(columns[c][0] for c in mine)):
                break       # in a table with bars only the order can be compared
        else:
            raise Refused("columns: the years do not stand above the amounts in this order on "
                          f"line {a}{f'-{b}' if b > a else ''}: " + " ".join(str(columns[c][0]) for c in mine))
    before = -1.0
    for c, (_, _, heading) in enumerate(columns):
        if not heading:
            continue
        found = printed_words(heading, lines, *where[c], "columns")
        bars = any("|" in lines[n - 1] for n in range(where[c][0], where[c][1] + 1))
        if bars or middle[c] is None:
            continue
        nearest = [min((abs(x - middle[c]), x) for _, x in at)[1] for at in found]
        place = sum(nearest) / len(nearest)
        others = [abs(place - m) for i, m in enumerate(middle) if m is not None and columns[i][2] != heading]
        if others and min(others) < abs(place - middle[c]) and place <= before:
            raise Refused(f"columns: {heading!r} does not stand above column {c + 1}")
        if others and sorted(others)[0] + 12 < abs(place - middle[c]):
            raise Refused(f"columns: {heading!r} stands above another column than {c + 1}")
        before = place


def read_across(said, rows, k, in_rows):
    """Columns that are the sum of other columns, true in every line that has all of them."""
    out = []
    for word, rest in said:
        if word == "col":
            m = re.fullmatch(r"(\d{1,2})\s*=\s*([-+]?\s*\d{1,2}(?:\s*[-+]\s*\d{1,2})+)", rest)
            parts = [(-1 if a == "-" else 1, int(b)) for a, b in re.findall(r"([-+]?)\s*(\d+)", m[2])] if m else []
            named = [int(m[1])] + [c for _, c in parts] if m else []
            if not m or len(set(named)) != len(named) or not all(1 <= c <= k for c in named):
                raise Refused(f"col {rest[:40]}: write col 4 = 1 + 2 + 3, with columns counted from the left")
            if any(int(m[1]) == c for c, _ in out):
                raise Refused(f"col {m[1]} is explained twice")
            for r in rows.values():
                v = [r.values[c - 1] for c in named]
                if v[0] is not None and any(x is not None for x in v[1:]):
                    got = sum(s * (x or 0) for (s, _), x in zip(parts, v[1:]))
                    if abs(got - v[0]) > allowed(len(parts)):
                        raise Refused(f"col {m[1]}: on line {r.line} the columns make {got}, printed is {v[0]}")
            out.append((int(m[1]), parts))
    for n in in_rows:
        if not any(rows[n].values[c - 1] is not None and any(rows[n].values[p - 1] for _, p in parts) for c, parts in out):
            raise Refused(f"use {n}: no sum of columns can be tested on this line")
    return out


def read_ties(said, rows, k):
    out = []
    for word, rest in said:
        if word == "tie":
            m = re.fullmatch(r"(\d{1,4})(?:\s+col\s+(\d{1,2}))?\s*=\s*(p\d+)\s+(\d{1,4})(?:\s+((?:19|20)\d\d))?", rest)
            if not m or int(m[1]) not in rows or bool(m[2]) != bool(m[5]) or m[2] and not 1 <= int(m[2]) <= k:
                raise Refused(f"tie {rest[:50]}: write tie LINE = PIECE ITS-LINE if your columns are years, as in tie 14 = p96 26, "
                              "or tie LINE col COLUMN = PIECE ITS-LINE YEAR, as in tie 14 col 4 = p96 26 1996")
            out.append((int(m[1]), int(m[2]) - 1 if m[2] else None, m[3], int(m[4]), int(m[5]) if m[5] else None))
    if len(out) > 6:
        raise Refused("at most 6 ties")
    if len({(t[2], t[3], t[4]) for t in out}) != len(out):
        raise Refused("tie: the same line is tied twice")
    return out


def read_values(said, lines, k):
    """{line: ([value or None for each column], places)} for every line with amounts."""
    takes = {}
    for word, rest in said:
        if word == "take":
            m = re.fullmatch(r"(\d{1,4})\s*=\s*((?:\d+|-)(?:\s+(?:\d+|-))*)", rest)
            if not m or len(m[2].split()) != k:
                raise Refused(f"take {rest[:40]}: write take LINE = and for each of the {k} columns which "
                              "amount of the line it is, counted from the left, or - for nothing printed")
            takes[int(m[1])] = m[2].split()
    out = {}
    for n, line in enumerate(lines, 1):
        found = entries(line)
        if n in takes:
            chosen = [None if t == "-" else int(t) for t in takes[n]]
            if any(c is not None and not 1 <= c <= len(found) for c in chosen):
                raise Refused(f"take {n}: this line has {len(found)} amounts")
            real = [c for c in chosen if c is not None]
            if not real or real != sorted(set(real)):
                raise Refused(f"take {n}: the amounts have to be in their printed order")
            out[n] = [None if c is None else found[c - 1] for c in chosen]
        elif is_amount_line(line):
            out[n] = found[-k:] if len(found) >= k else None
    for n in takes:
        if n not in out:
            raise Refused(f"take {n}: there is no such line")
    return out


def judge(piece, text):
    """Checks a reading of a piece and returns the accounts, or raises Refused with the reason."""
    kind, lines = piece["kind"], piece["lines"]
    said = parse(text)
    unit, unit_words = read_unit(said, lines, kind)
    columns, where = read_columns(said, lines, kind)
    k = len(columns)
    values = read_values(said, lines, k)
    sums = [r for w, r in said if w == "="]
    in_rows = {n for w, r in said if w == "use" for n in numbers(r, lines, "use")}
    if not sums and not (in_rows and any(w == "col" for w, _ in said)):
        raise Refused("there is no sum, such as: 12 = 3 + 4 + 5")
    if in_rows and (kind != "note" or not any(w == "col" for w, _ in said)):
        raise Refused("use: only in a table of the notes in which a column is the sum of others (col)")
    in_rows = {n for n in in_rows if n in values}
    used = {n for _, total, parts in sums for n in [total] + [p for _, p in parts]} | in_rows
    for n in sorted(used):
        if n not in values:
            found = entries(lines[n - 1])
            if not found:
                raise Refused(f"line {n} has no amount")
            values[n] = found[-k:] if len(found) >= k else None
        if values[n] is None:
            raise Refused(f"line {n} has fewer than {k} amounts: say which column each belongs to, as in: "
                          f"take {n} = " + " ".join(["1"] + ["-"] * (k - 1)))
    places = max(e.places for n in used for e in values[n] if e)
    rows = {n: Row(n, "", [None if e is None else e.value * 10 ** (places - e.places) for e in values[n]])
            for n in used}
    headings_fit(columns, where, values, used, lines)
    # Where a total prints nothing in a column, there is nothing to compare; but only if no amount
    # of the line was passed over.
    silent = {n for n in used if len(entries(lines[n - 1])) == sum(e is not None for e in values[n])}
    misprint = fix_misprint(said, rows, k)
    check_sums(sums, rows, kind, k, misprint, silent)
    main = read_main(said, rows, kind, lines)
    if kind != "note":
        connected(sums, main, used)
    across = read_across(said, rows, k, in_rows)
    asides = read_asides(said, lines, values, used, piece)
    labels, fronts = {}, {}
    for word, rest in said:
        if word == "label":
            m = re.fullmatch(r'(\d{1,4})\s*=\s*(?:"([^"]{1,60})"\s*@\s*(\d{1,4})\s+)?([\d\s,-]+)', rest)
            if not m:
                raise Refused(f'label {rest[:40]}: write label LINE = LINES, as in: label 9 = 7-9, or with printed '
                              'words of a line above in front: label 9 = "1996"@4 7-9')
            if m[2]:
                printed_words(m[2], lines, int(m[3]), int(m[3]), "label")
                fronts[int(m[1])] = m[2].strip() + ": "
            labels[int(m[1])] = numbers(m[4], lines, "label")
            if any(is_amount_line(lines[i - 1]) and i != int(m[1]) or abs(i - int(m[1])) > 60
                   for i in labels[int(m[1])]):
                raise Refused(f"label {m[1]}: use only this line and lines near it that have no amounts at their end")
    for n, row in rows.items():
        row.label = (" ".join(words(lines[i - 1]) for i in labels[n]).strip()[:300] if n in labels
                     else label_of(lines, n))
        if not is_amount_line(lines[n - 1]):        # amounts close behind the words
            row.label = words(lines[n - 1][:entries(lines[n - 1])[-k:][0].start])
        row.label = fronts.get(n, "") + row.label
    if kind == "income" and (not NET.search(rows[main[0]].label) or re.search(r"\bbefore\b", rows[main[0]].label, re.I)):
        raise Refused(f"net {main[0]}: that line does not say net income, loss or earnings: {rows[main[0]].label[:80]!r}")
    if kind == "cash" and not END.search(rows[main[0]].label):
        raise Refused(f"end {main[0]}: that line does not speak of the end of the year: {rows[main[0]].label[:80]!r}")
    for sign, total, parts in sums:
        rows[total].parts = parts
        if sign < 0:
            rows[total].values = [None if v is None else -v for v in rows[total].values]
    ordered = [rows[n] for n in sorted(rows)]
    return Accounts(kind, unit, places, columns, ordered, main, misprint,
                    facts_of(kind, unit, places, columns, ordered, rows, main), asides,
                    across, read_ties(said, rows, k), unit_words,
                    sum(len(entries(lines[n - 1])) - sum(e is not None for e in values[n]) for n in used))


def fix_misprint(said, rows, k):
    found = [r for w, r in said if w == "misprint"]
    if not found:
        return None
    if len(found) > 1:
        raise Refused("at most one misprint can be claimed in a statement")
    m = re.fullmatch(r"(\d{1,4})\s+col\s+(\d)\s*=\s*(-?[\d,]+(?:\.\d+)?)", found[0])
    if not m or int(m[1]) not in rows or not 1 <= int(m[2]) <= k:
        raise Refused("misprint: write misprint LINE col COLUMN = RIGHT NUMBER, as in: misprint 17 col 2 = 1,243")
    if k < 2:
        raise Refused("misprint: only where another column shows that the sums are understood")
    row, c = rows[int(m[1])], int(m[2]) - 1
    right = int(m[3].replace(",", "").replace(".", ""))
    if row.values[c] is None or right == row.values[c] or not slip(row.values[c], right):
        raise Refused("misprint: the right number must differ by one slip of typing: one digit wrong, missing "
                      "or too many, two neighbouring digits swapped, or the sign")
    printed, row.values[c] = row.values[c], right
    return {"line": int(m[1]), "column": c, "printed": printed, "right": right}


def check_sums(sums, rows, kind, k, misprint, silent):
    totals, uses = set(), {}
    for sign, total, parts in sums:
        if total in totals:
            raise Refused(f"line {total} is explained twice")
        totals.add(total)
        inside = [p for _, p in parts]
        if len(set(inside)) != len(inside) or total in inside:
            raise Refused(f"line {total}: a line stands twice in one sum")
        for p in inside:
            uses[p] = uses.get(p, 0) + 1
            if uses[p] > (2 if kind in ("income", "note") else 1):
                raise Refused(f"line {p} is counted in more than one sum")
        exact = misprint and misprint["line"] in inside + [total]
        for c in range(k):
            if rows[total].values[c] is None and total in silent and kind == "note":
                continue
            want = sign * (rows[total].values[c] or 0)
            got = sum(s * (rows[p].values[c] or 0) for s, p in parts)
            if abs(want - got) > (0 if exact and c == misprint["column"] or len(parts) == 1 else allowed(len(parts))):
                raise Refused(f"line {total}, column {c + 1}: the parts make {got}, printed is {want}, "
                              f"which is {got - want:+} away")
    if misprint and not any(misprint["line"] in [t] + [p for _, p in parts] for _, t, parts in sums if len(parts) > 1):
        raise Refused("misprint: the line is in no sum")
    below = {t: [p for _, p in parts] for _, t, parts in sums}
    state = {}

    def walk(n):
        if state.get(n) == 1:
            raise Refused(f"line {n} is explained by itself")
        if n in below and n not in state:
            state[n] = 1
            for p in below[n]:
                walk(p)
        state[n] = 2
    for t in below:
        walk(t)


def read_main(said, rows, kind, lines):
    word = {"balance": "balance", "income": "net", "cash": "end", "note": "title"}[kind]
    rest = one(said, word, kind)
    if kind == "note":
        if rest == "-":
            return []
        named = numbers(rest, lines, "title")
        if not 1 <= len(named) <= 4 or any(is_amount_line(lines[n - 1]) for n in named) or \
                len(" ".join(words(lines[n - 1]) for n in named)) < 4:
            raise Refused("title: name the line with the printed title of the table (title 4, or title 4-5), or write "
                          "title - if there is none")
        return named
    main = [int(n) for n in re.findall(r"\d{1,4}", rest)]
    if len(main) != (2 if kind == "balance" else 1) or any(n not in rows for n in main) or len(set(main)) != len(main):
        raise Refused(f"write {MAIN[kind]}, with lines that are in your sums")
    if kind == "balance":
        a, b = (rows[n].values for n in main)
        if a != b:
            raise Refused(f"balance: line {main[0]} and line {main[1]} are not equal")
        if not any(a):
            raise Refused("balance: the totals are zero")
    return main


def connected(sums, main, used):
    """All lines hang together, so that no part of the statement stands beside the others unproved."""
    near = {n: set() for n in used}
    for _, t, parts in sums:
        for _, p in parts:
            near[t].add(p)
            near[p].add(t)
    if len(main) == 2:
        near[main[0]].add(main[1])
        near[main[1]].add(main[0])
    seen, todo = set(), [main[0]]
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += near[n]
    if seen != used:
        raise Refused(f"these lines are not connected with line {main[0]} by any sum: "
                      + " ".join(map(str, sorted(used - seen)[:20])))
    totals = {t for _, t, _ in sums}
    if not set(main) <= totals:
        raise Refused(f"line {sorted(set(main) - totals)[0]} must be the result of a sum")


def read_asides(said, lines, values, used, piece):
    kind, heading, out = piece["kind"], piece["heading"], {}
    for word, rest in said:
        if word == "heading":
            if kind == "note" or not rest.isdigit() or not 1 <= int(rest) <= min(used) or \
                    not HEADING[kind].search(lines[int(rest) - 1]):
                raise Refused("heading: name the line above the statement on which its title is printed")
            heading = max(heading, int(rest))
        if word == "skip":
            m = re.fullmatch(r"([\d\s,-]+?)\s+(share|repeat|outside|other)", rest)
            if not m:
                raise Refused(f"skip {rest[:40]}: write skip LINES REASON, the reason being share, repeat, outside or other")
            for n in numbers(m[1], lines, "skip"):
                if n in values and n not in used:
                    out[n] = m[2]
    left = [n for n in values if n not in used and n not in out]
    if left:
        raise Refused("these lines have amounts and are neither in a sum nor skipped: " + " ".join(map(str, left[:40])))
    for n, why in out.items():
        found = entries(lines[n - 1])
        if why == "share" and not any(e.places for e in found) and \
                not SHARE.search(" ".join(words(s) for s in lines[max(0, n - 6):n])):
            raise Refused(f"skip {n} share: neither the line nor those above it speak of shares or units")
        if why == "repeat" and not any(same(found, values[u]) for u in used):
            raise Refused(f"skip {n} repeat: no line in your sums has the same amounts")
        if why == "outside" and (min(used) if kind == "note" else heading) < n < max(used):
            raise Refused(f"skip {n} outside: the line stands inside the statement. If its title is printed further "
                          "down than line " + str(heading) + ", name that line: heading LINE")
    other = [n for n, why in out.items() if why == "other"]
    most = max(MAX_OTHER, len(used) // 3) if kind == "note" else MAX_OTHER
    if len(other) > most:
        raise Refused(f"at most {most} lines can be skipped as other here")
    return out


def same(found, chosen):
    """True if the last amounts of one line are those of another."""
    return len(found) >= len(chosen) and all(e.value == (c.value if c else 0)
                                             for e, c in zip(found[-len(chosen):], chosen))


def revenue_of(ordered):
    """The line of all sales or revenues: a total if there is one, else the first that says so."""
    named = [r for r in ordered if re.match(r"(total |net |operating |gross )*(revenues?|sales)\b", r.label, re.I)
             and not re.search(r"cost|expense|tax", r.label, re.I)]
    totals = [r for r in named if re.match(r"total|net (sales|revenues?)", r.label, re.I)]
    return (totals or named or [None])[0]


def facts_of(kind, unit, places, columns, ordered, rows, main):
    """What this statement says that another one says too: {(what, year): (value, step)} in dollars
    times 10**places; the step is how coarsely it was rounded."""
    scale = UNITS[unit][0]
    out = {}
    if kind == "note" or unit == "unsaid":
        return out

    def put(what, row):
        for (year, part, _), v in zip(columns, row.values):
            if v is not None and not part and v:
                out[(what, year)] = (v * 10 ** scale / 10 ** places, 10 ** scale / 10 ** places)
    if kind == "balance":
        put("assets", rows[main[0]])
        for r in ordered:
            if re.match(r"(total )?cash\b", r.label, re.I) and not re.search(r"surrender|restricted|dividend", r.label, re.I):
                put("cash", r)
                break
    elif kind == "income":
        put("net", rows[main[0]])
        sales = revenue_of(ordered)
        if sales:
            put("sales", sales)
    else:
        put("cash", rows[main[0]])
        for r in ordered:
            if NET.search(r.label) and not r.parts:
                put("net", r)
                break
    return out


def agree(a, b):
    return abs(a[0] - b[0]) <= max(a[1], b[1])


def tied(note, row, main, other, column=None, year=None):
    """For how many years a line of a note says the same as a line of a main statement; 0 if they
    differ in any. Signs do not matter: a cost may be printed as a cost or taken away."""
    if note.unit == "other":
        return 0
    known = {c[0]: v for c, v in zip(main.columns, other.values) if not c[1] and v}
    if column is not None:
        pairs = [(row.values[column], known.get(year))]
        if note.columns[column][0] not in (None, year):
            return 0
    else:
        pairs = [(v, known[c[0]]) for c, v in zip(note.columns, row.values) if c[0] in known and not c[1]]
    count = 0
    for v, w in pairs:
        if not v or not w:
            return 0
        m = 10.0 ** UNITS[main.unit][0] / 10 ** main.places
        n = m / 10 ** (note.places - main.places) if note.unit == "unsaid" else 10.0 ** UNITS[note.unit][0] / 10 ** note.places
        if abs(abs(v) * n - abs(w) * m) > max(m, n) * 1.01:
            return 0
        count += 1
    return count if any(abs(v or 0) >= 10 for v, _ in pairs) else 0
