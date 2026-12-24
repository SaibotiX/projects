"""The habits of native writers, and what they say about a learner's silence."""

import json
from pathlib import Path

from . import odds
from .structures import STRUCTURES

PATH = Path(__file__).with_name("profile.json")

# A learner's text is compared with two kinds of native text, and a structure is called missing only
# when it would be odd in both: that keeps a habit of the genre from passing as avoidance.
KINDS = {"chat": ("talk", "notes"), "essay": ("notes", "prose")}

STRUCTURE_LIMIT = 1e-3
WORD_LIMIT = 1e-4


def limit(key):
    return WORD_LIMIT if key.startswith("word:") else STRUCTURE_LIMIT


class Profile:
    def __init__(self):
        data = json.loads(PATH.read_text(encoding="utf-8"))
        self.registers, self.examples = data["registers"], data["examples"]
        self.keys = list(self.registers["talk"])

    def judge(self, key, seen, texts):
        """Compares `seen` uses with native habit. `texts` is [(kind, words)], one per session.

        Returns (expected uses, odds of so few, further words of silence that would settle it),
        each taken from the register most favourable to the learner.
        """
        words = sum(n for _, n in texts)
        if not words:
            return 0.0, 1.0, None
        views = {name for kind, _ in texts for name in KINDS[kind]}
        expected, chance, needed = float("inf"), 0.0, 0
        for view in views:
            rate, spread = self.registers[view][key]
            expected = min(expected, rate * words)
            chance = max(chance, odds.few(seen, [n for _, n in texts], rate, spread))
            total = odds.words_to_decide(limit(key), rate, spread, words / len(texts))
            needed = None if total is None or needed is None else max(needed, total - words)
        return expected, chance, needed

    def about(self, key):
        return STRUCTURES[key].about if key in STRUCTURES else f"the word '{key[5:]}'"
