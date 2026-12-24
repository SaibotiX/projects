"""From a story and the people at a table to a sheet: who reads what, in order.

A piece is what one person reads before the next one begins: {who, text, stop, part}. `who` is a person of the
story or None for the telling; `stop` says that a paragraph ends there. The sheet adds the seat that reads it.
"""

import random
import re
from collections import Counter

from .script import split

WORDS_A_MINUTE, HANDOVER = 140, 1.5  # seconds between two readers
FIRST, SOME, ANY = 1, 2, 3  # how much a seat can read: first sentences, short pieces, anything
_LIMITS = {FIRST: (10, 7), SOME: (24, 9)}  # words in a piece, letters in a word
_GAP = {FIRST: 75, SOME: 60}  # words of others after which a beginner should have a turn again
_SHORT = re.compile(r"(?:\b(?:Mr|Mrs|Dr|St|Mme|Rev|Esq|No)|\b[A-Z])\.$")
_WORD = re.compile(r"[^\W\d_]+(?:’[^\W\d_]+)*")
CHUNK, SPEECH = 62, 120  # words in a piece of telling, and of talk
TAG = 26  # so many words after a quote may stay with the voice that spoke it


def words(text):
    return len(text.split())


def sentences(text):
    """The text in sentences; joined again they give the text, but for the white space between them."""
    out, start = [], 0
    for gap in re.finditer(r"(?<=[.!?])[”’_)]*(\s+)(?=[“‘_(]*[A-ZÄÖÜ\d])|(?<=[.!?:;,])[”’_)]*(\n\s*\n)", text):
        begins, ends = gap.span(1) if gap[1] else gap.span(2)
        if gap[1] and "\n\n" not in gap[1] and _SHORT.search(text[start:begins]):
            continue
        out.append(text[start:begins])
        start = ends
        if "\n" in text[begins:ends] and re.search(r"\n\s*\n", text[begins:ends]):
            out[-1] += "\n\n"
    out.append(text[start:])
    return [s for s in out if s.strip()]


def join(some):
    return re.sub(r"\n\n $", "", "".join(s if s.endswith("\n\n") else s + " " for s in some)).strip()


def easy(text, level):
    if level == ANY:
        return True
    most, letters = _LIMITS[level]
    found = _WORD.findall(text.replace("-", " "))
    return 0 < len(found) <= most and all(len(w.replace("’", "")) <= letters for w in found) and not re.search(r"\d", text)


def _paragraph(text):
    """[[who, text]]: short words about a speaker, such as 'said Alice', stay with the speaker's own voice."""
    out = []
    parts = split(text)
    for n, (who, words_) in enumerate(parts):
        if who is None:
            before = out[-1] if out and out[-1][0] is not None else None
            after = parts[n + 1][0] if n + 1 < len(parts) else None
            if before:
                if words(words_) <= TAG and (after in (None, before[0])):
                    before[1] += words_
                    continue
                first = sentences(words_)[0] if words_.strip() else ""
                if words(first) > TAG and (tag := re.match(r"\s*(?:\S+\s+){1,11}?\S+[,;:]\s", words_)):
                    first = tag[0].strip()
                rest = words_[words_.find(first) + len(first):] if first else ""
                if words(first) <= TAG and (rest.strip() or after not in (None, before[0])):
                    before[1] += words_[:len(words_) - len(rest)]
                    words_ = rest
                    if not words_.strip():
                        continue
            out.append([None, words_])
        elif out and out[-1][0] == who:
            out[-1][1] += words_
        elif out and out[-1][0] is None and words(out[-1][1]) <= 8:
            lead = out.pop()[1]
            if out and out[-1][0] == who:
                out[-1][1] += lead + words_
            else:
                out.append([who, lead + words_])
        else:
            out.append([who, words_])
    return [[who, text.strip()] for who, text in out if re.search(r"\w", text)]


def pieces(story):
    """The story in pieces, before anybody sits at the table."""
    out = []
    for number, part in enumerate(story["parts"]):
        here = []
        for paragraph in part["paragraphs"]:
            found = _paragraph(paragraph)
            for n, (who, text) in enumerate(found):
                last, stop = here[-1] if here else None, n == len(found) - 1
                room = CHUNK if who is None else SPEECH
                if last and last["stop"] and last["who"] == who and words(last["text"]) + words(text) <= room:
                    last["text"] += "\n\n" + text
                    last["stop"] = stop
                    continue
                for bit in _chop(text, room):
                    here.append({"who": who, "text": bit, "stop": False, "part": number})
                here[-1]["stop"] = stop
        out += here
    return out


def _chop(text, room):
    """Long pieces are divided at the ends of sentences, into parts of about the same length."""
    total = words(text)
    if total <= room * 1.4:
        return [text]
    share, out, now = total / round(total / room), [], []
    for sentence in sentences(text):
        if now and words(join(now)) + words(sentence) / 2 > share:
            out.append(join(now))
            now = []
        now.append(sentence)
    return out + [join(now)]


