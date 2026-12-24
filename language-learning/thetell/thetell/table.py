"""One table: four seats, five questions, one stamp for each seat. The rules of the game.

A traveller is learning the language and hides it; a local grew up with it. All answers to a
question are shown at once. While they lie open, a player may stamp one word of one other player:
"this gave you away". Stamps stay secret until all five questions are answered. The table never
says how many travellers there are.

A traveller's purse is five coins, one for each question. Whoever stamped the traveller while
question r lay open wins the coins r to 5; several who had stamped by then share a coin. Coins that
nobody won go back to the traveller. A stamp on a local wins nothing and costs the stamp.
"""

import random
import re
import secrets
from dataclasses import dataclass, field

from .cards import COMPUTER, Cards, Sorry
from .ear import Ear, words
from .practice import Question, Slip

SEATS, QUESTIONS = 4, 5
ALONE = 900  # seconds for each step when one person plays with computers: no hurry, only an end
TOGETHER = {"writing": 120, "reading": 60}
SURE, LAST_CHANCE = 4.0, 2.5  # how strange a line must sound before a computer player stamps it
NAMES = {
    "en": ["Ruth", "Owen", "Priya", "Theo", "Nell", "Marcus", "Isla", "Dev"],
    "de": ["Jule", "Henning", "Aylin", "Bernd", "Svenja", "Korbinian", "Rike", "Cem"],
    "it": ["Giulia", "Tommaso", "Nives", "Ciro", "Marta", "Elio", "Sabrina", "Dario"],
    "es": ["Lucía", "Íñigo", "Carmen", "Nacho", "Alba", "Rubén", "Pilar", "Hugo"],
}
CONTACT = re.compile(r"https?:|www\.|\w@\w|\d[\d ()/.-]{6,}\d", re.I)


@dataclass
class Stamp:
    seat: int      # whose words
    question: int  # which of their lines
    place: int     # number of the word in it
    instead: str
    note: str
    at: int        # the question that lay open when it was set: decides the coins


@dataclass
class Seat:
    name: str
    card: str | None  # None: the computer plays it
    traveller: bool
    purse: int = 0
    lines: list[str] = field(default_factory=list)
    slips: list[Slip | None] = field(default_factory=list)
    stamp: Stamp | None = None
    ready: bool = False


def shares(seats: list[Seat]) -> tuple[list[int], list[list[int]]]:
    """What each seat takes home, and for each seat how many of its coins each question left it."""
    home = [0] * len(seats)
    kept: list[list[int]] = []
    for number, seat in enumerate(seats):
        coin, left = seat.purse // QUESTIONS, []
        for question in range(QUESTIONS) if seat.traveller else ():
            catchers = [i for i, other in enumerate(seats)
                        if other.stamp and other.stamp.seat == number and other.stamp.at <= question]
            for i in catchers:
                home[i] += coin // len(catchers)
            # What cannot be split, less than a millionth of a cent, goes to the first of them.
            home[catchers[0] if catchers else number] += coin % len(catchers) if catchers else coin
            left.append(0 if catchers else 1)
        kept.append(left)
    return home, kept


