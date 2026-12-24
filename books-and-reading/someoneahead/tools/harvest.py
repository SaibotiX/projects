"""Turns old diaries from Project Gutenberg into the pages of the roads.

    python3 tools/harvest.py <folder for the downloaded books>

Every entry is dated by its writer. The day on a road is the number of days from the event to that
date, the event itself being day 0. Writes voices/<voice>.json. Needed only when a source changes.
"""
import json, os, re, sys, time, urllib.request
from datetime import date

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONTHS = "january february march april may june july august september october november december".split()
MONTH = "(?P<month>" + "|".join(m.capitalize() for m in MONTHS) + ")"
WEEKDAY = "(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day"
LONGEST = 1500
# Words of their time that nobody should meet on a hard day: such an entry is left out.
LEFT_OUT = re.compile(r"nigg|negro|\bjew|savage|darky|darkie|suicid|kill (my|him)self|flog|whipp|laudanum|this wretched world", re.I)
SCOTT = r"^_(?:Edinburgh, )?" + MONTH + r"_? (?P<day>\d+)(?:st|nd|rd|th)?_?(?:, _?[A-Z][a-z]+_?)?\._?--"

SOURCES = {
    "scott-loss": dict(book=14860, event=date(1826, 5, 15), last=900, begin="1826.--JANUARY",
                       year=1826, head=SCOTT),
    "scott-money": dict(book=14860, event=date(1826, 1, 16), last=118, begin="1826.--JANUARY",
                        year=1826, head=SCOTT),
    "groves": dict(book=29631, event=date(1831, 5, 14), last=700, begin="_April 1._--The plague",
                   year=1831, head=r"^_" + MONTH + r" (?P<day>\d+)[^_]*_(?: _[^_]+_)?"
                   r"(?: \(_[^_]+_\))?(?:--)?"),
    "shelley": dict(book=37956, event=date(1822, 7, 8), last=300, year=1822, indented=True,
                    begin="_October 5._--Well, they are come", stop="_May 15._--This then was",
                    head=r"^    _" + MONTH + r" (?P<day>\d+)\._--"),
    "shelley-later": dict(book=37956, event=date(1822, 7, 8), last=900, year=1824, indented=True,
                          begin="    _May 15._--This then was", stop="    _July 2._--Moore break",
                          head=r"^    _" + MONTH + r" (?P<day>\d+)\._--"),
    "barbellion": dict(book=39585, event=date(1915, 11, 27), last=800, year=1915,
                       begin="_November_ 27.\n\nTo-day, armed", stop="[Barbellion died",
                       head=r"^_" + MONTH + r"_? (?P<day>\d+)\.?_?\.?$"),
    "barbellion-last": dict(book=79924, event=date(1915, 11, 27), last=1400, year=1918,
                            begin="_March 21st, 1918._--Misery", stop="Transcriber’s Notes", head=r"^_" + MONTH
                            + r" (?P<day>\d+)(?:st|nd|rd|th)?(?:, (?P<year>\d{4}))?\._--"),
    "pepys": dict(book=4138, event=date(1661, 12, 31), last=365, year=1662,
                  begin="January 1st. Waking this morning",
                  about=r"\bmy (?:late )?(?:oath|vow)|\bI\b[^.;]{0,60}\b(?:drank|drink|wine|oath|vow)"
                  r"|(?:drinking|leaving|glass|much) (?:of )?wine|wine[^.;]{0,40}\b(?:me|my)\b",
                  head=r"^(?:" + MONTH + r" )?(?P<day>\d+)(?:st|nd|rd|th)(?: \([^)]*\))?\. "),
    "kemble": dict(book=51932, event=date(1832, 8, 1), last=400, year=1832,
                   begin="_Wednesday, August 1st, 1832._", head=r"^_(?P<weekday>" + WEEKDAY + r"), (?:" + MONTH
                   + r" )?(?P<day>\d+)(?:st|nd|rd|th|d)?(?:, \d{4})?\._$"),
    "dreyfus": dict(book=64720, event=date(1894, 12, 22), last=1700, year=1894,
                    begin="_Monday evening, 24 December, 1894._",
                    head=r"^_(?:[^_]*, )?(?:the )?(?P<day>\d+) " + MONTH
                    + r",? ?(?P<year>\d{4})?[^_]*_$"),
}


# Milicent Shinn dates her niece's first year by age. Day, and the words the passage begins at.
BABY = 71734, [
    (1, "From the first day she moved slightly"), (25, "twenty-fifth day, toward evening"),
    (42, "And now the baby had come to six weeks old"), (49, "At seven weeks old she opened her"),
    (56, "the day the baby was eight weeks old"), (57, "The next day she was singularly bright"),
    (58, "The day after she would lie a while unusually silent"), (67, "By the tenth week the"),
    (80, "By the twelfth week the baby had found"), (91, "The day she was three months old"),
    (112, "Then, on one great day, when three weeks"),
    (118, "It was not till the last week of the month that she put out her hand"),
    (131, "On the eleventh day, lying on her back"), (133, "At just about nineteen weeks old, too"),
    (137, "One day when she was four and a half months old"),
    (152, "It was just before the sixth month began"),
    (175, "About a week before the end of the month a great step"),
    (184, "But soon after she was six months old"), (189, "the week after she was half a year old"),
    (220, "she was seven months old she waved a spontaneous"),
    (243, "On the day she was eight months old, at last"), (274, "At nine months old, she was"),
    (290, "she directed this finger alone"), (304, "as she hovered at the foot of the stairs"),
    (310, "One day she raised herself to"), (335, "At eleven months old our little girl"),
    (352, "Now one day she looked at the tiny gap"), (365, "birthday we say, “Ah, we shall be")]


