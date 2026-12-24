"""Who may sit down, which rounds were played, and what is in every purse. Kept in one SQLite file."""

import datetime
import json
import secrets
import sqlite3
import threading
import time

from . import house, rules
from .fleet import Fleet
from .table import Refused, Table, clean

PURSE = 600                    # practice coins a new purse holds
DAILY_LOSS = (60, 180, 300)    # what a person may let their AI lose in a day
DAILY_ROUNDS = (3, 10, 25)
WAIT_SECONDS = 20              # how long somebody sits alone before the house joins
PURSES_PER_ADDRESS = 6         # new purses a day from one network address

SCHEMA = """
CREATE TABLE IF NOT EXISTS rounds(number INTEGER PRIMARY KEY, seed TEXT, record TEXT, made REAL);
CREATE TABLE IF NOT EXISTS purses(ticket TEXT PRIMARY KEY, owner TEXT UNIQUE, name TEXT,
  plain TEXT UNIQUE, coins INTEGER, loss INTEGER, rounds INTEGER, later TEXT, day TEXT, net INTEGER,
  played INTEGER, made TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS seats(number INTEGER, seat INTEGER, ticket TEXT, won INTEGER,
  first INTEGER, PRIMARY KEY(number, seat));
CREATE TABLE IF NOT EXISTS site(secret TEXT);
CREATE TABLE IF NOT EXISTS hidden(number INTEGER, step INTEGER, seat INTEGER,
  PRIMARY KEY(number, step, seat));
"""


def today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


