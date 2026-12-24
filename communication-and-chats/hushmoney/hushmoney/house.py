"""The rules of the house: who may see what, what a night costs, and who is paid.

Every method takes the time from its caller. Invariants, which every change must keep:

- Nobody but the flat itself is ever told what it answered, that it answered, or that it pressed
  "still loud". The author of a notice gets sums and yes or no, never while answers still come in.
- A false "still loud" brings the one who presses no more than it brings every other flat.
- Someone who asked for quiet gets nothing back by saying that it was loud.
"""

import hashlib
import secrets

from .purse import COIN, Purse, Sorry
from .store import Store

HALF = 1800
METER = (10, 20, 30, 40)     # percent of the deposit that each half hour past the end costs
LISTENING = HALF * len(METER)
VERDICT = 86400              # how long someone who asked for quiet can say how it was
ENOUGH_ANSWERS = 3           # a sum of fewer would give single answers away
EARS = 2                     # flats that must still hear it before the meter runs
SIGNS = 24
FLATS = (5, SIGNS)
OPEN = ("open", "asked", "agreed", "running")


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _text(value, longest: int, what: str, needed: bool = True) -> str:
    text = " ".join(str(value or "").split())
    if needed and not text:
        raise Sorry(f"Please fill in {what}.")
    if len(text) > longest:
        raise Sorry(f"Please shorten {what} to {longest} letters; it has {len(text)}.")
    return text


