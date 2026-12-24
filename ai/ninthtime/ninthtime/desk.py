"""One person's work: the history while it is loaded (memory only), and the cards they made (kept)."""

import json
import os
import threading
import time
import uuid

from . import example, measures, pages, sources, things

PLACES = ["Kitchen", "Desk", "Hall", "Workshop", "Bookmark"]
ORDER = ["questions", "measures", "words", "pages"]


class Refused(Exception):
    """Its text is shown to the person."""


class Desk:
    def __init__(self, path=None):
        self.path = path
        self.lock = threading.RLock()
        self.saved = {"cards": [], "hidden": [], "turned": []}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.saved = json.load(f)
        self.events, self.read_from = [], []
        self.things, self.found = [], []

    def now(self):
        return time.time()

    def save(self):
        if self.path:
            with open(self.path + ".new", "w", encoding="utf-8") as f:
                json.dump(self.saved, f, ensure_ascii=False, indent=1)
            os.replace(self.path + ".new", self.path)

    # ---- history

    def add(self, events, name):
        with self.lock:
            # Two profiles or an old and a new export overlap; the same moment counts once.
            self.events = list(set(self.events) | set(events))
            self.read_from = [r for r in self.read_from if r["name"] != name]
            first = min((e.t for e in events), default=None)
            self.read_from.append({"name": name, "count": len(events), "first": first})
            self.sort_out()

    def sort_out(self):
        self.things = things.gather(self.events)
        self.found = things.forgotten(self.things)

    def forget(self):
        with self.lock:
            self.events, self.read_from, self.things, self.found = [], [], [], []

    def coverage(self):
        span = {}
        for e in self.events:
            a, b = span.get(e.source, (e.t, e.t))
            span[e.source] = (min(a, e.t), max(b, e.t))
        return span

    # ---- what the page shows

    def state(self):
        with self.lock:
            hidden, turned = set(self.saved["hidden"]), set(self.saved["turned"])
            carded = {s: c["id"] for c in self.saved["cards"] for s in c["sigs"]}
            listed = []
            for t in self.found:
                if t.sigs & hidden:
                    continue
                row = {"id": t.id, "times": len(t.days), "returns": t.returns}
                if t.covered and not t.sigs & turned:
                    listed.append(row | {"group": "covered"})
                    continue
                ladder = self._ladder(t) if t.kind == "measure" else None
                card = next((carded[s] for s in t.sigs if s in carded), None)
                listed.append(row | {
                    "group": t.group, "days": [d - 719163 for d in t.days],
                    "label": f"{ladder['a']} in {ladder['b']}" if ladder else t.label,
                    "gap": round(t.gap), "page": t.page, "card": card,
                    "wordings": sorted({e.text for e in t.events} - {t.label})[:6],
                    "context": self._context(t),
                    "ladder": ladder})
            span = self.coverage()
            cards = [c | {"verdict": things.verdict(c, self.things, span, self.now())
                          if c["hung"] and not c["learned"] else None} for c in self.saved["cards"]]
            searches = sum(t.kind in ("ask", "measure") for t in self.things)
            return {"now": self.now(), "read": self.read_from, "things": listed, "cards": cards,
                    "places": PLACES, "events": len(self.events), "asked": searches,
                    "hidden": sum(bool(t.sigs & hidden) for t in self.found)}

    @staticmethod
    def _context(t):
        if t.kind != "word":
            return ""
        said = [e.context for e in t.events if e.context]
        return min(said, key=len) if said else ""

    @staticmethod
    def _ladder(t):
        return measures.ladder([p for e in t.events for p in [measures.parse(e.text)] if p])

    def _thing(self, id):
        for t in self.found:
            if t.id == id:
                return t
        raise Refused("That is no longer in the list. Reload the page.")

    def _card(self, id):
        for c in self.saved["cards"]:
            if c["id"] == id:
                return c
        raise Refused("That card is gone. Reload the page.")

    # ---- what the person does

    def suggest(self, id):
        with self.lock:
            t = self._thing(id)
            texts = {e.text for e in t.events}
            said = [e.context for e in t.events if e.kind == "ask" and e.context]
            page = t.page
        if said:
            return {"from": "what the AI answered last time", "lines": pages.from_text(said[-1], texts)}
        if not page:
            raise Refused("Your history does not say where you found the answer. Write it yourself.")
        try:
            return {"from": page, "lines": pages.from_html(pages.fetch(page), texts, t.kind == "word")}
        except pages.NoPage as e:
            raise Refused(str(e)) from None

    def hide(self, id):
        with self.lock:
            self.saved["hidden"] += sorted(self._thing(id).sigs)
            self.save()

    def unhide(self):
        with self.lock:
            self.saved["hidden"] = []
            self.save()

    def turn(self, id):
        with self.lock:
            self.saved["turned"] += sorted(self._thing(id).sigs)
            self.save()

    def write(self, id, question, answer, place):
        """id names a thing in the list, or a card already made."""
        if place not in PLACES:
            raise Refused("Choose where the sheet will hang.")
        with self.lock:
            card = next((c for c in self.saved["cards"] if c["id"] == id), None)
            t = None if card else self._thing(id)
            ladder = card["ladder"] if card else self._ladder(t) if t.kind == "measure" else None
            question, answer = question.strip()[:200], answer.strip()[:600]
            if not question or not (answer or ladder):
                raise Refused("Write the answer first. One short line is best.")
            if card:
                changed = (card["question"], card["answer"], card["place"]) != (question, answer, place)
                card |= {"question": question, "answer": answer, "place": place, "learned": None}
                if changed:
                    card["hung"] = None
            else:
                card = {"id": uuid.uuid4().hex[:12], "question": question, "answer": answer,
                        "place": place, "kind": t.kind, "ladder": ladder, "context": self._context(t),
                        "times": len(t.days), "gap": t.gap, "sigs": sorted(t.sigs),
                        "sources": sorted({e.source for e in t.events}), "hung": None, "learned": None}
                self.saved["cards"].append(card)
            self.save()

    def remove(self, id):
        with self.lock:
            self.saved["cards"].remove(self._card(id))
            self.save()

    def hang(self, place):
        with self.lock:
            for c in self.saved["cards"]:
                if c["place"] == place and not c["learned"] and not c["hung"]:
                    c["hung"] = self.now()
            self.save()

    def learned(self, id):
        with self.lock:
            self._card(id)["learned"] = self.now()
            self.save()


class ExampleDesk(Desk):
    """Nora's. Nothing of it is saved; her calendar can be moved ten weeks on, once."""

    def __init__(self):
        super().__init__()
        self.start, self.later = time.time(), 0
        self.live()

    def now(self):
        return self.start + self.later * example.DAY + 120

    def live(self):
        hung = {s for c in self.saved["cards"] if c["hung"] for s in c["sigs"]}
        with sources.private_folder() as folder:
            files = example.write_files(folder, self.start, self.later, hung)
            self.events, self.read_from = [], []
            for path, name in zip(files, ("Firefox", "Kindle", "ChatGPT")):
                self.add(sources.read(path), name)

    def wait(self):
        with self.lock:
            if not any(c["hung"] for c in self.saved["cards"]):
                raise Refused("First hang a sheet: make a card, open Your sheets, press “It hangs now”.")
            if self.later:
                raise Refused("Nora's story ends here. Start it again from the first page.")
            self.later = 70
            self.live()

    def state(self):
        return super().state() | {"example": True, "later": self.later}
