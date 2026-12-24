"""Reads the lines of a typed statement: which numbers stand at their end, and what words before.

The site, whoever checks the ledger, and the plain machine whose failures make the list all read
with this file. A change here changes what old blocks mean: begin a new ledger then.
"""

import re

NUMBER = re.compile(r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
                    r"|(?P<none>(?<![\w-])(?:-{1,3}|_{1,3}|[–—]{1,2})(?![\w$(.-]))|(?P<nil>\bnil\b)", re.I)
RULE = re.compile(r"[\s|$:]*[-=_—*+][-=_—*+\s|$:]{2,}")
TAGS = re.compile(r"</?[A-Za-z][^<>]{0,80}>")
BETWEEN = re.compile(r"[\s$|()%*]*")
FOOTNOTE = re.compile(r"\(\d\)")
MARK = re.compile(r"(?<=[\d)])\s?\([A-Za-z]{1,2}\)")     # the mark of a footnote after an amount
PAGE = re.compile(r"[\s|]*-?\s*(F-)?\d{1,3}\s*-?[\s|]*")
YEAR = re.compile(r"(?:19|20)\d\d")


class Entry:
    """One printed amount. "value" counts the smallest printed place, "places" says how many."""
    __slots__ = ("start", "end", "value", "places")

    def __init__(self, start, end, value, places):
        self.start, self.end, self.value, self.places = start, end, value, places


def set_apart(before):
    """True if an amount after this text stands apart from it: a gap, a bar or dots, or no text."""
    text = before.rstrip(" $\t(")
    gap = before[len(text):]
    return not text or "  " in gap or "\t" in gap or text.endswith(("|", ".."))


def is_rule(line):
    return bool(RULE.fullmatch(line)) and not re.search(r"\s{2,}-{1,3}(\s{2,}|\s*$)|\|\s*[-—]{1,2}\s*\|", line)


def entries(line):
    """The amounts at the end of a line, left to right. Brackets or a minus make one negative, a
    dash standing alone is 0. Numbers inside the words of a label do not belong to them."""
    if is_rule(line):
        return []
    line = MARK.sub(lambda m: " " * len(m[0]), TAGS.sub(lambda m: " " * len(m[0]), line))
    out, edge = [], len(line)
    for m in reversed(list(NUMBER.finditer(line))):
        if not BETWEEN.fullmatch(line[m.end():edge]):
            break
        head = line[:m.start()].rstrip(" $")
        minus = not m["none"] and line[:m.start()].rstrip("$").endswith("-")
        negative = minus or head.endswith("(")
        if minus and re.match(r"\w", head[-2:-1]):
            break
        if FOOTNOTE.match(line, len(head) - 1) and re.match(r"[\d)]", head[-2:-1]):
            edge = len(head) - 1        # the mark of a footnote, set against the amount before it
            continue
        start = len(head) - 1 if negative else m.start()
        if start and re.match(r"[\w,/.#-]", line[start - 1]) and not line[:start].endswith(".."):
            break
        whole, _, part = (m["num"] or "0").replace(",", "").partition(".")
        value = int((whole or "0") + part)
        out.append(Entry(start, m.end(), -value if negative else value, len(part)))
        edge = start
    return out[::-1]


def is_amount_line(line):
    """True if the line ends in at least one amount that is set apart from the words before it.
    A year or a small number that stands alone is a heading or a page number."""
    found = entries(line)
    if not found or PAGE.fullmatch(TAGS.sub(" ", line)) or all(YEAR.fullmatch(line[e.start:e.end].strip()) for e in found[-2:]):
        return False
    return any(set_apart(line[:e.start]) for e in found) or \
        len(found) > 1 and all(looks_like_money(line, e) for e in found[-2:])


def looks_like_money(line, entry):
    text = line[entry.start:entry.end]
    return "," in text or entry.places > 0 or line[:entry.start].endswith("$") or "$" in text


def words(line):
    """The words of a line, without amounts at its end, rules, tags, dot leaders and table bars."""
    if is_amount_line(line):
        found = entries(line)
        cut = [e.start for e in found if set_apart(line[:e.start])] or \
            [e.start for e in found if looks_like_money(line, e)]
        line = line[:cut[0]]
    line = TAGS.sub(" ", line).replace("|", " ").replace("**", " ")
    line = re.sub(r"(?:\s*\.){2,}\s*|[-=_—]{2,}", " ", line)
    return re.sub(r"\s+", " ", line).strip(" $:*#").rstrip("($ ")


def label_of(lines, n):
    """The printed words of line n, with the lines above it that begin its label."""
    own, above = words(lines[n - 1]), []
    for i in range(n - 1, max(0, n - 6), -1):
        before = lines[i - 1]
        w = words(before)
        now = (above or [own])[0]
        if is_amount_line(before) or not w or before.lstrip().startswith("<") or w.endswith(":"):
            break
        if not now or now[0].islower() or now[0].isdigit() or now[0] in "(&$." or \
                re.search(r"(,|\b(and|of|for|less|the|or|in|to|at|from|by|with|on|net)|-)$", w):
            above.insert(0, w)
        else:
            break
    return " ".join(above + [own]).strip()[:300]
