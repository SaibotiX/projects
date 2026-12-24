"""The players of the house: a short program without an AI. It knows only which words stand together in the
old dictionary, so it is also the measure of how far one gets in this game without thinking."""

import json
import re
from pathlib import Path


def stem(word):
    return re.sub(r"(ing|ed|es|s|e|y)$", "", word) if len(word) > 4 else word


COUNTS = json.loads(p.read_text()) if (p := Path(__file__).parent / "counts.json").exists() else {}


def ranking(strip):
    """All words the house can think of for this strip, best first."""
    score = {}
    for word in strip:
        for candidate, value in COUNTS.get(stem(word), {}).items():
            score[candidate] = score.get(candidate, 0) + value
    return sorted(score, key=lambda c: (-score[c], c))


def place(word, strip):
    order = ranking(strip)
    return order.index(word) if word in order else 999


def read(strip):
    return (ranking(strip) or ["thing"])[0]


def turn(word, strip, may_stop):
    """None to say stop, or the number of the word it cuts."""
    if may_stop and (len(strip) == 1 or len(strip) < 4 and place(word, strip) > 5):
        return None
    after = [(place(word, strip[:i] + strip[i + 1:]), i) for i in range(len(strip))]
    best, i = min(after)
    return None if may_stop and len(strip) < 4 and best > 12 else i