def harvest_baby(folder):
    number, passages = BABY
    text = "\n".join(tidy(book(folder, number).split("\n"), False))
    pages = []
    for day, words in passages:
        at = text.index(words)
        start = max(text.rfind(mark, 0, at) + 2 for mark in (". ", "! ", "? ", ".\n", "\n\n", ".” "))
        cut = re.split(r"(?<=[.!?”])\s", text[start:start + 1000])[:-1]
        pages.append({"day": day, "date": None, "text": " ".join(cut).strip() + " …"})
    return pages


def book(folder, number):
    path = os.path.join(folder, f"{number}.txt")
    if not os.path.exists(path):
        urllib.request.urlretrieve(f"https://www.gutenberg.org/cache/epub/{number}/pg{number}.txt", path)
        time.sleep(2)
    text = open(path, encoding="utf-8-sig").read().replace("\r", "")
    return text.split("*** END OF")[0]


def tidy(lines, indented):
    """Paragraphs without line breaks, footnotes, page marks and typewriter emphasis."""
    paragraphs = []
    for block in re.split(r"\n\s*\n", "\n".join(lines)):
        flat = re.sub(r"\s+", " ", block).strip()
        if not flat or re.match(r"\[|FOOTNOTE|\+|My (Darling|dear Lucie)|Dear Lucie", flat):
            continue
        if re.fullmatch(r"[\W\d]*|[A-Z .\d]+", flat):
            continue
        if block.lstrip("\n").startswith("     ") and not indented:
            continue
        if indented and not block.lstrip("\n").startswith("    "):
            break
        flat = re.sub(r"\[\d+\]|\{\d+\}|\[[A-Z]\]", "", flat).replace("_", "")
        flat = re.sub(r"--+", lambda m: "—" if len(m[0]) < 4 else "——", flat)
        flat = re.sub(r'(^|[\s(—])"', r"\1“", flat).replace('"', "”")
        flat = re.sub(r"(^|[\s(“—])'", r"\1‘", flat).replace("'", "’")
        paragraphs.append(flat)
    return paragraphs


def excerpt(paragraphs, about):
    """At most LONGEST characters of whole sentences, around what the road is about."""
    text = "\n".join(paragraphs)
    if len(text) <= LONGEST and not about:
        return text
    ends = r"(?:(?<!\b[A-Z])(?<!\bMr)(?<!\bMrs)(?<!\bDr)(?<!\bSt)(?<!\bJ\.B)(?<!\bhon)[.!?;][”’)]*(?=\s|$)|\n|$)\s*"
    sentences = [s for s in re.findall(r"[^\n]*?" + ends, text) if s]
    at = 0
    if about:
        at = next((i for i, s in enumerate(sentences) if re.search(about, s, re.I)), None)
        if at is None:
            return None
        at = max(0, at - 1)
    cut, end = "", at
    limit = 700 if about else LONGEST
    while end < len(sentences) and (not cut or len(cut) + len(sentences[end]) < limit):
        cut, end = cut + sentences[end], end + 1
    return ("… " if at else "") + cut.strip() + (" …" if end < len(sentences) else "")


def dated(year, month, parts, previous):
    """The date of a heading. A weekday must fit, and then tells when a new month went unnamed."""
    months = [(year, month)]
    if not parts.get("month") and parts.get("weekday"):
        months.append((year + month // 12, month % 12 + 1))
    for y, m in months:
        try:
            when = date(y, m, int(parts["day"]))
        except ValueError:
            continue
        if previous and when < previous or parts.get("weekday", f"{when:%A}") != f"{when:%A}":
            continue
        if not previous or (when - previous).days < 25 or parts.get("month"):
            return when
    return None


def harvest(folder, source):
    text = book(folder, source["book"])
    if source.get("stop"):
        text = text[:text.index(source["stop"])]
    start = text.index(source["begin"])
    year, month, entry, entries = source["year"], None, None, []
    for line in text[start:].split("\n"):
        found = re.match(source["head"], line)
        if found:
            parts = found.groupdict()
            if parts.get("month"):
                new = MONTHS.index(parts["month"].lower()) + 1
                if parts.get("year"):
                    year = int(parts["year"])
                elif month and new < month:
                    year += 1
                month = new
            when = dated(year, month, parts, entries[-1][0] if entries else None)
            if when is None:
                entry = None
                continue
            year, month = when.year, when.month
            entry = [when, [("    " if source.get("indented") else "") + line[found.end():]]]
            entries.append(entry)
        elif entry:
            entry[1].append(line)
    pages = []
    for when, lines in entries:
        day = (when - source["event"]).days
        if not 0 <= day <= source["last"]:
            continue
        words = excerpt(tidy(lines, source.get("indented")), source.get("about"))
        if words and len(words) > 40 and not LEFT_OUT.search(words):
            pages.append({"day": day, "date": when.isoformat(), "text": words})
    return pages


if __name__ == "__main__":
    for name, source in [*SOURCES.items(), ("shinn", None)]:
        pages = harvest(sys.argv[1], source) if source else harvest_baby(sys.argv[1])
        days = [p["day"] for p in pages]
        with open(os.path.join(HERE, "voices", name + ".json"), "w", encoding="utf-8") as out:
            json.dump({"book": source["book"] if source else BABY[0], "pages": pages}, out, ensure_ascii=False, indent=0)
        falls = [(a, b) for a, b in zip(days, days[1:]) if b < a]
        print(name, len(pages), "pages, days", days[:1], "to", days[-1:], "out of order:", falls[:5])
