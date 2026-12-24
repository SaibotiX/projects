"""The rules of the supper as a state machine.

It has no clock, network or coins: callers pass the time in, and read what is owed from payouts().
"""

import random
import secrets
from dataclasses import dataclass, field

from . import hand

ROUNDS = 5
FEWEST, MOST = 3, 8
STAKES = (5, 10, 20)
COIN = 10**12

# Seconds. "least" keeps a phase from ending before people have seen it.
PACE = {
    "dark": 20, "dark_least": 4, "slips": 8, "talk": 75, "talk_least": 6, "search": 8,
    "calm": 9, "clash": 25, "after_search": 12,
}


class Refused(Exception):
    """The player asked for something the rules do not allow; the text is for them."""


@dataclass
class Seat:
    name: str
    key: bytes
    address: bytes
    computer: bool = False
    token: str = field(default_factory=lambda: secrets.token_urlsafe(18))
    present: bool = True
    mark: bytes | None = None  # known once shown
    caught: bool = False
    done: bool = False  # has chosen, or wants to go on
    vote: int | None = None  # seat number, or -1 for nobody
    sealed: bytes | None = None
    slip: bytes | None = None


@dataclass
class Loot:
    round: int
    amount: int
    mark: bytes
    address: bytes
    returned: bool = False


