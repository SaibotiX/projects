"""Chooses which of a book's own words become the key, and writes the clue for each.

The key is not hidden in the text: it is made of the text. Words are drawn at random from those
that both the book and Monero's list contain, so nothing in the story has to change.
"""

import math
import re
import secrets
from collections import Counter, defaultdict

from . import seed
from .books import WORD, BadBook

TRIES = 40  # the best spread of this many fair draws wins, which costs at most log2(40) bits
WEAKEST = 80  # bits left to guess for someone who has the plain book but not this copy
MOST_WISHES = 6
STYLES = ("dots", "gaps", "both")
_random = secrets.SystemRandom()


def usable(book: dict, everyday: bool = False) -> dict[str, list[tuple[int, int, int]]]:
    """Every word that can carry the key, with its places as (chapter, paragraph, letter).

    Chance leaves out everyday words, which make dull finds. A giver may wish for one."""
    known = seed.index(book["lang"])
    places, count = defaultdict(list), Counter()
    for c, chapter in enumerate(book["chapters"]):
        for p, para in enumerate(chapter["paras"]):
            for match in WORD.finditer(para):
                word = match[0].lower()
                count[word] += 1
                if len(word) >= 4 and word in known:
                    places[word].append((c, p, match.start()))
    most = max(6, sum(count.values()) / 1000)
    return {word: found for word, found in places.items() if everyday or count[word] <= most}


def strength(pool: int, wishes: int) -> float:
    """Bits of chance left. The last 4 are lost because only one draw in 16 is a valid key."""
    return math.log2(math.comb(max(0, pool - wishes), 24 - wishes) or 1) - math.log2(TRIES) - 4


def choose(book: dict, style: str, wishes: list[str]) -> list[dict]:
    pool, known = usable(book), seed.index(book["lang"])
    every = usable(book, everyday=True)
    wishes = list(dict.fromkeys(w.strip().lower() for w in wishes if w.strip()))
    if len(wishes) > MOST_WISHES:
        raise BadBook(f"Choose at most {MOST_WISHES} words yourself. The rest must stay chance.")
    for wish in wishes:
        if wish not in every:
            raise BadBook(f"“{wish}” cannot carry a part of the key in this book. "
                          "Pick a word from the suggestions.")
    if strength(len(pool), len(wishes)) < WEAKEST:
        raise BadBook("This text is too short to keep a treasure safe: it has only "
                      f"{len(pool)} words that can carry the key. Take a longer text"
                      + (" or choose fewer words yourself." if wishes else "."))
    size = [0]
    for chapter in book["chapters"]:
        size.append(size[-1] + sum(map(len, chapter["paras"])))
    starts = [[0] for _ in book["chapters"]]
    for c, chapter in enumerate(book["chapters"]):
        for para in chapter["paras"]:
            starts[c].append(starts[c][-1] + len(para))
    others = [word for word in pool if word not in wishes]
    best, best_gap, fair = None, -1.0, 0
    for _ in range(200_000):
        drawn = wishes + _random.sample(others, 24 - len(wishes))
        spots = sorted((_random.choice(every[word]), word) for word in drawn)
        if not seed.valid([known[word] for _, word in spots]):
            continue
        fair += 1
        at = [(size[c] + starts[c][p] + a) / size[-1] for (c, p, a), _ in spots]
        gap = min(b - a for a, b in zip([0, *at], [*at, 1]))
        if gap > best_gap:
            best, best_gap = spots, gap
        if fair == TRIES:
            break
    if best is None:
        raise BadBook("No working key came out of these words. Choose fewer words yourself.")
    return [_find(book, style, n, place, word) for n, (place, word) in enumerate(best)]


def swap(book: dict, style: str, finds: list[dict], n: int) -> list[dict]:
    """Another word for number n, from between its neighbours, so that the order stays."""
    known = seed.index(book["lang"])
    spot = lambda f: (f["c"], f["p"], f["at"])  # noqa: E731
    low = spot(finds[n - 1]) if n else (-1, 0, 0)
    high = spot(finds[n + 1]) if n < 23 else (len(book["chapters"]), 0, 0)
    taken = {f["word"] for f in finds}
    numbers = [known[f["word"]] for f in finds]
    choices = [(place, word) for word, places in usable(book).items() if word not in taken
               for place in places if low < place < high
               and seed.valid([*numbers[:n], known[word], *numbers[n + 1 :]])]
    if not choices:
        raise BadBook("No other word fits here. Change one of its neighbours first, "
                      "or shuffle them all.")
    place, word = _random.choice(choices)
    return [*finds[:n], _find(book, style, n, place, word), *finds[n + 1 :]]


def _find(book: dict, style: str, n: int, place: tuple, word: str) -> dict:
    c, p, at = place
    kind = {"dots": "dot", "gaps": "gap"}.get(style) or ("dot" if n % 2 == 0 else "gap")
    before, after = sentence(book["chapters"][c]["paras"][p], at, len(word))
    return {"c": c, "p": p, "at": at, "word": word, "kind": kind, "riddle": "",
            "before": before, "after": after}


def sentence(para: str, at: int, length: int) -> tuple[str, str]:
    """The sentence around a word, in two halves, cut to a readable size, the word left out."""
    before, after = para[:at], para[at + length :]
    stops = list(re.finditer(r"(?<!\bMr)(?<!\bDr)(?<!\bMrs)(?<!\bM)[.!?…]+[”’\"»]*\s+", before))
    if stops:
        before = before[stops[-1].end() :]
    stop = re.search(r"[.!?…]+[”’\"»]*", after)
    if stop:
        after = after[: stop.end()]
    if len(before) > 110:
        before = "… " + before[-100:].partition(" ")[2]
    if len(after) > 110:
        after = after[:100].rpartition(" ")[0] + " …"
    hidden = re.compile(rf"\b{re.escape(para[at : at + length])}\b", re.I)
    clean = lambda text: hidden.sub("____", text.replace("_", "").replace("\n", " / "))  # noqa: E731
    return clean(before), clean(after)
