"""The rule of work: what happens in a town, and who has to find out what from whom.

Everything follows from the ledger so far and from the secret number of the talk, so anybody can
work it out again afterwards and nobody could know it before.
"""

import copy
import hashlib
import unicodedata

from . import lexicon as lex
from .tongue import words

FOUNDERS, TALKS_A_DAY = 12, 6
WEEK = list(lex.DAYS)
SLOTS = {"fetch": ("day", "hour", "place", "gift"), "amends": ("day", "hour", "place", "gift"),
         "trace": ("who", "place", "day", "who2", "place2", "day2"), "riddle": ("who", "hour", "clue")}


class Dice:
    """Chance that is the same on every machine: SHA-256 of the seed and a counter."""

    def __init__(self, seed):
        self.seed, self.n = seed, 0

    def below(self, n):
        self.n += 1
        return int.from_bytes(hashlib.sha256(f"{self.seed}:{self.n}".encode()).digest()[:8], "big") % n

    def pick(self, items):
        return items[self.below(len(items))]

    def draw(self, items, n):
        items = list(items)
        return [items.pop(self.below(len(items))) for _ in range(n)]


def kind_of(slot):
    return slot.rstrip("2")


def plain(name):
    return "".join(c for c in unicodedata.normalize("NFD", name.lower()) if c.isascii() and c.isalpha())


