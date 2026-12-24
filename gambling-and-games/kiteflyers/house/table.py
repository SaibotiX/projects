"""The rules of one table. No clock, no network and no thread of its own: whoever calls brings the time.

A person or a computer player does something with `act`; `tick` ends what took too long; `view` is what one
seat may know. The house never sees whether two cheques are written on the same coin until they are handed
in: a cheque travels in a sealed letter, and only its number (a transaction hash) is told to the table.
"""

import hashlib
import secrets
from collections import Counter

from . import cheque

SEATS = 4
DAYS = 3
ROUNDS = 2                 # turns that each player has on one day
COINS = 4                  # coins each brings to write cheques on; four times four fill a Monero ring
PLEDGE = 2                 # lost to those who prove that one coin was promised twice
PRIZES = (5, 2, 1, 0)      # paid from the two coins that each player puts in for them
GOODS = ("tea", "silk", "salt", "amber", "oranges")
OF_EACH = 7                # cards of each kind in the deck; three of the 35 stay out, and nobody knows which
ARRIVALS = (4, 2, 2)       # cards that each player gets on the morning of each day
LETTER = 4856              # characters of a sealed letter: all have the same length, so the length tells nothing
TIME = {"turn": 120, "asked": 60, "paper": 30, "taking": 30, "beside": 45, "laying": 30, "teller": 75}
OFFERS = 2                 # refusals that end a turn


class Refused(Exception):
    """Not allowed now; the text is shown to the person."""