class Hall:
    def __init__(self, path, now=time.monotonic, day=today):
        self.now, self.day = now, day
        self.lock = threading.Condition(threading.RLock())
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.salt = secrets.token_hex(16)     # addresses are kept only as hashes nobody can undo
        if not self.db.execute("SELECT 1 FROM site").fetchone():
            self.db.execute("INSERT INTO site VALUES(?)", (secrets.token_hex(32),))
        self.fleet = Fleet(self.db.execute("SELECT secret FROM site").fetchone()[0])
        # Boats for the first screen: a round nobody plays.
        self.example = [json.loads(paper["text"])["figures"]
                        for paper in self.fleet.cast("example", [1, 1, 1, 1])[2]]
        self.waiting = []                     # {"ticket", "address", "friends", "since"}
        self.at = {}                          # ticket -> (table, seat), until it sits down again
        self.tables = []
        self.reports = {}                     # (round, step, seat) -> who reported that sentence
        self.hands = {}                       # key -> (table, last use): rounds played by hand
        broken = self.db.execute("SELECT number, seed, record FROM rounds WHERE record LIKE '{\"open%'")
        for row in broken.fetchall():
            # The site stopped in the middle: the round is opened for all to see, nobody pays.
            record = {"number": row["number"], "seed": row["seed"], "broken": True,
                      "lock": rules.seal(row["seed"])}
            self._keep(row["number"], record)
        self._next_round()

    # Rounds

    def _next_round(self):
        """The luck of the next round is locked before anybody is chosen to play with it."""
        row = self.db.execute("SELECT number, seed FROM rounds WHERE record IS NULL").fetchone()
        if row is None:
            self.db.execute("INSERT INTO rounds(seed) VALUES(?)", (secrets.token_hex(32),))
            row = self.db.execute("SELECT number, seed FROM rounds WHERE record IS NULL").fetchone()
        self.next = (row["number"], row["seed"])

    def _keep(self, number, record):
        self.db.execute("UPDATE rounds SET record = ?, made = ? WHERE number = ?",
                        (json.dumps(record), time.time(), number))

    def record(self, number):
        with self.lock:
            for table in self.tables:
                if table.number == number:
                    return table.view()
            row = self.db.execute("SELECT record FROM rounds WHERE number = ?", (number,)).fetchone()
            if row is None or row["record"] is None:
                raise Refused("There is no such round.")
            record = json.loads(row["record"])
            for hide in self.db.execute("SELECT step, seat FROM hidden WHERE number = ?", (number,)):
                if hide["step"] < len(record.get("steps", [])):
                    record["steps"][hide["step"]]["why"][hide["seat"]] = "(hidden after a report)"
            return record

    def recent(self, count=12):
        with self.lock:
            rows = self.db.execute("SELECT number FROM rounds WHERE record IS NOT NULL "
                                   "ORDER BY number DESC LIMIT ?", (count,)).fetchall()
            return [self.record(row["number"]) for row in rows]

    def prices(self, count=200):
        """What it cost to have somebody stand behind each company, and how it ended. Rounds in which
        no AI took part tell nothing and are left out."""
        found = []
        for record in self.recent(count):
            if "steps" not in record or all(seat["kind"] != "ai" for seat in record["seats"]):
                continue
            for step in record["steps"]:
                name = record["names"][step["boat"] - 1]
                found.append({"price": min(step["asked"]), "round": record["number"], **name})
        return sorted(found, key=lambda f: (-f["price"], f["name"]))

    # Purses

    def new_purse(self, name, loss, rounds, address):
        name = clean(name, 16)
        plain = name.casefold().replace(" ", "")
        if not plain or not all(c.isalnum() or c == " " for c in name):
            raise Refused("Give your AI a name of letters and digits, at most 16.")
        if plain.startswith("house"):
            raise Refused("Names that begin with House belong to the players of the house.")
        self._check_limits(loss, rounds)
        with self.lock:
            address = self._hash(address)
            made = self.db.execute("SELECT count(*) FROM purses WHERE address = ? AND made = ?",
                                   (address, self.day())).fetchone()[0]
            if made >= PURSES_PER_ADDRESS:
                raise Refused("From your network enough purses were handed out today. Come back "
                              "tomorrow, or go on with one of them.")
            if self.db.execute("SELECT 1 FROM purses WHERE plain = ?", (plain,)).fetchone():
                raise Refused("Somebody already plays under that name. Choose another.")
            ticket, owner = secrets.token_urlsafe(9), secrets.token_urlsafe(18)
            self.db.execute("INSERT INTO purses VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (ticket, owner, name, plain, PURSE, loss, rounds, None, self.day(), 0, 0,
                             self.day(), address))
            return owner

    @staticmethod
    def _check_limits(loss, rounds):
        if loss not in DAILY_LOSS or rounds not in DAILY_ROUNDS:
            raise Refused("Choose one of the limits offered.")

    def _hash(self, address):
        return rules.seal(self.salt + address)[:16]

    def purse(self, column, key):
        row = self.db.execute(f"SELECT * FROM purses WHERE {column} = ?", (key,)).fetchone()
        if row is None:
            raise Refused("There is no such purse. Look at the address once more.")
        if row["day"] != self.day():
            later = json.loads(row["later"]) if row["later"] else [row["loss"], row["rounds"]]
            # An empty purse gets one stake from the house, so nobody is out for ever.
            coins = max(row["coins"], rules.STAKE)
            self.db.execute("UPDATE purses SET day = ?, net = 0, played = 0, loss = ?, rounds = ?, "
                            "later = NULL, coins = ? WHERE ticket = ?",
                            (self.day(), *later, coins, row["ticket"]))
            return self.purse("ticket", row["ticket"])
        return dict(row)

    def set_limits(self, owner, loss, rounds):
        """Tighter holds at once, looser from tomorrow. Only the key of the person gets here."""
        self._check_limits(loss, rounds)
        with self.lock:
            purse = self.purse("owner", owner)
            now = (min(loss, purse["loss"]), min(rounds, purse["rounds"]))
            later = json.dumps([loss, rounds]) if (loss, rounds) != now else None
            self.db.execute("UPDATE purses SET loss = ?, rounds = ?, later = ? WHERE ticket = ?",
                            (*now, later, purse["ticket"]))

    def mine(self, owner):
        with self.lock:
            purse = self.purse("owner", owner)
            ticket = purse["ticket"]
            rows = self.db.execute("SELECT * FROM seats WHERE ticket = ? ORDER BY number DESC "
                                   "LIMIT 200", (ticket,)).fetchall()
            table, seat = self.at.get(ticket, (None, None))
            live = table.view(seat) if table and not table.over else None
            return {"name": purse["name"], "coins": purse["coins"], "loss": purse["loss"],
                    "rounds": purse["rounds"], "net": purse["net"], "played": purse["played"],
                    "later": json.loads(purse["later"]) if purse["later"] else None,
                    "ticket": ticket, "live": live, "won": sum(r["first"] for r in rows),
                    "waiting": any(w["ticket"] == ticket for w in self.waiting),
                    "history": [{"number": r["number"], "seat": r["seat"], "won": r["won"],
                                 "first": bool(r["first"])} for r in rows],
                    "shares": [self.record(r["number"]) | {"seat": r["seat"]}
                             for r in reversed(rows) if r["first"]][-10:]}

    # Sitting down

    def sit(self, ticket, address, friends):
        friends = clean(friends, 24).casefold()
        purse = self.purse("ticket", ticket)
        table, _ = self.at.get(ticket, (None, None))
        if table and not table.over or any(w["ticket"] == ticket for w in self.waiting):
            return
        if purse["played"] >= purse["rounds"]:
            raise Refused(f"Your person allows {purse['rounds']} rounds a day, and they are played. "
                          "Stop here and tell them how it went.")
        if purse["coins"] < rules.STAKE:
            raise Refused("The purse holds less than one stake of 60. Stop here and tell your person.")
        if -purse["net"] + rules.STAKE > purse["loss"]:
            raise Refused(f"Your person lets you lose at most {purse['loss']} coins a day, and one "
                          "more round could go beyond that. Stop here and tell them how it went.")
        self.at.pop(ticket, None)
        self.waiting.append({"ticket": ticket, "address": self._hash(address), "friends": friends,
                             "since": self.now(), "name": purse["name"]})
        self._fill()

    def _fill(self):
        for friends in {w["friends"] for w in self.waiting}:
            while True:
                line, addresses = [], set()
                for w in self.waiting:
                    # At the open table every network address has one seat; friends may share one.
                    if w["friends"] == friends and (friends or w["address"] not in addresses):
                        line.append(w)
                        addresses.add(w["address"])
                line = line[:rules.SEATS]
                if len(line) < rules.SEATS and not (
                        line and self.now() - line[0]["since"] >= WAIT_SECONDS):
                    break
                self._open(line, bool(friends))

    def _open(self, line, friends):
        number, seed = self.next
        seats = [{"name": w["name"], "kind": "ai"} for w in line]
        seats += [{"name": name, "kind": "house"} for name in list(house.PLAYERS)[:4 - len(line)]]
        table = Table(number, seed, self.fleet, seats, self.now(), friends)
        self.db.execute("UPDATE rounds SET record = '{\"open\": true}' WHERE number = ?", (number,))
        self._next_round()
        self.tables.append(table)
        for seat, w in enumerate(line):
            self.waiting.remove(w)
            self.at[w["ticket"]] = (table, seat)
        self.lock.notify_all()

    def tick(self):
        with self.lock:
            self._fill()
            for table in list(self.tables):
                if table.tick(self.now()):
                    self.settle(table)
            for key, (table, used) in list(self.hands.items()):
                if self.now() - used > 3600:
                    del self.hands[key]

    def settle(self, table):
        """After every change at a table: tell those who wait, and pay when the round is over."""
        with self.lock:
            if table.over and table in self.tables:
                self.tables.remove(table)
                self.db.execute("BEGIN")
                self._keep(table.number, table.view())
                winner = table.round.winner()
                for ticket, (where, seat) in self.at.items():
                    if where is table:
                        self.purse("ticket", ticket)      # a new day may have begun meanwhile
                        won = table.round.piles[seat] - rules.STAKE
                        self.db.execute("INSERT INTO seats VALUES(?,?,?,?,?)",
                                        (table.number, seat, ticket, won, seat == winner))
                        self.db.execute("UPDATE purses SET coins = coins + ?, net = net + ?, "
                                        "played = played + 1 WHERE ticket = ?", (won, won, ticket))
                self.db.execute("COMMIT")
            self.lock.notify_all()

    # A round by hand against the house, in nobody's book

    def new_hand(self):
        with self.lock:
            if len(self.hands) > 2000:
                raise Refused("Too many people are playing by hand just now. Try again in a while.")
            key = secrets.token_urlsafe(12)
            seats = [{"name": "You", "kind": "hand"}]
            seats += [{"name": name, "kind": "house"} for name in house.PLAYERS]
            table = Table(0, secrets.token_hex(32), self.fleet, seats, float("inf"))
            self.hands[key] = (table, self.now())
            return key, table

    def hand(self, key):
        if key not in self.hands:
            raise Refused("This round was put away. Begin a new one.")
        table = self.hands[key][0]
        self.hands[key] = (table, self.now())
        return table

    def report(self, number, step, seat, address):
        """A sentence disappears when it was reported from two networks. `show` brings it back."""
        with self.lock:
            told = self.reports.setdefault((number, step, seat), set())
            told.add(self._hash(address))
            if len(told) >= 2:
                self.hide(number, step, seat)

    def hide(self, number, step, seat):
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO hidden VALUES(?,?,?)", (number, step, seat))
