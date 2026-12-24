"""The trial house: neighbours played by the computer, and what they put on the wall.

They know only what a person in their flat would know, except that they can tell whether the music
of the trial is on.
"""

import datetime

from .house import EARS, Stairwell
from .purse import COIN, COMPUTER, Purse
from .store import Store

# name: how much an hour of night noise costs them, in coins
PEOPLE = {"Lena": 0.0, "Tomasz": 0.4, "Mrs Okafor": 1.0, "Night nurse": 1.6, "Student": 0.0,
          "Young parents": 0.7}
LENA_PAYS = 24
WALLET = 60 * COIN
NEEDED = WALLET * len(PEOPLE)


def _next(day: int, hour: int, now: float, least: float) -> float:
    """The next such weekday and hour, at least `least` seconds away. Monday is 0."""
    moment = datetime.datetime.fromtimestamp(now).replace(hour=hour, minute=0, second=0,
                                                          microsecond=0)
    while moment.weekday() != day or moment.timestamp() < now + least:
        moment += datetime.timedelta(days=1)
    return moment.timestamp()


def night_hours(starts: float, ends: float) -> tuple[float, float]:
    """Hours between ten and seven, and the other hours."""
    night = quarter = 0
    moment = starts
    while moment < ends:
        hour = datetime.datetime.fromtimestamp(moment).hour
        night += hour >= 22 or hour < 7
        quarter += 1
        moment += 900
    return night / 4, (quarter - night) / 4


class Neighbours:
    def __init__(self, store: Store, purse: Purse, stairs: Stairwell):
        self._store, self._purse, self._stairs = store, purse, stairs

    def move_in(self, now: float) -> tuple[str, str]:
        """A house with six computer neighbours; returns a slip for the visitor and a spare one."""
        house, codes = self._stairs.build("Trial house, 8 Elm Street", 8, 10, trial=True)
        flats = {}
        for name in PEOPLE:
            _, flat = self._stairs.enter(codes.pop(), computer=name)
            flats[name] = self._store.row("SELECT * FROM flats WHERE id = ?", flat)
            self._purse.move(COMPUTER, flat, WALLET, "paid in", house, now)
        party = _next(5, 20, now, 2 * 86400)
        self._stairs.announce(flats["Lena"], {
            "who": "Lena, second floor", "title": "I turn 30!",
            "text": "About twenty friends, a small band until eleven, after that music from a box. "
                    "Come up for cake if you like.",
            "starts": party, "ends": party + 5 * 3600, "answers_by": party - 26 * 3600}, now)
        self._stairs.wish(flats["Night nurse"], {
            "title": "Sleeping by day this week", "coins": 6,
            "text": "I am on night shift and get home at seven. No drill and no football in the "
                    "stairs until two, please.",
            "starts": party + 60 * 3600, "ends": party + 66 * 3600}, now)
        self._stairs.announce(flats["Tomasz"], {
            "who": "Tomasz, ground floor left", "title": "Drilling for shelves",
            "text": "Eleven holes. I have counted them.",
            "starts": party + 44 * 3600, "ends": party + 46 * 3600,
            "answers_by": party + 20 * 3600}, now)
        self.act(house, now)
        return codes[0], codes[1]

    def act(self, house: str, now: float) -> None:
        """Let every computer neighbour do what is due."""
        with self._store.change():
            people = [flat for flat in self._stairs.flats(house) if flat["computer"]]
            for row in self._store.rows("SELECT * FROM notices WHERE house = ? AND state != 'over'",
                                        house):
                author = next((p for p in people if p["id"] == row["author"]), None)
                if row["state"] == "open" and now < row["answers_by"]:
                    self._answer(row, people, now)
                if author and row["state"] == "asked" and now < row["starts"] \
                        and row["price"] <= LENA_PAYS:
                    self._stairs.agree(author, row["id"], now)
                if author:
                    self._reply(row, author)
                    if row["state"] == "running" and now >= row["ends"]:
                        self._stairs.verdict(author, row["id"], True, now)
                    if row["title"] == "I turn 30!":  # her party overruns by half an hour
                        on = self._stairs.half(row, now) == 0
                        self._store.run("UPDATE notices SET music = ? WHERE id = ?", on, row["id"])
                self._listen(row, people, bool(author), now)

    def _answer(self, row, people, now: float) -> None:
        night, day = night_hours(row["starts"], row["ends"])
        cap = self._stairs.house(row["house"])["cap"]
        for person in people:
            if person["id"] == row["author"] or self._store.row(
                    "SELECT 1 FROM answers WHERE notice = ? AND flat = ?", row["id"], person["id"]):
                continue
            minds = PEOPLE[person["computer"]]
            coins = min(cap, round(minds * (night + day / 4))) if row["kind"] == "loud" \
                else int(person["computer"] != "Student")
            self._stairs.answer(person, row["id"], coins, now)
            words = {("loud", "Young parents"): "Could the bass be off after eleven? Our little one "
                                                "sleeps right below.",
                     ("loud", "Student"): "Fine by me. Have fun!",
                     ("quiet", "Mrs Okafor"): "I will beat my carpets another day."}
            if (row["kind"], person["computer"]) in words:
                self._stairs.say(person, row["id"], words[row["kind"], person["computer"]])

    def _reply(self, row, author) -> None:
        """The author answers the first note a person leaves."""
        notes = self._store.rows("SELECT f.computer, n.flat FROM notes n JOIN flats f"
                                 " ON f.id = n.flat WHERE n.notice = ?", row["id"])
        if any(not note["computer"] for note in notes) \
                and not any(note["flat"] == author["id"] for note in notes):
            self._stairs.say(author, row["id"], "Thank you for saying so here. I have read it and "
                                                "will keep it in mind.")

    def _listen(self, row, people, by_computer: bool, now: float) -> None:
        """At a computer's party one neighbour stays silent, so that yours is the press that counts."""
        if not row["music"] or self._stairs.half(row, now) is None:
            return
        awake = [p for p in people if PEOPLE[p["computer"]] >= 1 and p["id"] != row["author"]]
        for person in awake[:EARS - 1] if by_computer else awake:
            self._stairs.hear(person, row["id"], now)