def worth(cards) -> int:
    """1 for a pair, 3 for three of a kind, 6 for four, and so on: every pair inside a set counts one."""
    return sum(n * (n - 1) // 2 for n in Counter(cards).values())


def shuffled(seed: str, salts: list[str]) -> list[str]:
    """The deck, decided by the house's seed and one number from every seat. Anyone can repeat it."""
    deck = [good for good in GOODS for _ in range(OF_EACH)]
    key = "|".join([seed, *salts])
    order = sorted(range(len(deck)), key=lambda i: hashlib.sha256(f"{key}|{i}".encode()).hexdigest())
    return [deck[i] for i in order]


class Seat:
    def __init__(self, name, spend, view, token, computer, salt):
        self.name, self.spend, self.view, self.computer, self.salt = name, spend, view, computer, salt
        self.token = hashlib.sha256(token.encode()).hexdigest()
        self.address = cheque.address(spend, view)
        self.cards: list[str] = []
        self.written = 0
        self.exposed = False
        self.bounty = 0
        self.handed = None      # what was given to the teller tonight
        self.result = None


class Table:
    def __init__(self, table_id: str, host: str):
        self.id, self.host = table_id, hashlib.sha256(host.encode()).hexdigest()
        self.seed = secrets.token_hex(16)
        self.promise = hashlib.sha256(self.seed.encode()).hexdigest()
        self.seats: list[Seat] = []
        self.phase = "gathering"    # dealing, market, teller, closed; or broken
        self.day = self.turn_number = self.refusals = 0
        self.deadline = None
        self.deck: list[str] = []
        self.coins = None           # how the house dealt them, for the browsers
        self.deal = None            # the offer on the table
        self.beside = None          # two people about to lay cheques side by side
        self.papers: dict[str, dict] = {}   # number of a cheque -> who wrote it, who holds it, what became of it
        self.paid_marks: dict[str, str] = {}
        self.evenings: list[dict] = []
        self.log: list[dict] = []
        self.mail: list[dict] = []
        self.payout = None
        self.problem = None
        self.version = 0

    # --- sitting down ---------------------------------------------------------------------------

    def sit(self, name, spend, view, token, computer, salt) -> int:
        name = " ".join(str(name).split())[:16]
        if self.phase != "gathering" or len(self.seats) == SEATS:
            raise Refused("This table is full. Set up a new one from the front page.")
        if not name:
            raise Refused("Please tell the table your name.")
        if any(s.name.lower() == name.lower() for s in self.seats):
            raise Refused("Somebody at this table already has that name. Please take another.")
        if any(s.spend == spend for s in self.seats):
            raise Refused("This browser already has a seat here. A second person needs another browser or a private window.")
        if not (isinstance(token, str) and 32 <= len(token) <= 80 and isinstance(salt, str) and len(salt) == 32):
            raise Refused("The seat was not asked for in the right form.")
        try:
            self.seats.append(Seat(name, spend, view, token, bool(computer), salt))
        except (ValueError, TypeError) as error:
            raise Refused("The keys of this seat are not usable.") from error
        self._changed()
        return len(self.seats) - 1

    def seat_of(self, token: str) -> int | None:
        given = hashlib.sha256(str(token).encode()).hexdigest()
        return next((i for i, s in enumerate(self.seats) if s.token == given), None)

    def begin(self, host: str) -> None:
        if hashlib.sha256(str(host).encode()).hexdigest() != self.host:
            raise Refused("Only the person who set up the table can begin.")
        if self.phase != "gathering" or len(self.seats) != SEATS:
            raise Refused("The game begins when all four chairs are taken.")
        self.phase = "dealing"
        self._changed()

    def coins_dealt(self, coins: dict, now: float) -> None:
        self.coins = coins
        self.deck = shuffled(self.seed, [s.salt for s in self.seats])
        self._start_day(1, now)

    # --- the order of play ----------------------------------------------------------------------

    @property
    def turn(self) -> int | None:
        return (self.day - 1 + self.turn_number) % SEATS if self.phase == "market" else None

    @property
    def queue(self) -> list[int]:
        """Who is served first by the teller tonight; it moves on by one every evening."""
        return [(self.day + i) % SEATS for i in range(SEATS)]

    def _start_day(self, day: int, now: float) -> None:
        self.day, self.turn_number, self.phase = day, 0, "market"
        start, each = SEATS * sum(ARRIVALS[:day - 1]), ARRIVALS[day - 1]
        arrived = [self.deck[start + i * each:start + (i + 1) * each] for i in range(SEATS)]
        for seat, cards in zip(self.seats, arrived):
            seat.cards = sorted(seat.cards + cards, key=GOODS.index)
        self._note("day", day=day, arrived=arrived)
        self._start_turn(now)

    def _start_turn(self, now: float) -> None:
        self.deal = self.beside = None
        self.refusals = 0
        self._allow("turn", now)

    def _next_turn(self, now: float) -> None:
        self.turn_number += 1
        if self.turn_number < SEATS * ROUNDS:
            self._start_turn(now)
            return
        self.deal = self.beside = None
        self.phase = "teller"
        for seat in self.seats:
            seat.handed = None
        self._allow("teller", now)

    def _allow(self, what: str, now: float) -> None:
        self.deadline = now + TIME[what]
        self._changed()

    def tick(self, now: float) -> None:
        if self.deadline is None or now < self.deadline:
            return
        if self.phase == "teller":
            for seat in self.seats:
                seat.handed = [] if seat.handed is None else seat.handed
            self.deadline = None
            self._changed()
        elif self.deal and self.deal["stage"] == "asked":
            self._refuse_deal(now)
        elif self.deal:
            late = self.deal["payer"] if self.deal["stage"] == "paper" else self.deal["payee"]
            self._note("late", who=late)
            self._refuse_deal(now, quiet=True)
        elif self.beside:
            self._note("beside_no", who=self.beside["to"], other=self.beside["from"], about=self.beside["about"])
            self._next_turn(now)
        elif self.phase == "market":
            self._note("passed", who=self.turn, late=True)
            self._next_turn(now)

    # --- what players do ------------------------------------------------------------------------

    def act(self, me: int, what: dict, now: float) -> None:
        action = getattr(self, "_do_" + str(what.get("do")), None)
        if action is None:
            raise Refused("The table does not know this move.")
        try:
            action(me, what, now)
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise Refused("This move was not complete.") from error
        self._changed()

    def _my_turn(self, me: int) -> None:
        if self.turn != me:
            raise Refused("It is not your turn.")
        if self.deal or self.beside:
            raise Refused("Something is already on the table.")

    def _other(self, me: int, who) -> int:
        if who not in range(SEATS) or who == me:
            raise Refused("Choose another player.")
        return who

    def _do_pass(self, me, what, now):
        self._my_turn(me)
        self._note("passed", who=me)
        self._next_turn(now)

    def _do_offer(self, me, what, now):
        """gives and wants are lists of goods; cheques > 0: I pay that many, < 0: I want that many."""
        self._my_turn(me)
        to, gives, wants, cheques = self._other(me, what["to"]), list(what["gives"]), list(what["wants"]), what["cheques"]
        if type(cheques) is not int or not -COINS <= cheques <= COINS:
            raise Refused("Between none and four cheques can change hands at once.")
        if not (gives or wants):
            raise Refused("Choose at least one card.")
        if not ((gives or cheques > 0) and (wants or cheques < 0)):
            raise Refused("A deal needs something from both sides.")
        for seat, cards in ((me, gives), (to, wants)):
            if Counter(cards) - Counter(self.seats[seat].cards):
                raise Refused(f"{self.seats[seat].name} does not have those cards.")
        payer, payee = (me, to) if cheques > 0 else (to, me)
        if cheques and self.seats[payer].exposed:
            raise Refused(f"{self.seats[payer].name} was caught and may write no more cheques.")
        self.deal = {"from": me, "to": to, "gives": gives, "wants": wants, "cheques": abs(cheques),
                     "payer": payer, "payee": payee, "stage": "asked", "numbers": []}
        self._allow("asked", now)

    def _do_answer(self, me, what, now):
        if not self.deal or self.deal["to"] != me or self.deal["stage"] != "asked":
            raise Refused("Nobody is waiting for your answer.")
        if what["yes"] is not True:
            self._refuse_deal(now)
        elif self.deal["cheques"]:
            self.deal["stage"] = "paper"
            self._allow("paper", now)
        else:
            self._close_deal(now)

    def _refuse_deal(self, now, quiet=False):
        deal, self.deal = self.deal, None
        if not quiet:
            self._note("deal_no", **{k: deal[k] for k in ("from", "to", "gives", "wants", "cheques", "payer")})
        self.refusals += 1
        if self.refusals >= OFFERS:
            self._next_turn(now)
        else:
            self._allow("turn", now)

    def _do_pay(self, me, what, now):
        deal = self.deal
        if not deal or deal["stage"] != "paper" or deal["payer"] != me:
            raise Refused("No cheque is expected from you.")
        numbers = [str(n) for n in what["numbers"]]
        if len(set(numbers)) != deal["cheques"] or len(numbers) != deal["cheques"] or set(numbers) & set(self.papers):
            raise Refused("That is not the number of cheques that was agreed.")
        for number in numbers:
            if len(bytes.fromhex(number)) != 32:
                raise Refused("A cheque has no proper number.")
        self._post(me, deal["payee"], what["letters"], len(numbers))
        deal["numbers"], deal["stage"] = numbers, "taking"
        self._allow("taking", now)

    def _do_take(self, me, what, now):
        deal = self.deal
        if not deal or deal["stage"] != "taking" or deal["payee"] != me:
            raise Refused("No cheque is waiting for you.")
        if what["good"] is not True:
            self._note("bad_paper", who=me, other=deal["payer"])
            self._refuse_deal(now, quiet=True)
            return
        for number in deal["numbers"]:
            self.papers[number] = {"payer": deal["payer"], "payee": me, "state": "held", "day": self.day, "mark": None}
        self.seats[deal["payer"]].written += len(deal["numbers"])
        self._close_deal(now)

    def _close_deal(self, now):
        deal = self.deal
        for giver, taker, cards in ((deal["from"], deal["to"], deal["gives"]), (deal["to"], deal["from"], deal["wants"])):
            for card in cards:
                self.seats[giver].cards.remove(card)
                self.seats[taker].cards.append(card)
        for seat in self.seats:
            seat.cards.sort(key=GOODS.index)
        self._note("deal", **{k: deal[k] for k in ("from", "to", "gives", "wants", "cheques", "payer")})
        self._next_turn(now)

    # Two people lay their cheques from a third side by side. Both must agree, and it takes the turn.

    def _held(self, holder: int, writer: int) -> int:
        # Paid ones count too: a twin of a paid cheque is proof as well, and leaving them out would tell its fate.
        return sum(p["payee"] == holder and p["payer"] == writer for p in self.papers.values())

    def _do_beside(self, me, what, now):
        self._my_turn(me)
        to, about = self._other(me, what["to"]), self._other(me, what["about"])
        if about == to or not self._held(me, about) or not self._held(to, about):
            raise Refused("Both of you must hold a cheque from the same person.")
        self.beside = {"from": me, "to": to, "about": about, "stage": "asked", "laid": []}
        self._allow("beside", now)

    def _do_beside_answer(self, me, what, now):
        if not self.beside or self.beside["to"] != me or self.beside["stage"] != "asked":
            raise Refused("Nobody is waiting for your answer.")
        if what["yes"] is not True:
            self._note("beside_no", who=me, other=self.beside["from"], about=self.beside["about"])
            self._next_turn(now)
            return
        self.beside["stage"] = "laying"
        self._allow("laying", now)

    def _do_lay(self, me, what, now):
        pair = self.beside
        if not pair or pair["stage"] != "laying" or me not in (pair["from"], pair["to"]) or me in pair["laid"]:
            raise Refused("No cheques are being laid side by side.")
        other = pair["to"] if me == pair["from"] else pair["from"]
        self._post(me, other, what["letters"], self._held(me, pair["about"]))
        pair["laid"].append(me)
        if len(pair["laid"]) == 2:
            self._note("beside", who=pair["from"], other=pair["to"], about=pair["about"])
            self._next_turn(now)

    def _do_say(self, me, what, now):
        """A whisper to one player, sealed; the table sees that it was sent."""
        if self.phase not in ("market", "teller", "closed"):
            raise Refused("Talk begins with the game.")
        if sum(m["from"] == me and m["kind"] == "say" for m in self.mail) >= 200:
            raise Refused("You have said a great deal at this table. That was the last word.")
        self._post(me, self._other(me, what["to"]), [what["letter"]], 1, "say")

    def _post(self, me, to, letters, count, kind="paper"):
        if len(letters) != count or any(not isinstance(x, str) or len(x) != LETTER for x in letters):
            raise Refused("The sealed letters do not have the right size.")
        for box in letters:
            self.mail.append({"n": len(self.mail), "from": me, "to": to, "kind": kind, "box": box})

    def _do_protest(self, me, what, now):
        """Two cheques on one coin, or one that bounced because its coin paid another: proof against the writer."""
        if self.phase not in ("market", "teller") or (self.phase == "teller" and self.day == DAYS):
            raise Refused("The exchange is closed: after the last bell nobody listens to protests.")
        shown = [(cheque.read(c["blob"]), c["signature"]) for c in what["cheques"]][:2]
        known = [self.papers.get(c.txid) for c, _ in shown]
        if not shown or any(k is None for k in known):
            raise Refused("These are not cheques from this table.")
        writer = known[0]["payer"]
        if any(k["payer"] != writer or not cheque.signed_by(self.seats[writer].spend, c.txid, signature)
               for k, (c, signature) in zip(known, shown)):
            raise Refused("The cheques are not from the same person.")
        if self.seats[writer].exposed:
            raise Refused(f"{self.seats[writer].name} was caught before; the pledge is gone.")
        if me not in [k["payee"] for k in known]:
            raise Refused("Only somebody who holds one of the cheques can protest.")
        marks = {c.mark for c, _ in shown}
        if len(shown) == 2 and len(marks) == 1 and shown[0][0].txid != shown[1][0].txid:
            winners = [k["payee"] for k in known]
        elif len(shown) == 1 and self.paid_marks.get(shown[0][0].mark, shown[0][0].txid) != shown[0][0].txid:
            winners = [known[0]["payee"]] * PLEDGE
        else:
            raise Refused("These cheques are on different coins. That proves nothing.")
        self.seats[writer].exposed = True
        for winner in winners:
            self.seats[winner].bounty += PLEDGE // len(winners)
        for c, _ in shown:
            self.papers[c.txid]["mark"] = c.mark
        self._note("caught", who=writer, by=sorted(set(winners)), mark=shown[0][0].mark)

    # --- the teller -----------------------------------------------------------------------------

    def _do_hand(self, me, what, now):
        if self.phase != "teller" or self.seats[me].handed is not None:
            raise Refused("The teller is not waiting for you.")
        blobs = list(what["blobs"])
        if self.day < DAYS and len(blobs) > 1:
            raise Refused("The teller takes one cheque from each of you per evening.")
        read = [cheque.read(blob) for blob in blobs]
        for each in read:
            paper = self.papers.get(each.txid)
            if not paper or paper["payee"] != me or paper["state"] != "held":
                raise Refused("The teller takes only cheques that you hold.")
        if len({each.txid for each in read}) != len(read):
            raise Refused("The same cheque twice?")
        self.seats[me].handed = list(zip(read, blobs))
        if all(s.handed is not None for s in self.seats):
            self.deadline = None

    @property
    def teller_ready(self) -> bool:
        return self.phase == "teller" and all(s.handed is not None for s in self.seats)

    def serve(self, submit, now: float) -> None:
        """One cheque from each in the order of the queue, until none is left. `submit` asks the Monero node."""
        paid, bounced = [], 0
        for i in range(max(len(s.handed) for s in self.seats)):
            for who in self.queue:
                if i >= len(self.seats[who].handed):
                    continue
                read, blob = self.seats[who].handed[i]
                state = submit(blob)
                paper = self.papers[read.txid]
                paper["mark"], paper["state"] = read.mark, "paid" if state == "paid" else "bounced"
                if state == "paid":
                    self.paid_marks[read.mark] = read.txid
                    paid.append(read.mark)
                else:
                    bounced += 1
        self.evenings.append({"day": self.day, "marks": sorted(paid), "bounced": bounced})
        self._note("evening", day=self.day, paid=len(paid), bounced=bounced)
        if self.day < DAYS:
            self._start_day(self.day + 1, now)
        else:
            self._settle()

    def _settle(self) -> None:
        self.phase = "closed"
        self.deadline = None
        rank = sorted(range(SEATS), key=lambda i: (-worth(self.seats[i].cards), self.seats[i].written, -i))
        for place, i in enumerate(rank):
            seat = self.seats[i]
            lost = sum(p["state"] == "paid" and p["payer"] == i for p in self.papers.values())
            cashed = sum(p["state"] == "paid" and p["payee"] == i for p in self.papers.values())
            seat.result = {"place": place + 1, "points": worth(seat.cards), "kept": COINS - lost, "cashed": cashed,
                           "pledge": 0 if seat.exposed else PLEDGE, "bounty": seat.bounty, "prize": PRIZES[place]}
            seat.result["total"] = sum(seat.result[k] for k in ("kept", "cashed", "pledge", "bounty", "prize"))
        self._changed()

    @property
    def pot_shares(self) -> list[tuple[str, int]]:
        return [(s.address, s.result["pledge"] + s.result["bounty"] + s.result["prize"]) for s in self.seats]

    # --- what a seat may see --------------------------------------------------------------------

    def _note(self, kind: str, **facts) -> None:
        self.log.append({"n": len(self.log), "day": self.day, "kind": kind, **facts})

    def _changed(self) -> None:
        self.version += 1

    def view(self, me: int | None, now: float) -> dict:
        over = self.phase == "closed"
        papers = [{"number": n, **{k: p[k] for k in ("payer", "payee", "day")},
                   # Only the holder learns what became of a cheque, until everything is over.
                   **({"state": p["state"], "mark": p["mark"]} if over or p["payee"] == me else {})}
                  for n, p in self.papers.items()]
        return {
            "id": self.id, "version": self.version, "me": me, "phase": self.phase, "day": self.day,
            "turn": self.turn, "round": self.turn_number // SEATS + 1 if self.phase == "market" else None,
            "queue": self.queue if self.day else None, "refusals": self.refusals,
            "left": None if self.deadline is None else max(0, round(self.deadline - now)),
            "seats": [{"name": s.name, "computer": s.computer, "spend": s.spend, "view": s.view, "cards": s.cards,
                       "points": worth(s.cards), "written": s.written, "exposed": s.exposed, "bounty": s.bounty,
                       "handed": s.handed is not None, "result": s.result} for s in self.seats],
            "deal": self.deal, "beside": self.beside, "papers": papers, "evenings": self.evenings,
            "log": self.log[-60:], "coins": self.coins if me is not None else None, "payout": self.payout,
            "problem": self.problem, "promise": self.promise,
            "fair": {"seed": self.seed, "salts": [s.salt for s in self.seats]} if over else None,
        }
