"""Stories as text: who says what. A story file is a head, a line of dashes, and the story.

In the story, {name} stands before a quote and says who speaks it and all later quotes of that paragraph.
A quote without a name is read as part of the telling. Taking the {marks} out gives the printed text.
"""

import re

QUOTE = re.compile(r"“[^”]*(?:”|$)")
MARK = re.compile(r"\{([\w-]*)\}")
SAYS = ("said|says|asked|cried|replied|answered|returned|whispered|shouted|murmured|muttered|exclaimed|called|began|"
        "continued|added|observed|repeated|remarked|inquired|demanded|sighed|sobbed|screamed|yelled|laughed|gasped|"
        "pleaded|urged|thought|went on|interrupted|agreed|growled|snapped|announced|declared|"
        "sagte|sprach|fragte|rief|antwortete|erwiderte|meinte|flüsterte|schrie")
NAME = r"((?:(?:the|an?|old|little|young|poor|der|die|das|ein|eine|Mr\.?|Mrs\.?|Miss|Dr\.?|Aunt|Uncle|Lord|Lady)\s+)*[A-ZÄÖÜ][\w’-]+(?:\s+[A-ZÄÖÜ][\w’-]+)?|(?:the|der|die|das)\s+[\w’-]+)"
AFTER = re.compile(rf"^[\s,—-]*(?:(?:{SAYS})\s+{NAME}|{NAME}\s+(?:\w+ly\s+)?(?:{SAYS})\b)")
BEFORE = re.compile(rf"{NAME}\s+(?:\w+ly\s+)?(?:{SAYS})\b[^.!?“]*[,:]?\s*$")
PLAY = re.compile(r"^([A-ZÄÖÜ][\w’ .-]{0,28}?):\s+(.+)$", re.S)
NOBODY = {"he", "she", "it", "they", "i", "we", "you", "er", "sie", "es", "ich", "wir", "there", "then", "and", "but"}


def straight_to_curly(text):
    """Printed quotation marks for a text that was typed with straight or German ones."""
    out = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.replace("“", "”") if "„" in paragraph else paragraph
        paragraph = paragraph.replace("„", "“").replace("»", "“").replace("«", "”")
        opened = False

        def turn(_):
            nonlocal opened
            opened = not opened
            return "“" if opened else "”"
        paragraph = re.sub('"', turn, paragraph)
        paragraph = re.sub(r"(^|[\s“(—])'(?=\w)(?!(?:em|tis|twas|prentice|change)\b)", r"\1‘", paragraph, flags=re.I)
        out.append(paragraph.replace("'", "’"))
    return "\n\n".join(out)


def reflow(text):
    """Joins lines that were only broken to fit a page, and leaves verse alone."""
    out = []
    for paragraph in re.split(r"\n\s*\n", text):
        rows = [row.strip() for row in paragraph.strip().splitlines()]
        if rows:
            verse = len(rows) > 2 and max(map(len, rows)) < 46
            out.append(("\n" if verse else " ").join(rows))
    return "\n\n".join(out)


def split(paragraph):
    """[(speaker or None, words)] in the order of the text; speaker None is the telling."""
    parts, speaker, at = [], None, 0

    def tell(words):
        if parts and parts[-1][0] is None:
            parts[-1] = (None, parts[-1][1] + words)
        elif words:
            parts.append((None, words))
    while at < len(paragraph):
        mark, quote = MARK.search(paragraph, at), QUOTE.search(paragraph, at)
        first = min((m for m in (mark, quote) if m), key=lambda m: m.start(), default=None)
        if first is None:
            tell(paragraph[at:])
            break
        tell(paragraph[at:first.start()])
        if first is mark:
            speaker = mark[1] or None
        elif speaker:
            parts.append((speaker, quote[0]))
        else:
            tell(quote[0])
        at = first.end()
    return parts


def key(name):
    name = re.sub(r"^(?:(?:the|an?|der|die|das|ein|eine)\s+)+", "", name.strip(), flags=re.I)
    return re.sub(r"[^\w]+", "-", name.lower()).strip("-")


def name_in_tag(before, quote, after):
    """The name in a 'said Anna' beside a quote, or None when there is only 'he said' or nothing."""
    new_sentence = re.search(r"\.[”’]*$", quote) and after.lstrip()[:1].isupper()
    found = (None if new_sentence else AFTER.match(after)) or BEFORE.search(before)
    name = next((g for g in found.groups() if g), None) if found else None
    return None if not name or key(name) in NOBODY else name


def mark_speakers(text):
    """Puts {marks} into a text wherever it says outright who speaks. Returns (marked text, {key: name})."""
    people, out = {}, []
    paragraphs = re.split(r"\n\s*\n", text)
    a_play = sum(bool(PLAY.match(p)) for p in paragraphs) > 0.5 * len(paragraphs)
    for paragraph in paragraphs:
        play = a_play and PLAY.match(paragraph)
        if play and "“" not in paragraph:
            who = key(play[1])
            people.setdefault(who, play[1])
            out.append("{%s}“%s”" % (who, play[2].replace("”", "’")))
            continue
        marked, at, last = "", 0, None
        for quote in QUOTE.finditer(paragraph):
            name = name_in_tag(paragraph[at:quote.start()], quote[0], paragraph[quote.end():])
            marked += paragraph[at:quote.start()]
            if name and key(name):
                people.setdefault(key(name), re.sub(r"^(?:the|der|die|das)\s+", lambda m: m[0].capitalize(), name))
                if key(name) != last:
                    last = key(name)
                    marked += "{%s}" % last
            marked += quote[0]
            at = quote.end()
        out.append(marked + paragraph[at:])
    return "\n\n".join(out), people


def parse(raw):
    """A story file as {title, author, ..., people: {key: {name, note}}, parts: [{title, paragraphs}]}."""
    head, body = raw.split("\n---\n", 1)
    story = {"people": {}, "parts": []}
    for line in head.strip().splitlines():
        field, value = line.split(":", 1)
        if field == "person":
            who, name, note = (piece.strip() for piece in value.split("|"))
            story["people"][who] = {"name": name, "note": note}
        else:
            story[field] = value.strip()
    for paragraph in re.split(r"\n\s*\n", body.strip()):
        if paragraph.startswith("# "):
            story["parts"].append({"title": paragraph[2:].strip(), "paragraphs": []})
            continue
        if not story["parts"]:
            story["parts"].append({"title": "", "paragraphs": []})
        story["parts"][-1]["paragraphs"].append(paragraph.strip())
    return story