def _whole(value, low: int, high: int, what: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise Sorry(f"{what} must be a whole number from {low} to {high}.") from None
    if not low <= number <= high:
        raise Sorry(f"{what} must be from {low} to {high}.")
    return number


class Stairwell:
    def __init__(self, store: Store, purse: Purse):
        self._store, self._purse = store, purse

    # Moving in

    def build(self, name, flats, cap, trial: bool = False, skew: float = 0) -> tuple[str, list[str]]:
        name = _text(name, 40, "the name of the house")
        flats = _whole(flats, *FLATS, "The number of flats")
        cap = _whole(cap, 1, 100, "The highest price")
        house, codes = secrets.token_hex(8), [self._code() for _ in range(flats)]
        with self._store.change():
            self._store.run("INSERT INTO houses VALUES (?, ?, ?, ?, ?, ?)",
                            house, name, flats, cap, int(trial), skew)
            for code in codes:
                self._store.run("INSERT INTO slips VALUES (?, ?)", digest(code), house)
        return house, codes

    @staticmethod
    def _code() -> str:
        letters = "abcdefghjkmnpqrstuvwxyz23456789"
        return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(4))

    def enter(self, code, computer: str = "") -> tuple[str, str]:
        """Swap a slip for a secret key. Nothing is kept that ties the two together."""
        slip = digest(str(code or "").strip().lower())
        secret = secrets.token_urlsafe(24)
        with self._store.change():
            row = self._store.row("SELECT house FROM slips WHERE code = ?", slip)
            if not row:
                raise Sorry("This slip is unknown or was used already. If you did not use it, "
                            "somebody else did: ask whoever set up the house for a new round of "
                            "slips.")
            self._store.run("DELETE FROM slips WHERE code = ?", slip)
            self._store.run("INSERT INTO flats(id, house, computer) VALUES (?, ?, ?)",
                            digest(secret), row["house"], computer)
        return secret, digest(secret)

    def flat(self, secret: str):
        row = self._store.row("SELECT * FROM flats WHERE id = ?", digest(secret))
        if not row:
            raise Sorry("This browser holds no key to a flat here. Use the slip from your "
                        "letterbox.")
        return row

    def house(self, house: str):
        return self._store.row("SELECT * FROM houses WHERE id = ?", house)

    def flats(self, house: str) -> list:
        return self._store.rows("SELECT * FROM flats WHERE house = ? ORDER BY id", house)

    # Putting something up

    def announce(self, flat, notice: dict, now: float) -> str:
        """A notice that it will be loud."""
        who = _text(notice.get("who"), 40, "who you are, so that the house knows whose notice it is")
        starts, ends = self._hours(notice, now)
        answers_by = self._time(notice.get("answers_by"), "when answers close")
        if not now < answers_by < starts:
            raise Sorry("Answers must close after now and before it gets loud.")
        return self._put_up(flat, "loud", who, notice, starts, ends, answers_by)

    def wish(self, flat, notice: dict, now: float) -> str:
        """Someone, unnamed, asks the house for quiet hours."""
        starts, ends = self._hours(notice, now)
        cap = self.house(flat["house"])["cap"]
        coins = _whole(notice.get("coins"), 0, cap * 10, "The thank-you")
        with self._store.change():
            made = self._put_up(flat, "quiet", "", notice, starts, ends, starts)
            self._purse.move(flat["id"], made, coins * COIN, "laid down", made, now)
            pot = f"pot:{flat['house']}"
            self._purse.move(pot, made, self._purse.balance(pot), "from the pot", made, now)
        return made

    @staticmethod
    def _time(value, what: str) -> float:
        try:
            moment = float(value)
        except (TypeError, ValueError):
            raise Sorry(f"Please say {what}.") from None
        if not 0 < moment < 1e11:
            raise Sorry(f"Please say {what}.")
        return moment

    def _hours(self, notice: dict, now: float) -> tuple[float, float]:
        starts = self._time(notice.get("starts"), "when it begins")
        ends = self._time(notice.get("ends"), "when it ends")
        if not now < starts < ends:
            raise Sorry("It must begin after now, and end after it begins.")
        if ends - starts > 86400:
            raise Sorry("One notice covers 24 hours at most. Put up one for each day.")
        if starts - now > 60 * 86400:
            raise Sorry("That is more than 60 days away. Put it up nearer the time.")
        return starts, ends

    def _put_up(self, flat, kind, who, notice, starts, ends, answers_by) -> str:
        title = _text(notice.get("title"), 60, "what it is")
        text = _text(notice.get("text"), 400, "the note", needed=False)
        up = self._store.row("SELECT count(*) FROM notices WHERE author = ? AND state IN"
                             " ('open', 'asked', 'agreed', 'running')", flat["id"])[0]
        if up >= 3:
            raise Sorry("You have three notices up already. Wait until one is over.")
        made = secrets.token_hex(8)
        self._store.run(
            "INSERT INTO notices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', '', NULL, 0)",
            made, flat["house"], kind, flat["id"], who, title, text, starts, ends, answers_by)
        return made

    # Answering

    def notice(self, flat, notice: str):
        row = self._store.row("SELECT * FROM notices WHERE id = ? AND house = ?",
                              str(notice), flat["house"])
        if not row:
            raise Sorry("This notice is not on your wall.")
        return row

    def answer(self, flat, notice: str, coins, now: float) -> None:
        """What a loud evening costs this flat, or 1 or 0 for promising quiet or not."""
        with self._store.change():
            row = self.notice(flat, notice)
            if row["author"] == flat["id"]:
                raise Sorry("This is your own notice.")
            if row["state"] != "open" or now >= row["answers_by"]:
                raise Sorry("Answers are closed for this notice.")
            most = self.house(flat["house"])["cap"] if row["kind"] == "loud" else 1
            coins = _whole(coins, 0, most, "Your answer")
            self._store.run("INSERT OR REPLACE INTO answers VALUES (?, ?, ?)",
                            row["id"], flat["id"], coins)

    def agree(self, flat, notice: str, now: float) -> None:
        """The author pays the price of the house and lays down as much again as a deposit."""
        with self._store.change():
            row = self._own(flat, notice)
            if row["state"] != "asked" or now >= row["starts"]:
                raise Sorry("There is no price to agree to at the moment.")
            self._purse.move(flat["id"], row["id"], 2 * row["price"] * COIN, "laid down",
                             row["id"], now)
            self._store.run("UPDATE notices SET state = 'agreed' WHERE id = ?", row["id"])

    def call_off(self, flat, notice: str, now: float) -> None:
        with self._store.change():
            row = self._own(flat, notice)
            if row["state"] not in OPEN or now >= row["starts"]:
                raise Sorry("It has begun or is over, so it cannot be called off any more.")
            self._finish(row, "called off", now)

    def _own(self, flat, notice: str):
        row = self.notice(flat, notice)
        if row["author"] != flat["id"]:
            raise Sorry("Only whoever put this notice up can do that.")
        return row

    # The night

    def hear(self, flat, notice: str, now: float) -> None:
        """"Still loud", after the agreed end. The second flat in a half hour starts the meter."""
        with self._store.change():
            row = self.notice(flat, notice)
            half = self.half(row, now)
            if row["author"] == flat["id"]:
                raise Sorry("This is your own notice.")
            if half is None:
                raise Sorry("This counts from the agreed end until two hours after it.")
            if not self._store.run("INSERT OR IGNORE INTO heard VALUES (?, ?, ?)",
                                   row["id"], half, flat["id"]):
                return
            if self._ears(row["id"], half) == EARS:
                others = [f["id"] for f in self.flats(row["house"]) if f["id"] != row["author"]]
                share = row["price"] * COIN * METER[half] // 100 // len(others)
                for other in others:
                    self._purse.move(row["id"], other, share, "overtime", row["id"], now)

    @staticmethod
    def half(row, now: float) -> int | None:
        """The half hour past the agreed end in which we are, or None."""
        if row["kind"] == "loud" and row["state"] == "agreed" \
                and row["ends"] <= now < row["ends"] + LISTENING:
            return int((now - row["ends"]) // HALF)
        return None

    def _ears(self, notice: str, half: int) -> int:
        return self._store.row("SELECT count(*) FROM heard WHERE notice = ? AND half = ?",
                               notice, half)[0]

    def verdict(self, flat, notice: str, quiet: bool, now: float) -> None:
        """Whoever asked for quiet says whether it was."""
        with self._store.change():
            row = self._own(flat, notice)
            if row["state"] != "running" or now < row["ends"]:
                raise Sorry("You can say how it was once the quiet hours are over.")
            self._settle_quiet(row, quiet, now)

    # Talking

    def say(self, flat, notice: str, text) -> None:
        with self._store.change():
            row = self.notice(flat, notice)
            text = _text(text, 300, "your note")
            said = self._store.row("SELECT count(*) FROM notes WHERE notice = ? AND flat = ?",
                                   row["id"], flat["id"])[0]
            if said >= 20:
                raise Sorry("That is twenty notes from you on one notice. Leave some room.")
            if flat["id"] != row["author"]:
                self._sign(row["id"], flat["id"])
            self._store.run("INSERT INTO notes(notice, flat, text) VALUES (?, ?, ?)",
                            row["id"], flat["id"], text)

    def _sign(self, notice: str, flat: str) -> None:
        """A sign to be known by under this one notice; under the next it is another."""
        taken = {row["sign"] for row in
                 self._store.rows("SELECT sign FROM signs WHERE notice = ?", notice)}
        free = [sign for sign in range(SIGNS) if sign not in taken]
        self._store.run("INSERT OR IGNORE INTO signs VALUES (?, ?, ?)",
                        notice, flat, secrets.choice(free))

    def strike(self, flat, notice: str, note) -> None:
        row = self._own(flat, notice)
        self._store.run("UPDATE notes SET struck = 1, text = '' WHERE id = ? AND notice = ?",
                        note, row["id"])

    # Time passing

    def tick(self, house: str, now: float) -> None:
        with self._store.change():
            for row in self._store.rows(
                    "SELECT * FROM notices WHERE house = ? AND state IN"
                    " ('open', 'asked', 'agreed', 'running') ORDER BY ends", house):
                if row["kind"] == "loud":
                    self._tick_loud(row, now)
                else:
                    self._tick_quiet(row, now)

    def _tick_loud(self, row, now: float) -> None:
        state = row["state"]
        if state == "open" and now >= row["answers_by"]:
            count, price = self._store.row(
                "SELECT count(*), coalesce(sum(coins), 0) FROM answers WHERE notice = ?", row["id"])
            if count < ENOUGH_ANSWERS:
                self._finish(row, "too few answers", now)
                return
            state = "asked" if price else "agreed"
            self._store.run("UPDATE notices SET state = ?, price = ? WHERE id = ?",
                            state, price, row["id"])
        if state == "asked" and now >= row["starts"]:
            self._finish(row, "no agreement", now)
        if state == "agreed" and now >= row["ends"] + LISTENING:
            for answer in self._answers(row["id"]):
                self._purse.move(row["id"], answer["flat"], answer["coins"] * COIN,
                                 "for your patience", row["id"], now)
            self._finish(row, "over", now)

    def _tick_quiet(self, row, now: float) -> None:
        if row["state"] == "open" and now >= row["starts"]:
            if not any(answer["coins"] for answer in self._answers(row["id"])):
                self._finish(row, "no promise", now)
                return
            self._store.run("UPDATE notices SET state = 'running' WHERE id = ?", row["id"])
        if now >= row["ends"] + VERDICT:
            self._settle_quiet(row, True, now)

    def _settle_quiet(self, row, quiet: bool, now: float) -> None:
        kept = [answer["flat"] for answer in self._answers(row["id"]) if answer["coins"]]
        held, pot = self._purse.balance(row["id"]), f"pot:{row['house']}"
        if quiet:
            for flat in kept:
                self._purse.move(row["id"], flat, held // len(kept), "for keeping quiet",
                                 row["id"], now)
        self._purse.move(row["id"], pot, self._purse.balance(row["id"]), "to the pot", row["id"], now)
        self._finish(row, "quiet" if quiet else "not quiet", now)

    def _answers(self, notice: str) -> list:
        return self._store.rows("SELECT flat, coins FROM answers WHERE notice = ?", notice)

    def _finish(self, row, why: str, now: float) -> None:
        """What is left goes back to whoever laid it down, and the answers are erased."""
        self._purse.move(row["id"], row["author"], self._purse.balance(row["id"]), "back to you",
                         row["id"], now)
        self._store.run("UPDATE notices SET state = 'over', why = ? WHERE id = ?", why, row["id"])
        self._store.run("DELETE FROM answers WHERE notice = ?", row["id"])
        self._store.run("DELETE FROM heard WHERE notice = ?", row["id"])

    def moments(self, house: str, now: float) -> list[dict]:
        """What happens next on the wall, soonest first."""
        coming = []
        for row in self._store.rows("SELECT * FROM notices WHERE house = ? AND state IN"
                                    " ('open', 'asked', 'agreed', 'running')", house):
            loud = row["kind"] == "loud"
            points = [(row["starts"], "starts"), (row["ends"], "ends")]
            if loud and row["state"] == "open":
                points.append((row["answers_by"], "answers close"))
            if loud and row["state"] == "agreed":
                points += [(row["ends"] + HALF * n, "half an hour later")
                           for n in range(1, len(METER))]
                points.append((row["ends"] + LISTENING, "settled"))
            coming += [{"at": at, "what": what, "title": row["title"], "notice": row["id"]}
                       for at, what in points if at > now]
        return sorted(coming, key=lambda moment: moment["at"])

    # What one flat may see

    def view(self, flat, now: float) -> dict:
        house = self.house(flat["house"])
        rows = self._store.rows("SELECT * FROM notices WHERE house = ? ORDER BY starts",
                                flat["house"])
        return {
            "house": {"name": house["name"], "flats": house["flats"], "cap": house["cap"],
                      "trial": bool(house["trial"]), "now": now,
                      "moved_in": len(self.flats(house["id"])),
                      "pot": self._purse.balance(f"pot:{house['id']}") / COIN},
            "me": {"coins": self._purse.balance(flat["id"]) / COIN, "address": flat["address"],
                   "lines": [{**line, "amount": line["amount"] / COIN}
                             for line in self._purse.lines(flat["id"])]},
            "notices": [self._see(flat, row, now) for row in rows],
        }

    def _see(self, flat, row, now: float) -> dict:
        mine, half = row["author"] == flat["id"], self.half(row, now)
        seen = {key: row[key] for key in ("id", "kind", "who", "title", "text", "starts", "ends",
                                          "answers_by", "state", "why")}
        answer = self._store.row("SELECT coins FROM answers WHERE notice = ? AND flat = ?",
                                 row["id"], flat["id"])
        seen |= {"mine": mine, "answer": answer["coins"] if answer else None,
                 "notes": self._notes(flat, row), "half": half}
        if row["kind"] == "quiet":
            seen["coins"] = -self._store.row(
                "SELECT coalesce(sum(amount), 0) FROM moves WHERE ref = ? AND account != ?"
                " AND kind IN ('laid down', 'from the pot')", row["id"], row["id"])[0] / COIN
            if mine and row["state"] == "running":
                seen["promises"] = sum(a["coins"] for a in self._answers(row["id"]))
        if half is not None:
            seen["pressed"] = bool(self._store.row(
                "SELECT 1 FROM heard WHERE notice = ? AND half = ? AND flat = ?",
                row["id"], half, flat["id"]))
            seen["metered"] = self._ears(row["id"], half) >= EARS
        if mine and row["kind"] == "loud" and row["price"] is not None:
            seen["price"] = row["price"]
            seen["overtime"] = -self._store.row(
                "SELECT coalesce(sum(amount), 0) FROM moves WHERE account = ?"
                " AND kind = 'overtime'", row["id"])[0] / COIN
            if half is not None:
                seen["someone"] = self._ears(row["id"], half) > 0
                seen["half_costs"] = row["price"] * METER[half] / 100
        return seen

    def _notes(self, flat, row) -> list[dict]:
        return [{"id": note["id"], "text": note["text"], "struck": bool(note["struck"]),
                 "sign": note["sign"], "mine": note["flat"] == flat["id"],
                 "author": note["flat"] == row["author"], "computer": bool(note["computer"])}
                for note in self._store.rows(
                    "SELECT n.*, s.sign, f.computer FROM notes n JOIN flats f ON f.id = n.flat"
                    " LEFT JOIN signs s ON s.notice = n.notice AND s.flat = n.flat"
                    " WHERE n.notice = ? ORDER BY n.id", row["id"])]
