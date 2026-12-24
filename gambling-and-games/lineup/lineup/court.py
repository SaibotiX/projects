"""The rules: sealed line-ups, who may look at them, and the eyes of strangers that a ticket holds.

A *matter* is one line-up of twenty pictures with a sealed envelope. An *eye* is one look by a stranger.
A *ticket* is a secret of its holder; only its hash is kept.
"""

import hashlib
import json
import secrets
import time

SIZE = 20
JURY = 12
PRICE = 5 * 10**8  # piconero for one eye: 0.0005 XMR, an example price
KEEP = 90          # days until a matter is thrown away
HIGH = 1000        # largest length of one picture
KINDS = {"days", "row", "pair", "groups", "tally", "line"}


class Refused(Exception):
    """Said to the person as it stands."""


def hashed(*parts):
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _bits(value):
    return isinstance(value, str) and 0 < len(value) <= HIGH and set(value) <= {"0", "1"}


def _heights(value):
    return isinstance(value, list) and 0 < len(value) <= HIGH and all(
        type(x) in (int, float) and 0 <= x <= 1 for x in value)


def clean(sheet):
    """The sheet with nothing in it but shapes. Refuses pictures that give the real one away by their make-up."""
    if not isinstance(sheet, dict) or sheet.get("kind") not in KINDS:
        raise Refused("This is not a line-up.")
    kind, pics = sheet["kind"], sheet.get("pics")
    if not isinstance(pics, list) or len(pics) != SIZE:
        raise Refused("A line-up has twenty pictures.")
    if kind in ("days", "row"):
        good, same = all(map(_bits, pics)), lambda p: (len(p), p.count("1"))
    elif kind == "pair":
        good = all(isinstance(p, list) and len(p) == 2 and all(map(_bits, p)) and len(p[0]) == len(p[1]) for p in pics)
        same = lambda p: (p[0], len(p[1]), p[1].count("1"))  # noqa: E731
    elif kind == "groups":
        good = all(isinstance(p, list) and len(p) == 2 and all(map(_heights, p)) for p in pics)
        same = lambda p: (len(p[0]), sorted(p[0] + p[1]))  # noqa: E731
    elif kind == "tally":
        good, same = all(map(_heights, pics)), len
    else:
        good, same = all(map(_heights, pics)), sorted
    if not good:
        raise Refused("This line-up holds something that is not a picture.")
    if any(same(p) != same(pics[0]) for p in pics):
        raise Refused("The pictures are not made of the same things, so the real one would give itself away.")
    made = {"kind": kind, "pics": pics}
    if kind in ("days", "pair"):
        if type(sheet.get("cols")) is not int or not 2 <= sheet["cols"] <= 60:
            raise Refused("This line-up has no width.")
        made["cols"] = sheet["cols"]
    return made


def _pick(value):
    if type(value) is not int or not 0 <= value < SIZE:
        raise Refused("Choose one of the twenty pictures.")
    return value