class Table:
    def __init__(self, language: str, purse: int, public: bool, questions: list[Question],
                 cards: Cards, ear, now: float, dice: random.Random | None = None):
        self.id = secrets.token_urlsafe(9)
        self.language, self.purse, self.public = language, purse, public
        self._cards, self._ear, self._dice = cards, ear, dice or random.Random()
        self.questions = self._dice.sample(questions, QUESTIONS)
        self._names = self._dice.sample(NAMES[language], SEATS)
        self.seats: list[Seat] = []
        self.phase, self.question, self.version = "waiting", 0, 1
        self.until = now + 3600
        self.chat: list[dict] = []
        self.home: list[int] = []
        self.kept: list[list[int]] = []

    # Before the game

    def seat_of(self, card: str) -> int:
        for number, seat in enumerate(self.seats):
            if seat.card == card:
                return number
        raise Sorry("You do not sit at this table.")

    def join(self, card: str, traveller: bool) -> None:
        if any(seat.card == card for seat in self.seats):
            return
        if self.phase != "waiting" or len(self.seats) == SEATS:
            raise Sorry("This table is full or has begun. Open another one.")
        if traveller and self.purse:
            self._cards.lay(card, self.purse, self.id)
        self.seats.append(Seat(self._names[len(self.seats)], card, traveller,
                               self.purse if traveller else 0))
        self.version += 1

    def leave(self, card: str) -> None:
        number = self.seat_of(card)
        if self.phase != "waiting":
            return  # the game goes on; an empty chair says nothing
        self._cards.give_back(card, self.seats[number].purse, self.id)
        del self.seats[number]
        for seat, name in zip(self.seats, self._names):
            seat.name = name
        self.version += 1

    def start(self, card: str, now: float) -> None:
        self.seat_of(card)
        if self.phase != "waiting":
            return
        missing = SEATS - len(self.seats)
        travellers = [not any(seat.traveller for seat in self.seats)] + [False] * SEATS
        for traveller in travellers[:missing]:
            purse = 0
            if traveller and self.purse:
                try:
                    self._cards.lay(COMPUTER, self.purse, self.id)
                    purse = self.purse
                except Sorry:
                    pass  # its pocket is empty: it plays for nothing, and the end says so
            self.seats.append(Seat("", None, traveller, purse))
        self._dice.shuffle(self.seats)  # who came first, or was filled in last, says nothing
        for seat, name in zip(self.seats, self._names):
            seat.name = name
        self._write(now)

    # The game

    def _seconds(self, phase: str) -> int:
        people = sum(seat.card is not None for seat in self.seats)
        return ALONE if people == 1 else TOGETHER[phase]

    def _write(self, now: float) -> None:
        self.phase, self.until = "writing", now + self._seconds("writing")
        self.version += 1
        question = self.questions[self.question]
        locals_say = self._dice.sample(question.local, len(question.local))
        for seat in self.seats:
            seat.ready = seat.card is None
            if seat.card is None:
                slip = self._dice.choice(question.learner) if seat.traveller else None
                seat.lines.append(slip.text if slip else locals_say.pop())
                seat.slips.append(slip)
            else:
                seat.slips.append(None)

    def write(self, card: str, text: str, now: float) -> None:
        seat = self.seats[self.seat_of(card)]
        text = " ".join(text.split())
        if self.phase != "writing" or seat.ready:
            raise Sorry("This question is closed.")
        if not words(text):
            raise Sorry("Write at least a word.")
        if len(text) > 200:
            raise Sorry("Keep it under 200 letters: people at a table do not hold speeches.")
        _no_contact(text)
        seat.lines.append(text)
        seat.ready = True
        self.version += 1
        self.tick(now)

    def stamp(self, card: str, seat: int, question: int, place: int, instead: str) -> None:
        own = self.seat_of(card)
        mine = self.seats[own]
        if self.phase != "reading":
            raise Sorry("Stamps are set while the answers lie open.")
        if mine.stamp:
            raise Sorry("You have used your one stamp.")
        if not 0 <= seat < SEATS or seat == own or not 0 <= question <= self.question:
            raise Sorry("Tap a word of another player.")
        if not 0 <= place < len(words(self.seats[seat].lines[question])):
            raise Sorry("Tap a word.")
        instead = " ".join(instead.split())[:80]
        if not instead:
            raise Sorry("Write what you would have said. It is what the other one learns from.")
        _no_contact(instead)
        mine.stamp = Stamp(seat, question, place, instead, "", self.question)
        self.version += 1

    def next(self, card: str, now: float) -> None:
        if self.phase == "reading":
            self.seats[self.seat_of(card)].ready = True
            self.version += 1
            self.tick(now)

    def tick(self, now: float) -> None:
        """Move on when everybody is ready or the time is up."""
        if self.phase in ("waiting", "open"):
            return
        if not all(seat.ready for seat in self.seats) and now < self.until:
            return
        if self.phase == "writing":
            for seat in self.seats:
                if len(seat.lines) <= self.question:
                    seat.lines.append("")
                seat.ready = seat.card is None
            self.phase, self.until = "reading", now + self._seconds("reading")
            self._computers_listen()
        elif self.question + 1 < QUESTIONS:
            self.question += 1
            self._write(now)
        else:
            self._open()
        self.version += 1

    def _computers_listen(self) -> None:
        heard = [self._ear.listen(seat.lines[self.question]) for seat in self.seats]
        for number, seat in enumerate(self.seats):
            if seat.card is not None or seat.stamp:
                continue
            floor = LAST_CHANCE if self.question == QUESTIONS - 1 else SURE
            found = [(tell.score, other) for other, tell in enumerate(heard)
                     if tell and other != number and tell.score >= floor]
            if not found or self._dice.random() < 0.25:  # it does not always pay attention
                continue
            _, other = max(found)
            tell = heard[other]
            note = (f"Among 100,000 and more sentences by locals, “{tell.better}” stands in "
                    f"{tell.seen} and “{tell.written}” in {tell.seen_written or 'none'}.")
            example = self._ear.example(tell.better)
            if example:
                note += f" For example: “{example[0]}” ({example[1]}, Tatoeba)"
            seat.stamp = Stamp(other, self.question, tell.place, tell.better, note, self.question)

    def _open(self) -> None:
        self.phase = "open"
        self.home, self.kept = shares(self.seats)
        out: dict[str, int] = {}
        for seat, amount in zip(self.seats, self.home):
            card = seat.card or COMPUTER
            out[card] = out.get(card, 0) + amount
        self._cards.settle(self.id, out)
        for number, seat in enumerate(self.seats):
            if seat.card and seat.traveller:
                self._cards.remember(seat.card, self.language, sum(self.kept[number]), [
                    {"line": seat.lines[s.question], "place": s.place, "instead": s.instead,
                     "note": s.note, "computer": other.card is None}
                    for other in self.seats if (s := other.stamp) and s.seat == number])

    def say(self, card: str, text: str) -> None:
        """Afterwards the table may talk."""
        number = self.seat_of(card)
        text = " ".join(text.split())[:300]
        if self.phase != "open" or not text:
            raise Sorry("The table talks when all papers are open.")
        _no_contact(text)
        self.chat = (self.chat + [{"seat": number, "text": text}])[-100:]
        self.version += 1

    # What one player may see

    def view(self, card: str, now: float) -> dict:
        me = self.seat_of(card)
        is_open = self.phase == "open"
        shown = self.question + (self.phase in ("reading", "open"))
        people = sum(seat.card is not None for seat in self.seats)
        mine = self.seats[me]
        view = {
            "id": self.id, "version": self.version, "language": self.language, "phase": self.phase,
            "purse": self.purse, "question": self.question, "me": me, "traveller": mine.traveller,
            "ready": mine.ready, "waiting_for": sum(not seat.ready for seat in self.seats),
            "seconds": None if people == 1 else max(0, round(self.until - now)),
            "questions": [q.text for q in self.questions[:self.question + 1]]
            if self.phase != "waiting" else [],
            "stamp": mine.stamp and vars(mine.stamp), "chat": self.chat,
            "seats": [{"name": seat.name, "computer": seat.card is None,
                       "lines": seat.lines[:shown] if self.phase != "waiting" else []}
                      for seat in self.seats],
        }
        if is_open:
            for number, seat in enumerate(self.seats):
                view["seats"][number] |= {
                    "traveller": seat.traveller, "purse": seat.purse, "home": self.home[number],
                    "kept": self.kept[number], "stamp": seat.stamp and vars(seat.stamp),
                    "slips": [slip and vars(slip) for slip in seat.slips]}
        return view


def _no_contact(text: str) -> None:
    if CONTACT.search(text):
        raise Sorry("No links, mail addresses or phone numbers at the table, for everybody's sake.")
