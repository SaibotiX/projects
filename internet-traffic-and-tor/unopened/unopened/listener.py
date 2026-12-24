"""The post: guesses from the outside of sealed envelopes. All it gets is what the wire noted, and what anybody can
do: visit the library itself and weigh what comes back."""

import threading

ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789 '-"
MANY = 60  # more possible beginnings than this are not followed


def weight(seen):
    return seen["up"], sum(seen["down"])


class Listener:
    def __init__(self, phone):
        self._phone, self._typed, self._pages, self._lock = phone, {}, {}, threading.Lock()
        self.nothing = weight(phone.suggest("qqqqq")[1])[1]
        self._first = weight(phone.suggest("q")[1])[0]

    def _ask(self, typed):
        """What the library sends for these letters, from the post's own visit."""
        if typed not in self._typed:
            self._typed[typed] = weight(self._phone.suggest(typed)[1])[1]
        return self._typed[typed]

    def pages(self, slugs, step=0):
        """The weight of every page, weighed once."""
        with self._lock:
            if step not in self._pages:
                self._pages[step] = {slug: weight(self._phone.topic(slug, step)[1]) for slug in slugs}
            return self._pages[step]


class Reading:
    """The post follows one search field. It starts a new one when a search begins with one letter."""

    def __init__(self, listener):
        self._listener = listener
        self.steps = []  # for each letter: the beginnings that fit so far, or None where the library knows none

    def hear(self, seen):
        up, down = weight(seen)
        length = up - self._listener._first + 1
        if length <= 0:
            self.steps = []
            return
        if length <= len(self.steps):
            self.steps = self.steps[:length - 1]
        before = self.steps[-1] if self.steps else [""]
        if down == self._listener.nothing or not before:
            self.steps.append([])
            return
        fits = [start + letter for start in before for letter in ALPHABET
                if not (letter == " " and (not start or start.endswith(" "))) and self._listener._ask(start + letter) == down]
        self.steps.append(fits[:MANY])

    def guess(self):
        """The beginnings that fit, and how many letters came after them that the library does not know."""
        known = [step for step in self.steps if step]
        return {"length": len(self.steps), "fits": known[-1] if known else [], "lost": len(self.steps) - len(known)}