def _roles(cut, seats, wishes, chance):
    """{person of the story: seat}. People who talk with each other get different readers where that can be,
    the talk is shared evenly, and a beginner gets a part only if all of it is easy."""
    load, met = Counter(), Counter()
    can = {}
    for n, piece in enumerate(cut):
        if piece["who"] is None:
            continue
        load[piece["who"]] += words(piece["text"])
        can.setdefault(piece["who"], []).append(piece["text"])
        for other in cut[max(0, n - 3):n]:
            if other["who"] not in (None, piece["who"]) and other["part"] == piece["part"]:
                met[frozenset((other["who"], piece["who"]))] += 1
    fits = {who: [s["id"] for s in seats if all(easy(t, s["level"]) for t in texts)] for who, texts in can.items()}
    grown = [s["id"] for s in seats if s["level"] == ANY]
    for who in fits:
        if wishes.get(who) in {s["id"] for s in seats}:
            fits[who] = [wishes[who]]
        elif not fits[who]:
            fits[who] = grown
    people, all_words, all_met = list(fits), sum(load.values()) or 1, sum(met.values()) or 1

    def cost(roles):
        share = Counter()
        for who, seat in roles.items():
            share[seat] += load[who] / all_words
        clash = sum(times for pair, times in met.items() if len({roles[w] for w in pair}) == 1)
        return 200 * clash / all_met + 60 * len(grown) * sum((share[s] - 1 / len(grown)) ** 2 for s in grown) - \
            sum(2 for s in seats if s["level"] != ANY and share[s["id"]])
    best, least = {}, None
    for _ in range(6):
        roles = {who: chance.choice(fits[who]) for who in people}
        now, better = cost(roles), True
        while better:
            better = False
            for who in chance.sample(people, len(people)):
                for seat in fits[who]:
                    old = roles[who]
                    roles[who] = seat
                    if (new := cost(roles)) < now - 1e-9:
                        now, better = new, True
                    else:
                        roles[who] = old
        if least is None or now < least:
            best, least = dict(roles), now
    return best


def _carve(text, level):
    """(before, the easy words, after), or None when nothing in the text is easy enough."""
    parts = sentences(text)
    for start in sorted(range(len(parts)), key=lambda n: abs(n - len(parts) / 2)):
        if not easy(parts[start], level):
            continue
        end = start + 1
        while level != FIRST and end < len(parts) and easy(join(parts[start:end + 1]), level):
            end += 1
        return join(parts[:start]), join(parts[start:end]), join(parts[end:])
    return None


def cast(cut, seats, wishes=None, seed=0):
    """(sheet, roles) for these pieces and seats [{id, level}]. At least one seat must read anything."""
    chance = random.Random(seed)
    grown = [s["id"] for s in seats if s["level"] == ANY]
    if not grown:
        raise ValueError("Somebody at the table must be able to read anything.")
    roles = _roles(cut, seats, wishes or {}, chance)
    small = {s["id"]: s["level"] for s in seats if s["level"] != ANY}
    read, waited, sheet = Counter(), Counter({s: 30 for s in small}), []

    def put(piece, seat, text, stop):
        count = words(text)
        read[seat] += count
        for other in small:
            waited[other] += count
        waited[seat] = 0
        last = sheet[-1] if sheet else None
        if last and last["seat"] == seat and last["part"] == piece["part"] and words(last["text"]) + count <= SPEECH and \
                (last["who"] == piece["who"] or len(grown) == 1) and \
                (seat not in small or easy(last["text"] + " " + text, small[seat])):
            last["text"] += ("\n\n" if last["stop"] else " ") + text
            last["stop"], last["who"] = stop, piece["who"] if last["who"] == piece["who"] else None
            return
        sheet.append({**piece, "text": text, "stop": stop, "seat": seat})

    for n, piece in enumerate(cut):
        if piece["who"] is not None:
            # Where everybody talks and nothing is told, a beginner is lent an easy line of somebody else's.
            before = sheet[-1]["seat"] if sheet else None
            lent = [s for s in small if waited[s] >= 1.5 * _GAP[small[s]] and s != before and
                    piece["who"] not in (wishes or {}) and easy(piece["text"], small[s])]
            seat = max(lent, key=lambda s: waited[s] / _GAP[small[s]]) if lent else roles[piece["who"]]
            put(piece, seat, piece["text"], piece["stop"])
            continue
        following = roles.get(cut[n + 1]["who"]) if n + 1 < len(cut) and cut[n + 1]["who"] else None

        def teller(after=None):
            before = sheet[-1]["seat"] if sheet else None
            free = [s for s in grown if s != before] or grown
            return min(free, key=lambda s: (read[s] + 60 * (s == after), grown.index(s)))
        text, stop, done = piece["text"], piece["stop"], False
        for seat in sorted(small, key=lambda s: -waited[s] / _GAP[small[s]]):
            if waited[seat] < _GAP[small[seat]] or seat == following or (sheet and sheet[-1]["seat"] == seat):
                continue
            cut_out = _carve(text, small[seat])
            if not cut_out:
                continue
            before, middle, after = cut_out
            if before:
                put(piece, teller(), before, False)
            put(piece, seat, middle, stop and not after)
            text, done = after, not after
            break
        if not done:
            put(piece, teller(following), text, stop)
    return sheet, roles


def seconds(some):
    return sum(words(p["text"]) * 60 / WORDS_A_MINUTE + HANDOVER for p in some)


def resting_place(sheet, start, minutes):
    """Where to stop tonight: the number of the first piece that is not read. The end of a part is best."""
    if not minutes:
        return len(sheet)
    goal, spent, best, least = minutes * 60, 0, len(sheet), None
    for n in range(start, len(sheet)):
        spent += seconds([sheet[n]])
        if not sheet[n]["stop"]:
            continue
        last = n + 1 == len(sheet) or sheet[n + 1]["part"] != sheet[n]["part"]
        if spent > goal * 1.5 and least is not None:
            break
        off = abs(spent - goal) / goal
        price = off * 0.4 if last else off + (0 if n + 1 < len(sheet) and sheet[n + 1]["who"] is None else 0.15)
        if least is None or price < least:
            best, least = n + 1, price
    return best


def cue(text, count=5):
    """The last words before a turn: what the next reader listens for."""
    return " ".join(re.sub(r"[_“”]", "", text).split()[-count:])