class Court:
    def __init__(self, store, checks, examples, practice, today=lambda: int(time.time() // 86400)):
        self.store, self._checks, self.practice, self._today = store, checks, practice, today
        if practice:
            for i, one in enumerate(examples):
                store.run("INSERT OR IGNORE INTO matter (id, sheet, seal, key, day, wanted, at, example) VALUES (?,?,'','',0,1,?,1)",
                          f"example{i}", json.dumps(one["sheet"]), one["at"])

    # the owner's side

    def new(self, sheet, seal, key):
        if not (isinstance(seal, str) and len(seal) == 64 and isinstance(key, str) and len(key) >= 24):
            raise Refused("The envelope is missing. Please load the page again.")
        name = secrets.token_urlsafe(9)
        self.store.run("INSERT INTO matter (id, sheet, seal, key, day, example) VALUES (?,?,?,?,?,0)",
                       name, json.dumps(clean(sheet), separators=(",", ":")), seal, hashed(key), self._today())
        return name

    def _matter(self, name, key=None):
        row = self.store.one("SELECT * FROM matter WHERE id=?", name)
        if not row:
            raise Refused(f"This line-up is not here. It may be more than {KEEP} days old; then it was thrown away.")
        if key is not None and row["key"] != hashed(key):
            raise Refused("Only the one who made this line-up can do that.")
        return row

    def view(self, name, key=None):
        """What anybody with the link sees. How the looks fell is told only once the envelope is open."""
        row = self._matter(name, key)
        shown = {"sheet": json.loads(row["sheet"]), "seal": row["seal"], "open": row["salt"] is not None}
        looks = self.store.all("SELECT pick, who FROM look WHERE matter=? AND pick>=0", name)
        if key is not None or shown["open"]:
            shown["count"], shown["wanted"] = len(looks), row["wanted"]
        if shown["open"]:
            shown |= {"at": row["at"], "salt": row["salt"], "looks": [0] * SIZE,
                      "computer": sum(look["who"] == "computer" for look in looks)}
            for look in looks:
                shown["looks"][look["pick"]] += 1
        return shown

    def call_jury(self, name, key, ticket):
        with self.store.together():
            row = self._matter(name, key)
            if row["salt"] is not None or row["wanted"]:
                raise Refused("The envelope is open already." if row["salt"] is not None else "The jury is sitting already.")
            mine = self._ticket(ticket)
            earned = min(JURY, mine["earned"])
            bought = JURY - earned
            if mine["coins"] < bought * PRICE:
                raise Refused(f"A jury takes {JURY} eyes and your ticket has fewer.")
            self.store.run("UPDATE ticket SET earned=earned-?, coins=coins-? WHERE id=?", earned, bought * PRICE, mine["id"])
            self.store.run("UPDATE matter SET wanted=?, bought=?, payer=? WHERE id=?", JURY, bought, mine["id"], name)
            # Nobody sits in their own jury.
            self.store.run("INSERT OR IGNORE INTO look VALUES (?,?,-1,'owner')", name, hashed(ticket, name))

    def open(self, name, key, at, salt):
        """Ends the looking and opens the envelope. Eyes that did not look yet go back to the ticket."""
        with self.store.together():
            row = self._matter(name, key)
            if row["salt"] is None:
                if not isinstance(salt, str) or hashlib.sha256(f"{_pick(at)}:{salt}".encode()).hexdigest() != row["seal"]:
                    raise Refused("That is not what was sealed in the envelope.")
                self._give_back(row)
                self.store.run("UPDATE matter SET at=?, salt=? WHERE id=?", at, salt, name)
        return self.view(name, key)

    def _give_back(self, row):
        if row["wanted"] and row["payer"]:
            coins = min(row["bought"], row["wanted"])
            self.store.run("UPDATE ticket SET coins=coins+?, earned=earned+? WHERE id=?",
                           coins * PRICE, row["wanted"] - coins, row["payer"])
        self.store.run("UPDATE matter SET wanted=0, bought=0, payer=NULL WHERE id=?", row["id"])

    def sweep(self):
        with self.store.together():
            for row in self.store.all("SELECT * FROM matter WHERE example=0 AND day<?", self._today() - KEEP):
                self._give_back(row)
                self.store.run("DELETE FROM look WHERE matter=?", row["id"])
                self.store.run("DELETE FROM matter WHERE id=?", row["id"])

    # looking

    def look(self, name, voter, pick, who="friend"):
        """One look. A voter is a random secret of the browser, kept only mixed with the matter, so that the
        looks of one person at two matters cannot be tied together."""
        if not isinstance(voter, str) or len(voter) < 16:
            raise Refused("Please load the page again.")
        with self.store.together():
            row = self._matter(name)
            if row["salt"] is not None:
                raise Refused("The envelope is open already, so looks no longer count.")
            if who != "friend" and row["wanted"] < 1:
                return False
            if not self.store.run("INSERT OR IGNORE INTO look VALUES (?,?,?,?)", name, hashed(voter, name), _pick(pick), who):
                raise Refused("You have looked at this one already. The first look counts.")
            if who != "friend" and not row["example"]:
                self.store.run("UPDATE matter SET wanted=wanted-1 WHERE id=?", name)
                if row["wanted"] == 1:
                    self.store.run("UPDATE matter SET bought=0, payer=NULL WHERE id=?", name)
        return True

    def waiting(self):
        return self.store.all("SELECT id, sheet FROM matter WHERE wanted>0 AND salt IS NULL AND example=0")

    # the bench: looking at the matters of strangers

    def _ticket(self, secret):
        if not isinstance(secret, str) or not 16 <= len(secret) <= 64:
            raise Refused("This is not a ticket. It has 24 letters and digits.")
        name = hashed("ticket", secret)
        self.store.run("INSERT OR IGNORE INTO ticket (id) VALUES (?)", name)
        return self.store.one("SELECT * FROM ticket WHERE id=?", name)

    def next_sheet(self, secret):
        """The sheet on this juror's desk. It stays there until looked at, so nobody can wait for an easy one.
        About every third is a check with a known answer, and the first one always is."""
        with self.store.together():
            mine = self._ticket(secret)
            now = json.loads(mine["now"]) if mine["now"] else None
            if now and "matter" in now:
                row = self.store.one("SELECT wanted, salt FROM matter WHERE id=?", now["matter"])
                if not row or row["salt"] is not None or not row["wanted"]:
                    now = None  # its jury was completed or its envelope opened meanwhile
            if not now:
                now = self._draw(secret, mine)
                self.store.run("UPDATE ticket SET now=? WHERE id=?", json.dumps(now), mine["id"])
        if "check" in now:
            sheet = self._checks[now["check"]]["sheet"]
        else:
            sheet = json.loads(self._matter(now["matter"])["sheet"])
        return {"sheet": {**sheet, "pics": [sheet["pics"][i] for i in now["order"]]}}

    def _draw(self, secret, mine):
        order = secrets.SystemRandom().sample(range(SIZE), SIZE)
        if mine["checks"] and secrets.randbelow(3):
            rows = self.store.all("SELECT id FROM matter WHERE wanted>0 AND salt IS NULL ORDER BY example, random()")
            for row in rows:  # those of real people come before the examples
                if not self.store.one("SELECT 1 FROM look WHERE matter=? AND voter=?", row["id"], hashed(secret, row["id"])):
                    return {"matter": row["id"], "order": order}
        return {"check": secrets.randbelow(len(self._checks)), "order": order}

    def judge(self, secret, pick):
        """A juror's look. Pays one eye for a stranger's matter, if at least half of this juror's checks were right."""
        with self.store.together():
            mine = self._ticket(secret)
            if not mine["now"]:
                raise Refused("There is no line-up on your desk. Load the page again.")
            now = json.loads(mine["now"])
            real = now["order"][_pick(pick)]
            self.store.run("UPDATE ticket SET now=NULL WHERE id=?", mine["id"])
            if "check" in now:
                answer = self._checks[now["check"]]["at"]
                self.store.run("UPDATE ticket SET checks=checks+1, hits=hits+? WHERE id=?", int(real == answer), mine["id"])
                return {"what": "check", "at": now["order"].index(answer), "right": real == answer, "earned": 0}
            row = self.store.one("SELECT * FROM matter WHERE id=?", now["matter"])
            if not row or row["salt"] is not None or not self.look(row["id"], secret, real, "stranger"):
                return {"what": "late", "earned": 0}
            paid = int(mine["hits"] * 2 >= mine["checks"])
            self.store.run("UPDATE ticket SET earned=earned+? WHERE id=?", paid, mine["id"])
            if row["example"]:
                return {"what": "example", "at": now["order"].index(row["at"]), "right": real == row["at"], "earned": paid}
            return {"what": "sealed", "earned": paid}

    def eyes(self, secret):
        mine = self._ticket(secret)
        return {"eyes": mine["earned"] + mine["coins"] // PRICE, "earned": mine["earned"],
                "checks": mine["checks"], "hits": mine["hits"]}
