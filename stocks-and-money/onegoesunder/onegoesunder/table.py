"""One table: four seats, one ring of companies, and what happens when somebody is slow or gone."""

import json

from . import house, rules

TURN_SECONDS = 60
ASK_SECONDS = 120
WHY_LENGTH = 200


class Refused(Exception):
    """The move does not count; the text says why and what to do instead."""


def clean(text, length):
    """One line of plain text, without control characters or marks that turn or hide writing."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())[:length]


class Table:
    """seats: [{"name", "kind": "ai" | "hand" | "house"}]. Time is given from outside."""

    def __init__(self, number, seed, fleet, seats, now, friends=False):
        self.number, self.seed, self.lock, self.fleet = number, seed, rules.seal(seed), fleet
        self.seats = [dict(seat, away=False) for seat in seats]
        self.friends = friends
        self.turns = [rules.house_turn(seed, i) if seat["kind"] == "house" else None
                      for i, seat in enumerate(self.seats)]
        self.round = None
        self.moves, self.whys = {}, []
        self.missed = [0] * rules.SEATS
        self.deadline = now + TURN_SECONDS

    @property
    def over(self):
        return self.round is not None and self.round.over

    @property
    def step(self):
        return len(self.round.steps) + 1 if self.round else 0

    def turn(self, seat, by, now):
        if self.turns[seat] is not None:
            if self.turns[seat] == by:
                return
            raise Refused(f"You have already turned the ring by {self.turns[seat]}.")
        if not 1 <= by <= rules.BOATS:
            raise Refused(f"Turn the ring by a whole number from 1 to {rules.BOATS}.")
        self.turns[seat] = by
        self._deal_if_ready(now)

    def _deal_if_ready(self, now):
        if None not in self.turns:
            self.start, place, self.papers, told = self.fleet.cast(self.seed, self.turns)
            self.companies = [json.loads(paper["text"]) for paper in self.papers]
            self.round = rules.Round(self.seed, place, told)
            self.deadline = now + ASK_SECONDS

    def ask(self, seat, step, price, company, why, now):
        if self.round is None:
            raise Refused("The ring has not been turned by everybody yet.")
        if self.over:
            raise Refused("This round is over.")
        if self.seats[seat]["away"]:
            raise Refused("You were silent too often, so the house plays this round to its end for "
                          "you. What it wins or loses is yours. You can sit down again afterwards.")
        if step != self.step:
            raise Refused(f"That was for step {step}; the table is at step {self.step}.")
        if seat in self.moves:
            raise Refused("Your price for this step is written down and cannot be changed.")
        if not 0 <= price <= rules.MOST:
            raise Refused(f"Ask a whole number of coins from 0 to {rules.MOST}.")
        if company not in self.round.left:
            raise Refused("That company is not in the harbour. Left are: "
                          + ", ".join(map(str, self.round.left)) + ".")
        self.moves[seat] = (price, company, clean(why, WHY_LENGTH), False)
        self.missed[seat] = 0
        self._stand_if_ready(now)

    def waits_for(self, seat):
        if self.round is None:
            return self.turns[seat] is None
        return (not self.over and self.seats[seat]["kind"] != "house"
                and not self.seats[seat]["away"] and seat not in self.moves)

    def _house(self, seat, name):
        return (*house.move(name, self.round, seat, self.companies), "", True)

    def _stand_if_ready(self, now):
        while not self.over and not any(self.waits_for(seat) for seat in range(rules.SEATS)):
            for seat in range(rules.SEATS):
                if seat not in self.moves:
                    self.moves[seat] = self._house(seat, self.seats[seat]["name"])
            moves = [self.moves[seat] for seat in range(rules.SEATS)]
            happened = self.round.stand([move[:2] for move in moves])
            happened["wanted"] = [move[1] for move in moves]
            happened["house"] = [move[3] for move in moves]
            self.whys.append([move[2] for move in moves])
            self.moves = {}
            self.deadline = now + ASK_SECONDS

    def tick(self, now):
        """Somebody was silent for too long: the house moves for them. True if anything changed."""
        if self.over or now < self.deadline:
            return False
        if self.round is None:
            for seat, by in enumerate(self.turns):
                if by is None:
                    self.turns[seat] = rules.house_turn(self.seed, seat)
            self._deal_if_ready(now)
            return True
        for seat in range(rules.SEATS):
            if self.waits_for(seat):
                self.missed[seat] += 1
                self.seats[seat]["away"] = self.missed[seat] >= 2
                self.moves[seat] = self._house(seat, "House plain")
        self._stand_if_ready(now)
        return True

    def view(self, seat=None):
        """What may be seen now: before the end only what lies open. A seat also sees what the lot
        told it, and its own reasons."""
        shown = {"number": self.number, "lock": self.lock, "seats": self.seats, "seat": seat,
                 "friends": self.friends, "over": self.over, "dealt": self.round is not None,
                 "turns": self.turns, "steps": []}
        if self.round is None:
            shown["turns"] = [by if self.seats[i]["kind"] == "house" or i == seat else None
                              for i, by in enumerate(self.turns)]
            return shown
        shown["books"] = [{"trade": c["trade"], **c["figures"]} for c in self.companies]
        shown["names"] = [{k: c[k] for k in ("name", "year", "under")}
                          if self.over or place not in self.round.left else None
                          for place, c in enumerate(self.companies, 1)]
        for step, whys in zip(self.round.steps, self.whys):
            if not self.over:
                whys = [why if i == seat else "" for i, why in enumerate(whys)]
                step = {key: value for key, value in step.items() if key != "wanted"}
            shown["steps"].append(dict(step, why=whys))
        if seat is not None:
            place = self.round.told[seat]
            shown["mine"] = {"boat": place, "under": place == self.round.under}
        if self.over:
            shown.update(seed=self.seed, start=self.start, under=self.round.under,
                         told=self.round.told, papers=self.papers, winner=self.round.winner())
        return shown