class Table:
    def __init__(self, code, stake, pace=None):
        if stake not in STAKES:
            raise Refused("Choose one of the stakes on offer.")
        self.code, self.stake, self.pace = code, stake, PACE | (pace or {})
        self.seats, self.phase, self.ends, self.least = [], "lobby", None, 0
        self.round, self.attempt, self.evening, self.ring = 0, 0, None, []
        self.purse = self.pot = 0
        self.loot, self.talk, self.record = [], [], []
        self.searched = self.payment = self.trouble = None
        self.version = 0

    # Before the first round.

    def sit(self, name, key, address, computer=False):
        name = " ".join(str(name).split())[:18]
        if self.phase != "lobby":
            raise Refused("This supper has already begun.")
        if len(self.seats) >= MOST:
            raise Refused("All eight chairs are taken.")
        if not name:
            raise Refused("Tell the others what to call you.")
        if name.lower() in (seat.name.lower() for seat in self.seats):
            raise Refused(f"Someone called {name} already sits here. Choose another name.")
        if len(address) != hand.ADDRESS_BYTES or not all(
                map(hand.is_key, (key, address[:32], address[32:]))):
            raise Refused("Your browser sent keys that do not work. Reload the page and try again.")
        if key in (seat.key for seat in self.seats):
            raise Refused("You already sit at this table.")
        self.seats.append(Seat(name, key, address, computer))
        self._changed()
        return self.seats[-1]

    def stand_up(self, seat):
        """Leaving before the start frees the chair; later the stake stays on the table."""
        if self.phase == "lobby":
            self.seats.remove(seat)
        elif seat.present and self.phase not in ("settling", "over"):
            seat.present = False
            self._note("away", f"{seat.name} has left the table.")
        self._changed()

    def start(self, seat, now):
        if self.phase != "lobby" or seat is not self.seats[0]:
            raise Refused("Only the host can light the candle, and only once.")
        if len(self.seats) < FEWEST:
            raise Refused("A secret needs at least three at the table.")
        self.evening = hand.evening_context(
            self.code, self.stake, [(s.key, s.address) for s in self.seats])
        self._next_round(now)

    # What players do.

    def choose(self, seat):
        """The player has decided; the table is not told what, nor who it was."""
        if self.phase == "dark":
            seat.done = True

    def go_on(self, seat):
        if self.phase == "calm" and not seat.done:
            seat.done = True
            self._changed()

    def lay_seal(self, seat, attempt, sealed):
        if self.phase == "sealing" and attempt == self.attempt and not seat.sealed:
            seat.sealed = sealed

    def lay_slip(self, seat, attempt, slip, salt):
        if self.phase != "opening" or attempt != self.attempt or seat.slip or not seat.sealed:
            return
        if len(slip) == hand.slip_size(len(self.ring)) and hand.seal(slip, salt) == seat.sealed:
            seat.slip, seat.salt = slip, salt

    def say(self, seat, text):
        text = " ".join(str(text).split())[:280]
        if text and self.phase not in ("dark", "sealing", "opening"):
            self.talk.append({"who": self.seats.index(seat), "text": text, "round": self.round})
            self._changed()

    def point(self, seat, number):
        if self.phase != "talk" or not seat.present:
            raise Refused("Nobody is being accused right now.")
        if number != -1:
            if not 0 <= number < len(self.seats) or self.seats[number] is seat:
                raise Refused("Point at someone else at the table.")
            if self.seats[number].mark:
                raise Refused(f"{self.seats[number].name}'s mark is known, and it is not this one.")
        seat.vote = number
        self._changed()

    def show(self, seat, proof, now):
        """The searched player turns out their pockets; after the last round, anyone may."""
        if self.phase == "search" and self.seats[self.searched] is seat:
            mark = hand.shown_mark(proof, seat.key, self.evening, self.round)
            if mark:
                self.record[-1]["search"] = {"seat": self.searched, "proof": proof.hex()}
                self._settle_search(seat, mark, now)
        elif self.phase == "over" and not seat.mark:
            mark = hand.shown_mark(proof, seat.key, self.evening, hand.CONFESSION)
            if mark:
                seat.mark = mark
                rounds = [str(l.round) for l in self.loot if l.mark == mark]
                self._note("confess", f"{seat.name} proves it: the hand in round {' and '.join(rounds)}"
                           " was theirs." if rounds else
                           f"{seat.name} proves it: they never got away with a purse.")
                self._changed()

    # Time.

    def tick(self, now):
        waiting = [s for s in self.seats if s.present]
        late = self.ends is not None and now >= self.ends
        ready = now >= self.least
        if self.phase == "dark" and (late or ready and all(s.done for s in waiting)):
            self._gather(now)
        elif self.phase == "sealing" and (late or all(s.sealed for s in self._ringed())):
            if not self._drop([s for s in self._ringed() if not s.sealed], now):
                self._enter("opening", now + self.pace["slips"])
        elif self.phase == "opening" and (late or all(s.slip for s in self._ringed())):
            if not self._drop([s for s in self._ringed() if not s.slip], now):
                self._light(now)
        elif self.phase == "talk" and (late or ready and all(s.vote is not None for s in waiting)):
            self._count(now)
        elif self.phase == "search" and late:
            self._settle_search(self.seats[self.searched], None, now)
        elif self.phase == "calm" and (late or all(s.done for s in waiting if not s.computer)):
            self._next_round(now)

    def _ringed(self):
        return [s for s in self.seats if s.key in self.ring]

    def _next_round(self, now):
        everyone_left = sum(s.present for s in self.seats) < FEWEST
        if self.round == ROUNDS or everyone_left:
            self.pot += self.purse + (ROUNDS - self.round) * self._share_of_round()
            self.purse, self.searched = 0, None
            self._enter("settling", None)
            return
        self.round += 1
        self.attempt = 0
        self.purse += self._share_of_round()
        self.searched = None
        self._enter("dark", now + self.pace["dark"], now + self.pace["dark_least"])

    def _share_of_round(self):
        return len(self.seats) * self.stake * COIN // ROUNDS

    def _gather(self, now):
        self.attempt += 1
        self.ring = [s.key for s in self.seats if s.present]
        for seat in self.seats:
            seat.sealed = seat.slip = None
        self._enter("sealing", now + self.pace["slips"])

    def _drop(self, missing, now):
        """Pads cancel only if every slip is there: without one, the rest lay theirs again."""
        for seat in missing:
            seat.present = False
            self._note("away", f"{seat.name} does not answer. Their chair is empty.")
        if missing and sum(s.present for s in self.seats) < FEWEST:
            self._next_round(now)
        elif missing:
            self._gather(now)
        return bool(missing)

    def _light(self, now):
        ringed = self._ringed()
        context = hand.round_context(self.evening, self.round, self.attempt, self.ring)
        found = hand.read_slips([s.slip for s in ringed], self.ring, context)
        self.record.append({
            "round": self.round, "attempt": self.attempt, "what": found["what"],
            "mark": found["mark"].hex() if found["mark"] else None, "note": found["note"],
            "purse": self.purse,
            "ring": [self.seats.index(s) for s in ringed],
            "seals": [s.sealed.hex() for s in ringed], "salts": [s.salt.hex() for s in ringed],
            "slips": [s.slip.hex() for s in ringed],
        })
        if found["note"]:
            self._note("note", found["note"])
        elif found["note"] == "":
            self._note("torn", "Several notes were left in the same spot. They tore each other.")
        amount = self.purse
        if found["what"] == hand.THEFT:
            self.purse = 0
            self.loot.append(Loot(self.round, amount, found["mark"], found["address"]))
            owner = next((s for s in self.seats if s.mark == found["mark"]), None)
            if owner:
                self._note("caught", f"The purse is gone, and everyone knows this mark: {owner.name}!")
                self._catch(owner)
                self._enter("calm", now + self.pace["after_search"])
            else:
                before = [str(l.round) for l in self.loot[:-1] if l.mark == found["mark"]]
                again = f" It is the same hand as in round {' and '.join(before)}." if before else ""
                self._note("theft", "The purse is gone. One of you has it." + again)
                self._enter("talk", now + self.pace["talk"], now + self.pace["talk_least"])
        elif found["what"] == hand.CLASH:
            self._note("clash", "Hands met over the purse! At least two of you reached for it. "
                       "Nobody got it, and it stays on the table.")
            self._enter("calm", now + self.pace["clash"])
        else:
            self.purse = 0
            self.pot += amount
            self._note("quiet", "The purse is still there. It goes into the common pot.")
            self._enter("calm", now + self.pace["calm"])

    def _count(self, now):
        votes = [s.vote for s in self.seats if s.present and s.vote not in (None, -1)]
        tally = sorted(((votes.count(n), n) for n in set(votes)), reverse=True)
        if not tally or tally[0][0] < 2 or len(tally) > 1 and tally[1][0] == tally[0][0]:
            self._note("tie", "The table cannot agree. Nobody is searched.")
            self._enter("calm", now + self.pace["calm"])
            return
        self.searched = tally[0][1]
        self._note("search", f"{self.seats[self.searched].name}, turn out your pockets.")
        self._enter("search", now + self.pace["search"])

    def _settle_search(self, seat, mark, now):
        seat.mark = mark
        if mark is None:
            self._note("caught", f"{seat.name} refuses to be searched. That counts as guilty.")
            seat.caught, self.loot[-1].returned = True, True
            self._sort_money()
        elif any(l.mark == mark for l in self.loot):
            self._note("caught", f"The mark fits. {seat.name} is the thief!")
            self._catch(seat)
        else:
            self._note("clean", f"{seat.name} is clean, and will stay so: this mark is known now.")
        self._enter("calm", now + self.pace["after_search"])

    def _catch(self, seat):
        seat.caught = True
        for loot in self.loot:
            loot.returned |= loot.mark == seat.mark
        self._sort_money()

    def _sort_money(self):
        """The pot is whatever was laid out so far and is neither in the purse nor stolen."""
        laid = self.round * self._share_of_round()
        self.pot = laid - self.purse - sum(l.amount for l in self.loot if not l.returned)

    def payouts(self):
        """(address, amount) for every payment of the evening, in an order that says nothing."""
        sharing = [s for s in self.seats if not s.caught] or self.seats
        share, rest = divmod(self.pot, len(sharing))
        owed = [(s.address, share + (i < rest)) for i, s in enumerate(sharing)]
        owed += [(l.address, l.amount) for l in self.loot if not l.returned]
        owed = [(address, amount) for address, amount in owed if amount]
        random.SystemRandom().shuffle(owed)
        return owed

    def paid(self, payment):
        self.payment = payment
        self._note("over", "Supper is over. All coins left in one transaction.")
        self._enter("over", None)

    # What everybody may see.

    def _enter(self, phase, ends, least=0):
        self.phase, self.ends, self.least = phase, ends, least
        if phase not in ("sealing", "opening"):
            for seat in self.seats:
                seat.done, seat.vote = False, None
        self._changed()

    def _note(self, kind, text):
        self.talk.append({"kind": kind, "text": text, "round": self.round})

    def _changed(self):
        self.version += 1

    def view(self, now):
        sharing = sum(not s.caught for s in self.seats) or len(self.seats)
        return {
            "code": self.code, "stake": self.stake, "phase": self.phase, "round": self.round,
            "rounds": ROUNDS, "attempt": self.attempt, "lit": len(self.record),
            "left": None if self.ends is None else max(0, round(self.ends - now, 1)),
            "evening": self.evening.hex() if self.evening else None,
            "purse": self.purse, "pot": self.pot, "share": self.pot // sharing,
            "searched": self.searched, "talk": self.talk[-150:], "trouble": self.trouble,
            "ring": [i for i, s in enumerate(self.seats) if s.key in self.ring],
            "seats": [{
                "name": s.name, "key": s.key.hex(), "address": s.address.hex(),
                "computer": s.computer, "present": s.present, "caught": s.caught,
                "mark": s.mark.hex() if s.mark else None, "vote": s.vote,
            } for s in self.seats],
            "loot": [{"round": l.round, "amount": l.amount, "mark": l.mark.hex(),
                      "returned": l.returned} for l in self.loot],
            "payment": self.payment,
        }
