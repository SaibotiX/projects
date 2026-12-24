"""From the text of a yearly report to its sentences: tables, headings, page numbers and the
accounts themselves are left out, what the company says in words stays."""

import re

ITEM = re.compile(r"^\W*item\s*(\d{1,2})\s*\(?([abc])?\b", re.I)
SAID_IN = {"1", "1A", "1B", "1C", "3", "4", "7", "7A"}
NOTES = re.compile(r"^(?!.*\b(see|refer|in|of|and) (the )?notes?\b).{0,70}\bnotes? to (the )?(\w+ ){0,3}financial statements|"
                   r"^\W*(note )?\d*\W*(summary of )?(significant|principal) accounting policies\W*$|"
                   r"^\W*reports? of (the )?independent|^\W*signatures?\W*$|^\W*exhibit index", re.I)
DISCUSSION = re.compile(r"^\W*(management.{0,2}s? discussion|financial review\W*$)", re.I)
SHORT = ("inc corp co ltd no nos mr mrs ms dr jr sr st vs v e.g i.e etc u.s u.k u.n d.c n.a s.a n.v p.l.c l.p l.l.c u.s.c "
         "jan feb mar apr jun jul aug sep sept oct nov dec bros dept est approx fig vol sec art rev gen messrs cos a.m p.m "
         "ph.d n.y").split()
ENDING = re.compile(r"[.!?][\"')\]]*\s+(?=[\"'(\[]*[A-Z])")
WORD = re.compile(r"[a-z]+(?:'[a-z]+)?|\d[\d,.]*")


def words(text: str) -> list[str]:
    """What is compared between two years: small letters, no punctuation, every number the same."""
    found = WORD.findall(text.lower().replace("’", "'").replace("'s", ""))
    out = []
    for word in found:
        word = "#" if word[0].isdigit() else word.replace("'", "")
        if word != "#" or not out or out[-1] != "#":
            out.append(word)
    return out


def _clean(text: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^<>]{1,40}>", " ", text)
    text = re.sub(r"\\([^\w\s])", r"\1", text)
    text = re.sub(r"\*+|(?<!\w)_+|_+(?!\w)|^#+\s*", "", text)
    text = text.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'").replace("``", '"').replace("''", '"')
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,.;:!?)])", r"\1", text)
    return re.sub(r"^[\s•·●▪■◦*o\-–—]{1,4}(?=[A-Z\"])", "", text).strip()


def _blocks(text: str, marked: bool):
    """Paragraphs. In old plain reports lines are cut at 80 letters and tables are drawn with spaces."""
    for block in re.split(r"\n\s*\n|<PAGE>[^\n]*\n|\f", text):
        if marked:
            for line in block.split("\n"):
                if line.lstrip().startswith("|"):
                    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                    cells = [cell for cell in cells if cell and not re.fullmatch(r"[-:\s]*", cell)]
                    long = [cell for cell in cells if len(cell) > 60]
                    if len(long) == 1 and len(cells) <= 3:
                        yield long[0]
                    elif len(cells) in (1, 2) and ITEM.match(" ".join(cells)):
                        yield " ".join(cells)
                elif line.strip():
                    yield line
        else:
            kept = []
            for line in block.split("\n"):
                bare = line.strip()
                if not bare or re.fullmatch(r"[-\s\d_=.*]*|<[^>]*>", bare):
                    continue
                if re.search(r"\.{4}|\S {4,}\S|\S\t+\S|<[SC]>|[-=_]{5}", bare) and not ITEM.match(bare):
                    if kept:
                        yield " ".join(kept)
                    kept = []
                    continue
                if ITEM.match(bare) and kept:
                    yield " ".join(kept)
                    kept = []
                kept.append(bare)
            if kept:
                yield " ".join(kept)


def _mend(text: str, known: set[str]) -> str:
    """A word cut at the end of a line: "accom- plishments", but "cost- reimbursement" keeps its hyphen."""
    return re.sub(r"\b(\w+)- (?!and\b|or\b|to\b)([a-z]+)", lambda m: m[1] + ("" if (m[1] + m[2]).lower() in known else "-") + m[2], text)


def _split(paragraph: str):
    start = 0
    for end in ENDING.finditer(paragraph):
        before = paragraph[start : end.start()].rsplit(" ", 1)[-1].lower().strip("(\"'")
        if paragraph[end.start()] == "." and (before in SHORT or re.fullmatch(r"[a-z]", before)):
            continue
        yield paragraph[start : end.end()].strip()
        start = end.end()
    yield paragraph[start:].strip()


def _is_prose(sentence: str) -> bool:
    parts = sentence.split()
    if not 7 <= len(parts) <= 110 or sentence[-1] not in ".!?:;\"')" or not re.match(r"[\"'(\[]*[A-Z]", sentence):
        return False
    small = sum(1 for part in parts if part[0].islower())
    odd = sum(1 for part in parts if not re.search(r"[A-Za-z]", part))
    if small < 0.5 * len(parts) or odd > 0.25 * len(parts):
        return False
    if re.search(r"following (table|chart|graph|schedule)s?\b|(is|are|was|were|as) (as follows|follows|summarized below|set forth below)\b.{0,3}$|"
                 r"consist(s|ed)? of the following|table (below|above)|\b(SFAS|FASB|FAS|FIN|EITF|ASU|ASC) (No|#|\d)|statements? of financial accounting|"
                 r"^(an|our|we conducted our|we believe that our) audits? |^in our opinion,?|adjustments to reconcile|\(unaudited\)|notes to (the )?(consolidated )?financial", sentence, re.I):
        return False      # leads up to a table that is not shown, or tells of a rule for accountants
    return not re.search(r"incorporated (herein )?by reference|hereby incorporated|table of contents|this (annual )?report on form 10-k "
                         r"(is|was) |check ?mark|see note \d|\bexhibit \d|\bregistrant\b|section 1[2-6]\(|aggregate market value", sentence, re.I)


def sentences(text: str, marked: bool, exhibit: bool = False) -> list[str]:
    """Every sentence once, in the order of the report."""
    paragraphs, item, notes = [], None, False
    known = set() if marked else set(re.findall(r"[a-z]{4,}", text.lower()))
    read = 0
    for raw in _blocks(text, marked):
        read += len(raw)
        block = _clean(raw)
        if not block:
            continue
        if len(block) < 220:
            if (head := ITEM.match(block)) and not re.search(r"\bitem \d+\w?\b.*\bof (this|the|our|part)\b", block[4:], re.I):
                item, notes = head[1] + (head[2] or "").upper(), False
                rest = re.sub(r"^\W*item\s*\d+\w?\W*", "", block, flags=re.I)
                if len(rest.split()) < 12:
                    continue
            elif NOTES.match(block) and len(block) < 120 and not (exhibit and read < len(text) / 12):  # there it is the contents
                notes = True
                continue
            elif DISCUSSION.match(block) and len(block) < 140:
                item, notes = "7", False
                continue
        if notes or (item is not None and item not in SAID_IN and not exhibit):
            continue
        last = paragraphs[-1] if paragraphs else ""
        if last and last[-1] not in ".!?:;" and re.match(r"[a-z(,]", block):
            paragraphs[-1] = last + " " + block
        else:
            paragraphs.append(block)
    seen, out = set(), []
    for paragraph in paragraphs:
        for sentence in _split(paragraph if marked else _mend(paragraph, known)):
            if sentence and _is_prose(sentence) and (key := " ".join(words(sentence))) not in seen:
                seen.add(key)
                out.append(sentence)
    return out
