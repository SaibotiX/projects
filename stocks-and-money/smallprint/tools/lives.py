"""Follows every sentence of one company from report to report: first said, reworded, no longer said."""

import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from math import log

from sentences import words

ALIKE = 0.70       # share of common words, rare ones counting more, from which two sentences are one that was reworded
ALIKE_FIGURES = 0.82  # the same for "sales rose by 4% to 12 million", which has the same form every year
STILL_THERE = 0.7  # share of its four-word runs that a report must hold for a sentence to count as still said
MAY = re.compile(r"\b(may|might|could)\b", re.I)
DID = re.compile(r"\b(have|has|had)( (also|previously|already|recently|historically|in the past|from time to time|at times|been|not|since|in some cases),?)*"
                 r" (\w+ed|had|seen|become|been|begun|led|lost|taken|made|found|met|arisen)\b|\bin the past\b|\bhave from time to time\b", re.I)

PAST = re.compile(r"\bin the past\b|\b(previously|already|recently)\b", re.I)


def runs(tokens: list[str]) -> set[int]:
    return {hash(tuple(tokens[i : i + 4])) for i in range(len(tokens) - 3)}


def share(tokens: list[str], report: set[int]) -> float:
    own = runs(tokens)
    return len(own & report) / len(own) if own else 0.0


def came_true(old: str, new: str) -> bool:
    """The rule behind "from could to did": a have or has with a deed came, and a may, might or could went
    or "in the past" was added, as in "has in the past led to, and may in the future lead to"."""
    if not MAY.search(old) or DID.search(old) or not DID.search(new):
        return False
    lost = Counter(words(old)) - Counter(words(new))
    return any(lost[word] for word in ("may", "might", "could")) or bool(PAST.search(new) and not PAST.search(old))


def follow(reports: list[dict]) -> dict:
    """reports: oldest first, each {year, sentences, whole}; whole is the full text with the accounts."""
    texts: list[str] = []            # every wording
    said: list[int] = []             # per wording, the reports that hold it, one bit each
    lives: list[dict] = []           # {born, last, wordings}
    by_key: dict[str, int] = {}      # wording without numbers -> life
    keys: list[str] = []
    order: list[list[int]] = []
    holds = [runs(words(report["whole"])) for report in reports]
    seen_in = Counter(word for report in reports for s in report["sentences"] for word in set(words(s)))
    total = sum(len(report["sentences"]) for report in reports) or 1
    weight = {word: log(1 + total / count) for word, count in seen_in.items()}
    trues = []

    def add(life: int, text: str, key: str, at: int) -> int:
        texts.append(text); said.append(1 << at); keys.append(key)
        lives[life]["w"].append(len(texts) - 1)
        lives[life]["last"] = at
        by_key[key] = life
        return len(texts) - 1

    for at, report in enumerate(reports):
        here, fresh, taken = [], [], set()
        for text in report["sentences"]:
            key = " ".join(words(text))
            life = by_key.get(key)
            if life is None or life in taken:
                fresh.append((len(here), text, key)); here.append(None)
                continue
            taken.add(life)
            old = next(w for w in reversed(lives[life]["w"]) if keys[w] == key)
            if texts[old] == text:
                said[old] |= 1 << at
                if lives[life]["w"][-1] != old:   # an older wording has come back
                    lives[life]["w"].remove(old); lives[life]["w"].append(old)
                lives[life]["last"] = at; here.append(old)
            else:
                here.append(add(life, text, key, at))
        # what stood in the last report and is not here word for word may have been reworded
        waiting = [i for i, life in enumerate(lives) if at - 2 <= life["last"] < at and i not in taken]
        index, bags = defaultdict(list), {}
        for life in waiting:
            bag = Counter(keys[lives[life]["w"][-1]].split()); bags[life] = (bag, sum(weight[w] * n for w, n in bag.items()))
            for word in sorted(bag, key=lambda w: -weight[w])[:14]:
                index[word].append(life)
        pairs = []
        for place, text, key in fresh:
            bag = Counter(key.split()); size = sum(weight[w] * n for w, n in bag.items())
            likely = Counter()
            for word in sorted(bag, key=lambda w: -weight[w])[:14]:
                if len(index[word]) < 400:
                    for life in index[word]:
                        likely[life] += weight[word]
            for life, _ in likely.most_common(8):
                other, other_size = bags[life]
                common = sum(weight[w] * n for w, n in (bag & other).items())
                alike = 2 * common / (size + other_size)
                if alike >= (ALIKE if bag["#"] < 2 else ALIKE_FIGURES):
                    pairs.append((alike, place, life, text, key))
        pairs.sort(key=lambda p: -p[0])
        for alike, place, life, text, key in pairs:
            if here[place] is None and life not in taken:
                before = keys[lives[life]["w"][-1]].split()
                if SequenceMatcher(None, before, key.split(), autojunk=False).ratio() < 0.5:
                    continue
                old = texts[lives[life]["w"][-1]]
                taken.add(life); here[place] = add(life, text, key, at)
                if came_true(old, text):
                    trues.append([life, lives[life]["w"][-2], here[place]])
        for place, text, key in fresh:
            if here[place] is None:
                born, tokens = at, key.split()
                while born and share(tokens, holds[born - 1]) >= STILL_THERE:
                    born -= 1                      # it stood there already, inside a longer sentence or a note
                lives.append({"born": born, "last": at, "w": []})
                here[place] = add(len(lives) - 1, text, key, at)
        for life in waiting:                       # not a sentence of its own any more, but its words are still there
            if life not in taken and lives[life]["last"] == at - 1 and share(keys[lives[life]["w"][-1]].split(), holds[at]) >= STILL_THERE:
                lives[life]["last"] = at; lives[life]["kept"] = 1
        order.append(here)
    # a sentence that is gone may come back later among the notes; then it is not missing
    end = len(reports) - 1
    for life in lives:
        if life["last"] < end:
            tokens = keys[life["w"][-1]].split()
            for later in range(end, life["last"], -1):
                if share(tokens, holds[later]) >= 0.85:
                    life["last"] = later; life["kept"] = 1
                    break
    return {"texts": texts, "said": said, "lives": lives, "order": order, "true": trues}