class Town:
    def __init__(self, lang):
        self.lang, self.talks = lang, 0
        self.people, self.holder, self.dates, self.quests, self.diary = {}, {}, [], [], []
        dice = Dice("town " + lang)
        for _ in range(FOUNDERS):
            self.move_in(dice, None)
        for thing in lex.THINGS:
            self.holder[thing] = dice.pick(list(self.people))

    @property
    def day(self):
        return self.talks // TALKS_A_DAY

    def move_in(self, dice, miner):
        n = len(self.people)
        first, last = lex.FIRST[self.lang].split(), lex.LAST[self.lang].split()
        name, family = first[n % len(first)], last[(n + n // len(first)) % len(last)]
        key = plain(name) + (str(n // len(first) + 1) if n >= len(first) else "")
        self.people[key] = {"name": name, "family": family, "job": dice.pick(lex.JOBS), "miner": miner, "day": self.day}
        return key

    def name(self, who):
        return self.people[who]["name"]

    def busy_dates(self, who):
        return {(d["day"], d["hour"]) for d in self.dates if who in d["who"]}

    # -- a new talk -------------------------------------------------------------------------------

    def situation(self, seed, busy):
        """What the next talk is about, with the private half of each speaker, or None if all are busy."""
        dice, busy = Dice(seed), set(busy)
        free = [p for p in self.people if p not in busy]
        for q in self.quests:
            if q["a"] in free and q["b"] in free and q.get("thing") not in busy:
                return self._meeting(dice, q)
        if len(free) < 2:
            return None
        a, b = dice.draw(free, 2)
        lost = [t for t in self.holder if t not in busy and self.holder[t] not in (a, b)]
        if len(lost) >= 2 and dice.below(5) < 3:
            return self._trace(dice, a, b, *dice.draw(lost, 2))
        return self._riddle(dice, a, b)

    def _start(self, dice, kind, a, b, truth, **more):
        level = 1 + dice.below(3)
        colour = [{"mood": m, "passing": p} for m, p in zip(dice.draw(lex.MOODS, 2), dice.draw(lex.PASSING, 2))]
        return {"kind": kind, "a": a, "b": b, "level": level, "truth": truth, "colour": colour, **more}

    @staticmethod
    def _halves(dice, options, right, each):
        """Two sets of possible answers that have only the right one in common."""
        rest = dice.draw([o for o in options if o != right], 2 * (each - 1))
        halves = [sorted([right] + rest[i::2], key=options.index) for i in (0, 1)]
        return halves

    def _meeting(self, dice, q):
        taken = self.busy_dates(q["a"]) | self.busy_dates(q["b"])
        slots = [(d, h) for d in range(self.day + 1, self.day + 7) for h in lex.HOURS if (d, h) not in taken]
        right = dice.pick(slots)
        near = [s for s in slots if s != right and (s[0] == right[0] or s[1] == right[1])]
        far = [s for s in slots if s[0] != right[0] and s[1] != right[1]]
        others = dice.draw(near, 6) + dice.draw(far, 6)
        times = [sorted([right] + others[i::2]) for i in (0, 1)]
        place, gift = dice.pick(list(lex.PLACES)), dice.pick(list(lex.GIFTS))
        places = self._halves(dice, list(lex.PLACES), place, 5)
        gifts = self._halves(dice, list(lex.GIFTS), gift, 5)
        halves = [{"times": [[WEEK[d % 7], h] for d, h in times[i]], "places": places[i], "gifts": gifts[i]} for i in (0, 1)]
        truth = {"day": WEEK[right[0] % 7], "hour": right[1], "place": place, "gift": gift}
        extra = {k: q[k] for k in ("thing", "event") if k in q}
        return self._start(dice, q["kind"], q["a"], q["b"], truth, halves=halves, date=right[0], quest=q["id"], **extra)

    def _trace(self, dice, a, b, thing, thing2):
        spots = [{"who": self.holder[t], "place": dice.pick(list(lex.PLACES)), "day": dice.pick(WEEK)} for t in (thing, thing2)]
        truth = {**spots[0], **{k + "2": v for k, v in spots[1].items()}}
        return self._start(dice, "trace", a, b, truth, thing=thing, thing2=thing2,
                           halves=[{"knows": spots[1]}, {"knows": spots[0]}])

    def _riddle(self, dice, a, b):
        victim, *suspects = dice.draw([p for p in self.people if p not in (a, b)], 10)
        truth = {"who": dice.pick(suspects), "hour": dice.pick(list(lex.HOURS)), "clue": dice.pick(list(lex.CLUES))}
        who = self._halves(dice, suspects, truth["who"], 5)
        hour = self._halves(dice, list(lex.HOURS), truth["hour"], 4)
        clue = self._halves(dice, list(lex.CLUES), truth["clue"], 4)
        return self._start(dice, "riddle", a, b, truth, event=dice.pick(list(lex.EVENTS)), suspects=suspects, victim=victim,
                           halves=[{"who": who[i], "hours": hour[i], "clues": clue[i]} for i in (0, 1)])

    # -- what a finished talk changes -------------------------------------------------------------

    def settle(self, s, height, voices):
        """Applies a finished talk; voices are the miners who earned a share, newcomers move in."""
        self.talks += 1
        a, b, truth = s["a"], s["b"], s["truth"]
        entry = {"block": height, "day": self.day, "kind": s["kind"], "a": a, "b": b, "truth": truth,
                 **{k: s[k] for k in ("thing", "thing2", "event", "victim") if k in s}}
        self.dates = [d for d in self.dates if d["day"] > self.day]
        if s["kind"] in ("fetch", "amends"):
            self.quests = [q for q in self.quests if q["id"] != s["quest"]]
            self.dates.append({"day": s["date"], "hour": truth["hour"], "place": truth["place"], "who": [a, b], "block": height})
            if s["kind"] == "fetch":
                entry["from"] = self.holder[s["thing"]]
                self.holder[s["thing"]] = a
                self.quests = [q for q in self.quests if q.get("thing") != s["thing"]]
        elif s["kind"] == "trace":
            for i, (who, thing) in enumerate(((a, s["thing"]), (b, s["thing2"]))):
                if not any(q.get("thing") == thing for q in self.quests):
                    self.quests.append({"id": f"{height}.{i}", "kind": "fetch", "a": who, "b": self.holder[thing], "thing": thing})
        else:
            self.quests.append({"id": f"{height}.0", "kind": "amends", "a": truth["who"], "b": s["victim"], "event": s["event"]})
        self.diary.append(entry)
        for miner in voices:
            self.move_in(Dice(f"{height} {miner}"), miner)

    def copy(self):
        new = copy.copy(self)
        new.people, new.holder = dict(self.people), dict(self.holder)
        new.dates, new.quests, new.diary = list(self.dates), list(self.quests), self.diary[-60:]
        return new

    # -- what a speaker and a listener are shown --------------------------------------------------

    def person(self, who):
        p = self.people[who]
        return {"id": who, "name": p["name"], "job": p["job"]}

    def options(self, s):
        """Every answer that can be given, slot by slot, with the words that say it."""
        table = {"day": WEEK, "hour": list(lex.HOURS), "place": list(lex.PLACES), "gift": list(lex.GIFTS), "clue": list(lex.CLUES)}
        out = {}
        for slot in SLOTS[s["kind"]]:
            kind = kind_of(slot)
            if kind == "who":
                out[slot] = {p: [self.name(p)] for p in s.get("suspects") or self.people}
            else:
                out[slot] = {code: lex.said(kind, code, self.lang) for code in table[kind]}
        return out

    def free_words(self, s, options):
        """Words that never count as rare: the names in play, the answers, and the things talked about."""
        ways = [way for table in options.values() for some in table.values() for way in some]
        ways += [self.name(s[k]) for k in ("a", "b", "victim") if k in s]
        ways += [way for k in ("thing", "thing2") if k in s for way in lex.said("thing", s[k], self.lang)]
        ways += lex.said("event", s["event"], self.lang) if "event" in s else []
        return tuple(sorted({w for way in ways for w in words(way)}))

    def question(self, s):
        a, b = self.name(s["a"]), self.name(s["b"])
        if s["kind"] == "fetch":
            return (f"{a} would like to borrow the {s['thing']} from {b}. On which day, at what hour and where do they meet, "
                    f"and what does {a} bring as a thank-you?")
        if s["kind"] == "amends":
            return (f"It was {a}: {s['event']}. {b} had the trouble with it, and {a} wants to make it good. On which day, at "
                    f"what hour and where do they meet, and what does {a} bring?")
        if s["kind"] == "trace":
            return (f"{a} is looking for the {s['thing']}, {b} for the {s['thing2']}, and each knows about the other's. Who has "
                    f"the {s['thing']}, at which place is that person to be found, and on which day (who, place, day)? And the "
                    f"same for the {s['thing2']} (who2, place2, day2)?")
        return (f"Something has happened: {s['event']}. {a} and {b} each know a part. Who was it, at what hour, "
                f"and which object was left behind?")

    def sheet(self, s, role):
        """The private half of one speaker, in words and as data."""
        i = "ab".index(role)
        me, other, half = s["a" if i == 0 else "b"], s["b" if i == 0 else "a"], s["halves"][i]
        mine, partner = self.person(me), self.person(other)
        if s["kind"] in ("fetch", "amends"):
            brings = "you could bring" if i == 0 else "you would be glad of"
            secret = {"times when you can": half["times"], "places that suit you": half["places"], f"gifts {brings}": half["gifts"]}
            task = "Exactly one time, one place and one gift suit both of you. Find them together. Nothing else will do."
        elif s["kind"] == "trace":
            own, theirs = (s["thing"], s["thing2"]) if i == 0 else (s["thing2"], s["thing"])
            k = half["knows"]
            secret = {f"what you know about the {theirs}": {"who has it": k["who"], "place where that person is to be found": k["place"], "day": k["day"]}}
            task = (f"You are looking for the {own}. Find out who has it, where that person is to be found and on which day; "
                    f"and tell what you know about the {theirs}, which {partner['name']} is looking for. Do not recite: let it be asked for.")
        else:
            secret = {"people it may have been, as far as you know": half["who"], "hours at which it may have been": half["hours"],
                      "objects that may have been left behind": half["clues"]}
            task = ("Whoever is not on your list you can rule out: say why, invent a harmless reason (where that person was, what "
                    "you did at that hour), but never that it had or had not happened yet by some hour. Exactly one person, one hour and "
                    "one object are possible for both of you. Find them together.")
        recent = [self.tell(e) for e in self.diary[::-1] if {me, other} & {e["a"], e["b"], e["truth"].get("who")}][:3]
        return {"you": mine, "you talk to": partner, "about": self.question(s), "your task": task, "only you know": secret,
                "colour, if it fits": {"you": s["colour"][i]["mood"], "in passing you may mention": s["colour"][i]["passing"]},
                "what happened before in town": recent}

    def tell(self, e, link=lambda text, entry: text):
        """One sentence in English about a finished talk."""
        a, b, t = self.name(e["a"]), self.name(e["b"]), e["truth"]
        when = lambda: f"{DAY_NAMES[t['day']]} at {clock(t['hour'])}"
        if e["kind"] == "fetch":
            return f"{a} got the {e['thing']} from {b}, {when()}, {at(t['place'])}, for {t['gift']}."
        if e["kind"] == "amends":
            return f"{a} made it good with {b} that {e['event']}: {when()}, {at(t['place'])}, with {t['gift']}."
        if e["kind"] == "trace":
            return f"{a} learned from {b} that {self.name(t['who'])} has the {e['thing']}, and {b} that {self.name(t['who2'])} has the {e['thing2']}."
        return f"{a} and {b} worked out that it was {self.name(t['who'])}: {e['event']}, at {clock(t['hour'])}; the {t['clue']} gave it away."


DAY_NAMES = dict(zip(WEEK, ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")))


def clock(hour):
    return "noon" if hour == 12 else f"{hour} in the morning" if hour < 12 else f"{hour - 12} in the {'afternoon' if hour < 18 else 'evening'}"


def at(place):
    return ("on" if place == "bridge" else "in" if place == "park" else "at") + " the " + place
