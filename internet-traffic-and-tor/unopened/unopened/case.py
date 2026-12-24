"""Today's stranger: somebody follows links through the library for an evening. The library rounds its answers, so one
envelope alone fits dozens of pages; but people follow links, and only one chain of pages fits them all."""

import random
import threading

from .listener import weight

STEP, LETTERS = 64, 5


class Cases:
    def __init__(self, shelf, listener, phone):
        self._topics, self._listener, self._phone = shelf.topics, listener, phone
        self._made, self._lock = {}, threading.Lock()

    def notebook(self):
        """All that the post knows before the evening: every page with its rounded weight and its links."""
        pages = self._listener.pages(self._topics, STEP)
        return [[slug, self._topics[slug]["title"], pages[slug][1], self._topics[slug]["next"]] for slug in self._topics]

    def chains(self, weights):
        """All chains of linked pages that have these weights."""
        pages = self._listener.pages(self._topics, STEP)
        chains = [[slug] for slug in self._topics if pages[slug][1] == weights[0]]
        for heavy in weights[1:]:
            chains = [[*chain, slug] for chain in chains for slug in self._topics[chain[-1]]["next"]
                      if pages[slug][1] == heavy and slug not in chain]
        return chains

    def evening(self, number):
        """The stranger of that number: the envelopes as the wire noted them, and the pages behind them."""
        with self._lock:
            if number not in self._made:
                self._made[number] = self._walk(random.Random(f"evening {number}"))
            while len(self._made) > 50:
                self._made.pop(next(iter(self._made)))
            return self._made[number]

    def _walk(self, chance):
        slugs, pages = list(self._topics), self._listener.pages(self._topics, STEP)
        while True:
            walk = [chance.choice(slugs)]
            while len(walk) < LETTERS and (on := [s for s in self._topics[walk[-1]]["next"] if s not in walk]):
                walk.append(chance.choice(on))
            if len(walk) < LETTERS or len(self.chains([pages[s][1] for s in walk])) != 1:
                continue
            clock, letters = chance.randrange(20 * 60, 22 * 60) * 60, []
            for slug in walk:
                letters.append({"clock": f"{clock // 3600:02}:{clock // 60 % 60:02}", "weight": weight(self._phone.topic(slug, STEP)[1])[1]})
                clock += chance.randrange(70, 420)
            return {"letters": letters, "walk": walk}
