"""The book of a page's purse, worked out from signed notes and from what the chain brought in.

Nothing here talks to anyone, so every host that has the same notes comes to the same numbers. A Book never changes: a
new note means a new Book."""

import datetime
import functools

from .page import KEEPERS, SIGNERS

ABSENT, LOST = 3, 14  # days without a proof until a host is replaced; until two of three are given up


def date(day):
    return datetime.date(1970, 1, 1) + datetime.timedelta(days=day)


class Book:
    """purses, slips: Notes. ins: {purse number: [{txid, amount, day, pid}]}, moved coins included.
    haves: Notes saying that a host proved on a day that it keeps the page. left: {host that dropped the page: note}."""

    def __init__(self, terms, purses, slips, ins, haves, day, reserve, left):
        self.rent, self.share, self.day, self.reserve = terms["rent"], terms["rent"] // KEEPERS, day, reserve
        for name in ("within_reach", "owed_since", "keepers_on", "days_proved", "held"):  # asked many times over
            setattr(self, name, functools.cache(getattr(self, name)))
        self._haves, self._hosts, self.left = haves, set(terms["hosts"]), left
        self.purses = self._line(purses)
        self.slips = sorted((s for s in slips if self._counts(s)), key=lambda s: (s.says["day"], s.name))
        self.ins = ins
        moves = {s.says["txid"] for s in self.slips}
        self.gifts = sorted(({**i, "purse": n} for n, all_ in ins.items() for i in all_ if i["txid"] not in moves),
                            key=lambda i: (i["day"], i["txid"]))
        self._paid = [(s.says["since"], s.says["through"]) for s in self.slips if s.says["what"] == "rent"]

    def _line(self, purses):
        """The purses one after the other. A purse counts when all its keepers signed it, and follows another when
        two of the old keepers are in it, or when those that are not had dropped the page or were silent for LOST days."""
        full = [p for p in purses if p.by() >= set(p.says["keepers"]) and len(set(p.says["keepers"])) == KEEPERS]
        line = {}
        for number in sorted({p.says["n"] for p in full}):
            before = line.get(number - 1)
            fit = []
            for p in (p for p in full if p.says["n"] == number):
                shared = set(p.says["keepers"]) & set(before.says["keepers"]) if before else set()
                if number == 1 or len(shared) >= SIGNERS:
                    fit.append((0, p.says["address"], p))
                elif before and shared and self._silent(before.says["keepers"], shared, p.says["day"]):
                    fit.append((1, p.says["address"], p))
            if not fit:
                break
            line[number] = min(fit, key=lambda f: f[:2])[2]
        return line

    def _silent(self, keepers, stayed, day):
        others = set(keepers) - stayed - set(self.left)
        return not any(h.says["host"] in others and day - LOST < h.says["day"] <= day for h in self._haves)

    def _counts(self, slip):
        purse = self.purses.get(slip.says["purse"])
        return bool(purse) and len(slip.by() & set(purse.says["keepers"])) >= SIGNERS

    @property
    def purse(self):
        return self.purses[max(self.purses)] if self.purses else None

    def held(self, number):
        out = sum(s.says["fee"] + sum(t["amount"] for t in s.says["to"]) for s in self.slips if s.says["purse"] == number)
        return sum(i["amount"] for i in self.ins.get(number, [])) - out

    def owed_since(self):
        """While coins are locked the present purse does not answer for the days before it: new gifts are for new days.
        Once the coins are back, the older days are paid from them."""
        left = sum(self.held(n) for n in self.purses)
        return self.purse.says["day"] + 1 if self.purses and left - self.within_reach() > self.reserve else 0

    def keepers_on(self, day):
        """On the day of a change both the old and the new keepers may have proved, so both are named."""
        found = set()
        for number, purse in self.purses.items():
            following = self.purses.get(number + 1)
            if purse.says["day"] <= day and (not following or day <= following.says["day"]):
                found |= set(purse.says["keepers"])
        return found

    def days_proved(self, through):
        """{host: the unpaid days on which another host of the page saw its proof}. A day pays for KEEPERS at most."""
        seen, since = {}, self.owed_since()
        for have in self._haves:
            says, keepers = have.says, self.keepers_on(have.says["day"])
            if (since <= says["day"] <= through and says["awake"] and not any(a <= says["day"] <= b for a, b in self._paid) and says["host"] in keepers
                    and have.by() & (self._hosts - {says["host"]})):
                seen.setdefault(says["day"], set()).add(says["host"])
        earned = {}
        for day, hosts in seen.items():
            for host in sorted(hosts)[:KEEPERS]:
                earned.setdefault(host, []).append(day)
        return {host: sorted(days) for host, days in earned.items()}

    def owed(self):
        """For the days up to yesterday. Today counts tomorrow, so all hosts agree whichever proof came first."""
        return {h: len(d) * self.share for h, d in self.days_proved(self.day - 1).items()}

    def within_reach(self):
        """The coins of the present purse, of older ones that two present keepers can empty, and those between them."""
        if not self.purses:
            return 0
        keepers = set(self.purse.says["keepers"]) | set(self.left)
        reach = sum(self.held(n) for n, p in self.purses.items() if len(keepers & set(p.says["keepers"])) >= SIGNERS)
        arrived = {i["txid"] for all_ in self.ins.values() for i in all_}
        return reach + sum(s.says["to"][0]["amount"] for s in self.slips
                           if s.says["what"] == "move" and s.says["txid"] not in arrived)

    def totals(self):
        gifts, fees = sum(g["amount"] for g in self.gifts), sum(s.says["fee"] for s in self.slips)
        paid = sum(t["amount"] for s in self.slips if s.says["what"] != "move" for t in s.says["to"])
        left = gifts - paid - fees
        return {"in": gifts, "paid": paid, "fees": fees, "left": left, "locked": left - self.within_reach(),
                "owed": sum(self.owed().values()), "reserve": self.reserve}

    def free(self):
        """What is there for coming days: not yet owed, and without the next network fee."""
        return self.within_reach() - sum(self.owed().values()) - self.reserve

    def days_left(self):
        return max(0, self.free() // self.rent)

    def missing(self, host):
        """Days up to yesterday since this host last proved anything, counting only days on which somebody was watching.
        A host that slept itself for a week therefore does not take the others for gone."""
        last = max([h.says["day"] for h in self._haves if h.says["host"] == host]
                   + [p.says["day"] for p in self.purses.values() if host in p.says["keepers"]], default=0)
        return len({h.says["day"] for h in self._haves if last < h.says["day"] < self.day and h.by() - {host}})

    def payday(self):
        """Rent is paid when a month has begun in which it has not been paid, or when the light goes out."""
        days = [d for all_ in self.days_proved(self.day - 1).values() for d in all_]
        if not days:
            return False
        first, today = date(min(days)), date(self.day)
        return (first.year, first.month) != (today.year, today.month) or self.free() < self.rent
