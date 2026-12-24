"""What the door remembers of the flat, and the house rules. A tally, not a diary: for each thing and whom it writes to it
keeps counts, usual hours and the few biggest letters, never the single letters. Of people's phones it keeps only
whether they were awake in the last two days."""

import json
import os
import secrets
import threading
import time

from .book import registrable
from .clock import day, hour

DAYS_KEPT, LINES_KEPT, AWAKE_KEPT = 30, 1500, 2 * 86400
SAME_LETTER = 1.0  # a question for the way and the letter that follows it are one letter
RUN_ENDS = 300  # seconds of silence after which a new run begins
BURST_ENDS, BURST = 120, 10**6  # a pile of letters is over after two quiet minutes; smaller ones are not remembered
FAMILY = (".local", ".lan", ".home", ".internal", ".arpa", ".localdomain", ".fritz.box", ".test", ".invalid")


class House:
    def __init__(self, folder, clock, book):
        self.lock, self.clock, self.book = threading.RLock(), clock, book
        self.changed = threading.Condition(self.lock)
        self.version, self.news, self.cut = 0, [], lambda matches: None
        self._path = folder / "house.json"
        self._dirty = False
        fresh = {"things": {}, "contacts": {}, "rules": [], "lines": [], "count": 0, "addresses": {}, "awake": [],
                 "letters": 0, "refused": 0, "facts": {}}
        self.__dict__.update(fresh | (json.loads(self._path.read_text("utf-8")) if self._path.exists() else {}))
        self._kept = list(fresh)

    # Keeping

    def touch(self, news=None):
        with self.lock:
            self._dirty = True
            self.version += 1
            if news:
                self.news.append(news)
            self.changed.notify_all()

    def save(self):
        with self.lock:
            if not self._dirty:
                return
            text = json.dumps({name: getattr(self, name) for name in self._kept}, ensure_ascii=False)
            self._dirty = False
            fresh = self._path.with_suffix(".new")
            with open(fresh, "w", encoding="utf-8") as file:
                file.write(text)
                file.flush()
                os.fsync(file.fileno())
            os.replace(fresh, self._path)

    # Things

    def thing(self, who, now):
        found = self.things.get(who)
        if not found:
            number = who.split(".")[-1] if "." in who else who[-4:]
            found = self.things[who] = {"id": who, "name": f"Stranger {number}", "kind": "stranger", "number": number, "room": "",
                                        "person": False, "first": now, "last": now, "introduced": False}
            self.touch(("thing", who))
        found["last"] = now
        return found

    def of(self, who):
        return [c for c in self.contacts.values() if c["thing"] == who]

    # Rules

    def rule_for(self, who, name):
        """The rule that forbids this thing this name, or None."""
        party = None
        for rule in self.rules:
            if rule["thing"] != who:
                continue
            if rule["party"] == "*":
                return rule
            if any(name == n or name.endswith("." + n) for n in rule["under"]):
                return rule
            party = party or self.book.who(name)["id"]
            if party == rule["party"]:
                return rule
        return None

    def forbid(self, who, party, text):
        """At once and for good: the rule is on the disk before anybody is told, and open lines are cut."""
        with self.lock:
            under = sorted({n["under"] for c in self.of(who) if c["party"]["id"] == party for n in c["names"].values()})
            rule = {"id": secrets.token_hex(4), "thing": who, "party": party, "under": under, "text": text,
                    "at": self.clock.now(), "tries": 0, "told": False, "before": {k: c["n"] for k, c in self.contacts.items()}}
            self.rules = [r for r in self.rules if (r["thing"], r["party"]) != (who, party)] + [rule]
            self.touch()
            self.save()
            self.cut(lambda thing, name: thing == who and self.rule_for(thing, name) is not None)
            return rule

    def allow(self, number):
        with self.lock:
            gone = [r for r in self.rules if r["id"] == number]
            self.rules = [r for r in self.rules if r["id"] != number]
            self.touch()
            self.save()
            return gone[0] if gone else None

    # What the door tells

    def asks(self, who, name):
        """A thing asks the way to a name. False means: refuse it."""
        if name.endswith(FAMILY) or not registrable(name):
            return True
        with self.lock:
            now = self.clock.now()
            thing = self.thing(who, now)
            if thing["person"]:
                self._awake(who, now)
                return True
            rule = self.rule_for(who, name)
            self._letter(thing, name, now, rule)
            return rule is None

    def leads(self, who, name, through, addresses):
        """The answer came. False if the way leads through somebody who is forbidden."""
        with self.lock:
            now = self.clock.now()
            thing = self.things.get(who)
            if thing and not thing["person"]:
                for other in through:
                    rule = self.rule_for(who, other)
                    if rule:
                        self._letter(thing, name, now, rule)
                        return False
            if not name.endswith(FAMILY):
                for address in addresses:
                    self.addresses.pop(address, None)
                    self.addresses[address] = name
                while len(self.addresses) > 3000:
                    self.addresses.pop(next(iter(self.addresses)))
            return True

    def connects(self, who, address, name=None):
        """A letter wants to pass. Gives the contact it counts for (None for a person's phone), or False: refuse it."""
        with self.lock:
            now = self.clock.now()
            thing = self.thing(who, now)
            thing["passes"] = True
            if thing["person"]:
                self._awake(who, now)
                return None
            name = name or self.addresses.get(address, address)
            rule = self.rule_for(who, name)
            contact = self._letter(thing, name, now, rule)
            if rule:
                if not rule.get("detour"):
                    rule["detour"] = True
                    self.touch(("detour", contact["id"], rule["id"]))
                return False
            return contact["id"], name

    def moved(self, token, up, down):
        """Bytes went through the door, sealed."""
        with self.lock:
            contact = self.contacts.get(token[0])
            if not contact:
                return
            now = self.clock.now()
            for pile in (contact, contact["run"], self._today(contact, now)):
                pile["up"], pile["down"] = pile["up"] + up, pile["down"] + down
            contact["run"]["last"] = contact["last"] = now
            burst = contact.get("burst")
            if not burst or now - burst["last"] > BURST_ENDS:
                self.settle(contact)
                burst = contact["burst"] = {"start": now, "last": now, "up": 0, "name": token[1]}
            burst["last"], burst["up"] = now, burst["up"] + up
            self._dirty = True

    def settle(self, contact):
        """A pile of letters is complete: judge it against the earlier ones, then remember it."""
        burst = contact.pop("burst", None)
        if burst and burst["up"] >= BURST:
            burst["awake"] = self.anyone_awake(burst["start"], burst["last"])
            self.touch(("burst", contact["id"], burst, [dict(b) for b in contact["bursts"]]))
            contact["bursts"] = (contact["bursts"] + [burst])[-12:]

    def _awake(self, who, now):
        mark = [who, int(now // 300) * 300]
        if mark not in self.awake[-20:]:
            self.awake = [m for m in self.awake if m[1] > now - AWAKE_KEPT] + [mark]
            self._dirty = True

    def anyone_awake(self, start, end):
        return any(start - 600 <= moment <= end + 300 for _, moment in self.awake)

    def _today(self, contact, now):
        return contact["days"].setdefault(day(self.clock, now), {"n": 0, "refused": 0, "up": 0, "down": 0})

    def _contact(self, thing, party, now):
        key = f"{thing['id']} {party['id']}"
        if key not in self.contacts:
            self.contacts[key] = {
                "id": key, "thing": thing["id"], "party": party, "names": {}, "first": now, "last": now, "n": 0, "refused": 0,
                "up": 0, "down": 0, "days": {}, "bursts": [], "beats": [], "fine": False, "told": False,
                "run": {"start": now, "last": now, "n": 0, "up": 0, "down": 0}}
            self.touch(("contact", key))
        return self.contacts[key]

    def _letter(self, thing, name, now, rule):
        party = self.book.who(name)
        contact = self._contact(thing, party, now)
        known = contact["names"].setdefault(name, {"under": party["under"], "n": 0, "hours": {}, "times": []})
        if rule:
            if now - contact.get("tried", 0) >= SAME_LETTER:
                contact["tried"] = now
                contact["refused"] += 1
                self._today(contact, now)["refused"] += 1
                self.refused += 1
                rule["tries"] += 1
                self.touch()
            return contact
        if contact["beats"] and now - contact["beats"][-1] < SAME_LETTER and known["n"]:
            return contact
        if now - contact["run"]["last"] > RUN_ENDS:
            contact["run"] = {"start": now, "last": now, "n": 0, "up": 0, "down": 0}
        if self.odd_hour(thing, known, now):
            self.touch(("hour", contact["id"], name, now, list(known["times"])))
        today, now_hour = day(self.clock, now), str(hour(self.clock, now))
        seen = known["hours"].setdefault(now_hour, {"days": 0, "last": ""})
        if seen["last"] != today:
            seen["days"], seen["last"] = seen["days"] + 1, today
        known["n"] += 1
        if not known["times"] or now - known["last"] > 600:
            known["times"] = (known["times"] + [now])[-6:]  # when it began to write, not every letter
        known["last"] = now
        contact["beats"] = (contact["beats"] + [now])[-40:]
        contact["n"] += 1
        contact["run"]["n"] += 1
        contact["run"]["last"] = contact["last"] = now
        self._today(contact, now)["n"] += 1
        self.letters += 1
        for old in sorted(contact["days"])[:-DAYS_KEPT]:
            del contact["days"][old]
        if len(contact["names"]) > 60:
            del contact["names"][min(contact["names"], key=lambda n: contact["names"][n].get("last", 0))]
        self.touch()
        return contact

    def odd_hour(self, thing, known, now):
        """Never within an hour of this time of day, although the door has known the habit for three days."""
        if now - thing["first"] < 3 * 86400 or known["n"] < 2 or len(known["hours"]) > 12:
            return False
        around = {str((hour(self.clock, now) + step) % 24) for step in (-1, 0, 1)}
        return not around & set(known["hours"])

    def regroup(self):
        """A new address book knows more names: sort the contacts again. Rules hold on to names, so none is lost."""
        with self.lock:
            old, self.contacts = self.contacts, {}
            for contact in old.values():
                name = next(iter(contact["names"]), contact["party"]["id"])
                party = self.book.who(name)
                key = f"{contact['thing']} {party['id']}"
                if key in self.contacts:  # two names turned out to be one company
                    kept = self.contacts[key]
                    kept["names"] |= contact["names"]
                    for field in ("n", "refused", "up", "down"):
                        kept[field] += contact[field]
                    kept["first"], kept["last"] = min(kept["first"], contact["first"]), max(kept["last"], contact["last"])
                    kept["fine"], kept["told"] = kept["fine"] and contact["fine"], kept["told"] or contact["told"]
                else:
                    self.contacts[key] = contact | {"id": key, "party": party}
            self.touch()
            self.save()

    # Lines of the chat

    def line(self, who, text, asks=(), alarm=False, at=None):
        with self.lock:
            self.count += 1
            line = {"id": self.count, "who": who, "at": at if at is not None else self.clock.now(),
                    "text": [text] if isinstance(text, str) else text, "asks": list(asks), "alarm": alarm}
            if self.things.get(who, {}).get("kind") == "stranger":
                line["stranger"] = self.things[who]["name"]  # what it said as a stranger stays said by a stranger
            self.lines = (self.lines + [line])[-LINES_KEPT:]
            self.touch()
            return line


def keep_saving(house, every=5):
    while True:
        time.sleep(every)
        house.save()

