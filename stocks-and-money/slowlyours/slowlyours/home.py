"""The register of one home: its people, things, uses, bills and what the till owes to whom."""

import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from . import rule
from .monero import PICO

FINAL = 10  # blocks after which Monero lets the till spend a payment
FEE_AT_MOST = 10  # a payout waits until the network fee takes less than one part in ten of it
MOST_PEOPLE = 15  # one Monero payment has at most sixteen outputs, one of them the change

TABLES = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS person (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, token TEXT NOT NULL UNIQUE, address TEXT,
  computer INTEGER NOT NULL DEFAULT 0, pocket INTEGER, away TEXT);
CREATE TABLE IF NOT EXISTS thing (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, motif TEXT NOT NULL, place TEXT NOT NULL,
  parts INTEGER NOT NULL, yearly_loss INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS entry (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, thing INTEGER NOT NULL REFERENCES thing,
  person INTEGER NOT NULL REFERENCES person, kind TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS used (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, thing INTEGER NOT NULL REFERENCES thing,
  person INTEGER NOT NULL REFERENCES person, bill INTEGER REFERENCES bill,
  settled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS bill (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, person INTEGER NOT NULL REFERENCES person,
  address TEXT NOT NULL, subaddress INTEGER NOT NULL UNIQUE, due INTEGER NOT NULL,
  lines TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'open', seen INTEGER NOT NULL DEFAULT 0,
  depth INTEGER NOT NULL DEFAULT 0, counted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS payout (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, tx TEXT NOT NULL, raw TEXT NOT NULL,
  fee INTEGER NOT NULL, sent INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS credit (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, person INTEGER NOT NULL REFERENCES person,
  thing INTEGER REFERENCES thing, amount INTEGER NOT NULL, why TEXT NOT NULL,
  payout INTEGER REFERENCES payout);
CREATE TABLE IF NOT EXISTS motion (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, thing INTEGER NOT NULL REFERENCES thing,
  person INTEGER NOT NULL REFERENCES person, kind TEXT NOT NULL, cents INTEGER NOT NULL,
  words TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'open');
CREATE TABLE IF NOT EXISTS agreed (
  motion INTEGER NOT NULL REFERENCES motion, person INTEGER NOT NULL REFERENCES person,
  PRIMARY KEY (motion, person));
CREATE TABLE IF NOT EXISTS note (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, thing INTEGER NOT NULL REFERENCES thing,
  person INTEGER NOT NULL REFERENCES person, words TEXT NOT NULL);
"""


class Refused(Exception):
    """Something a person can put right; the text says how."""


class Home:
    def __init__(self, path: Path | str, new_address):
        """`new_address` gives (address, subaddress number) for a new bill."""
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(TABLES)
        self.new_address = new_address

    # -- small helpers

    def all(self, sql: str, *values) -> list[dict]:
        with self.lock:
            return [dict(row) for row in self.db.execute(sql, values)]

    def one(self, sql: str, *values) -> dict | None:
        rows = self.all(sql, *values)
        return rows[0] if rows else None

    def get(self, key: str, otherwise: str = "") -> str:
        row = self.one("SELECT value FROM meta WHERE key=?", key)
        return row["value"] if row else otherwise

    def set(self, key: str, value) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, str(value)))

    def now(self) -> float:
        return time.time() + float(self.get("ahead", "0"))

    def coins(self, cents: int) -> int:
        return cents * PICO // int(self.get("cents_per_coin", "30000"))

    def cents(self, coins: int) -> float:
        return coins * int(self.get("cents_per_coin", "30000")) / PICO

    # -- people

    def add_person(self, name: str, computer=False, pocket=None, address=None) -> dict:
        name = " ".join(name.split())[:30]
        if not name:
            raise Refused("Please give a name.")
        with self.lock, self.db:
            if self.one("SELECT 1 FROM person WHERE lower(name)=lower(?)", name):
                raise Refused(f"There is already somebody called {name} here. Try another name.")
            if len(self.people()) >= MOST_PEOPLE:
                raise Refused(f"A home has room for {MOST_PEOPLE} people.")
            cursor = self.db.execute(
                "INSERT INTO person (name,token,computer,pocket,address) VALUES (?,?,?,?,?)",
                (name, secrets.token_urlsafe(18), int(computer), pocket, address))
        return self.person(cursor.lastrowid)

    def people(self) -> list[dict]:
        return self.all("SELECT * FROM person ORDER BY id")

    def person(self, number: int) -> dict:
        return self.one("SELECT * FROM person WHERE id=?", number)

    def by_token(self, token: str) -> dict | None:
        return self.one("SELECT * FROM person WHERE token=?", token)

    def set_address(self, who: int, address: str) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE person SET address=? WHERE id=?", (address, who))

    def set_away(self, who: int, place: str | None) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE person SET away=? WHERE id=?", (place, who))

    # -- things

    def add_thing(self, who: int, name: str, motif: str, place: str, cents: int, parts: int,
                  yearly_loss: int, shares: dict[int, int] | None = None, at=None) -> int:
        name, place = " ".join(name.split())[:40], " ".join(place.split())[:60]
        if not name:
            raise Refused("Please give the thing a name.")
        if not 100 <= cents <= 5_000_000:
            raise Refused("The thing should be worth between 1 and 50,000 euros.")
        if not 2 <= parts <= 5000:
            raise Refused("One use should cost less than half of the value, and at least 1/5000 of it.")
        if not 0 <= yearly_loss <= 90:
            raise Refused("The loss per year should be between 0 and 90 percent.")
        shares = shares or {who: rule.WHOLE}
        if sum(shares.values()) != rule.WHOLE or min(shares.values()) < 0:
            raise Refused("The pieces have to add up to 100 percent.")
        with self.lock, self.db:
            number = self.db.execute(
                "INSERT INTO thing (name,motif,place,parts,yearly_loss) VALUES (?,?,?,?,?)",
                (name, motif, place, parts, yearly_loss)).lastrowid
            self._enter(number, who, "add", {"shares": shares, "cents": cents}, at)
        return number

    def _enter(self, thing: int, who: int, kind: str, data: dict, at=None) -> int:
        return self.db.execute(
            "INSERT INTO entry (at,thing,person,kind,data) VALUES (?,?,?,?,?)",
            (at or self.now(), thing, who, kind, json.dumps(data))).lastrowid

    def thing(self, number: int) -> dict | None:
        """The thing as it stands now, replayed from its entries."""
        with self.lock:
            thing = self.one("SELECT * FROM thing WHERE id=?", number)
            if not thing:
                return None
            thing.update(closed=None, history=[])
            for entry in self.all("SELECT * FROM entry WHERE thing=? ORDER BY id", number):
                data = json.loads(entry["data"])
                if entry["kind"] == "add":
                    shares = {int(who): part for who, part in data["shares"].items()}
                    base, since = data["cents"], entry["at"]
                elif entry["kind"] == "buy":
                    before = shares.get(entry["person"], 0)
                    shares, _, _ = rule.buy(shares, entry["person"], data["value"], data["paid"])
                    data["gained"] = shares[entry["person"]] - before
                elif entry["kind"] == "repair":
                    value = rule.worth(base, thing["yearly_loss"], entry["at"] - since)
                    shares = rule.repair(shares, entry["person"], value, data["cents"])
                    base, since = value + data["cents"], entry["at"]
                elif entry["kind"] == "close":
                    thing["closed"] = entry["at"]
                thing["history"].append(entry | {"data": data})
            thing["shares"] = {who: part for who, part in shares.items() if part}
            thing["cents"] = rule.worth(base, thing["yearly_loss"], self.now() - since)
            thing["uses"] = self.one("SELECT count(*) n FROM used WHERE thing=?", number)["n"]
        return thing

    def things(self) -> list[dict]:
        return [self.thing(row["id"]) for row in self.all("SELECT id FROM thing ORDER BY id")]

    def write_note(self, thing: int, who: int, words: str, at=None) -> None:
        words = words.strip()[:400]
        if not words:
            raise Refused("The note is empty.")
        with self.lock, self.db:
            self.db.execute("INSERT INTO note (at,thing,person,words) VALUES (?,?,?,?)",
                            (at or self.now(), thing, who, words))

    # -- using and paying

    def use(self, thing: int, who: int, at=None) -> bool:
        """Counts a use. False if it was free because everything belongs to the user."""
        with self.lock, self.db:
            found = self.thing(thing)
            if not found or found["closed"]:
                raise Refused("This thing is no longer here.")
            if self.person(who)["away"]:
                raise Refused("You have moved out. Say on your card that you are back to use it.")
            owned = not rule.others(found["shares"], who)
            self.db.execute("INSERT INTO used (at,thing,person,settled) VALUES (?,?,?,?)",
                            (at or self.now(), thing, who, int(owned)))
        return not owned

    def undo(self, thing: int, who: int) -> None:
        with self.lock, self.db:
            self.db.execute(
                "DELETE FROM used WHERE id=(SELECT max(id) FROM used WHERE thing=? AND person=? "
                "AND bill IS NULL AND settled=0)", (thing, who))

    def tab(self, who: int) -> list[dict]:
        """What somebody used and has not put on a bill: per thing the uses and their price."""
        with self.lock:
            lines = []
            for row in self.all(
                    "SELECT thing, group_concat(id) ids FROM used WHERE person=? AND settled=0 "
                    "AND bill IS NULL GROUP BY thing", who):
                thing = self.thing(row["thing"])
                if thing["closed"]:
                    continue
                uses = [int(number) for number in row["ids"].split(",")]
                value = self.coins(thing["cents"])
                due = rule.due(thing["shares"], who, value, len(uses), thing["parts"])
                lines.append({"thing": thing["id"], "name": thing["name"], "uses": uses,
                              "value": value, "due": due})
        return lines

    def open_bill(self, who: int) -> dict | None:
        return self.one("SELECT * FROM bill WHERE person=? AND state='open'", who)

    def make_bill(self, who: int) -> dict:
        with self.lock:
            if self.open_bill(who):
                return self.open_bill(who)
            lines = self.tab(who)
            due = sum(line["due"] for line in lines)
            if not due:
                raise Refused("There is nothing to pay.")
            bill = self._bill(who, due, {"uses": lines})
            with self.db:
                self.db.executemany("UPDATE used SET bill=? WHERE id=?",
                                    [(bill["id"], use) for line in lines for use in line["uses"]])
            return bill

    def _bill(self, who: int, due: int, lines: dict) -> dict:
        address, number = self.new_address()
        with self.db:
            made = self.db.execute(
                "INSERT INTO bill (at,person,address,subaddress,due,lines) VALUES (?,?,?,?,?,?)",
                (self.now(), who, address, number, due, json.dumps(lines))).lastrowid
        return self.one("SELECT * FROM bill WHERE id=?", made)

    def cancel_bill(self, who: int) -> None:
        with self.lock, self.db:
            bill = self.open_bill(who)
            if not bill:
                return
            if bill["seen"]:
                raise Refused("Money for this bill has already arrived, so it cannot be taken back.")
            lines = json.loads(bill["lines"])
            if "sale" in lines:
                self.db.execute("UPDATE motion SET state='dropped' WHERE id=?", (lines["sale"],))
            self.db.execute("UPDATE bill SET state='cancelled' WHERE id=?", (bill["id"],))
            self.db.execute("UPDATE used SET bill=NULL WHERE bill=?", (bill["id"],))

    def arrived(self, subaddress: int, seen: int, final: int, depth: int) -> None:
        """Tells what the till's wallet sees at the address of a bill: in all, and beyond doubt."""
        with self.lock, self.db:
            bill = self.one("SELECT * FROM bill WHERE subaddress=?", subaddress)
            if not bill or (seen, depth) == (bill["seen"], bill["depth"]):
                return
            self.db.execute("UPDATE bill SET seen=?, depth=? WHERE id=?", (seen, depth, bill["id"]))
            if bill["state"] == "open":
                if final < bill["due"]:
                    return
                self._settle(bill)
                bill["counted"] = bill["due"]
            extra = final - bill["counted"]
            if extra > 0:
                self._credit(bill["person"], None, extra, "paid too much")
            self.db.execute("UPDATE bill SET counted=? WHERE id=?",
                            (max(final, bill["counted"]), bill["id"]))

    def _credit(self, who: int, thing: int | None, amount: int, why: str) -> None:
        if amount > 0:
            self.db.execute("INSERT INTO credit (at,person,thing,amount,why) VALUES (?,?,?,?,?)",
                            (self.now(), who, thing, amount, why))

    def _settle(self, bill: dict) -> None:
        who, lines = bill["person"], json.loads(bill["lines"])
        for line in lines.get("uses", []):
            thing = self.thing(line["thing"])
            if thing["closed"]:
                self._credit(who, line["thing"], line["due"], "the thing was gone")
                continue
            _, money, excess = rule.buy(thing["shares"], who, line["value"], line["due"])
            self._enter(line["thing"], who, "buy", {
                "value": line["value"], "paid": line["due"], "uses": len(line["uses"])})
            for owner, amount in money.items():
                self._credit(owner, line["thing"], amount, "used by " + self.person(who)["name"])
            self._credit(who, line["thing"], excess, "paid too much")
        if "sale" in lines:
            motion = self.one("SELECT * FROM motion WHERE id=?", lines["sale"])
            shares = rule.others(self.thing(motion["thing"])["shares"], who)
            for owner, amount in rule.divide(bill["due"], shares or {who: 1}).items():
                self._credit(owner, motion["thing"], amount, "sold")
            self._close(motion)
        self.db.execute("UPDATE used SET settled=1 WHERE bill=?", (bill["id"],))
        self.db.execute("UPDATE bill SET state='paid' WHERE id=?", (bill["id"],))

    # -- repairs and endings

    def propose(self, thing: int, who: int, kind: str, cents: int, words: str) -> None:
        words = " ".join(words.split())[:200]
        found = self.thing(thing)
        if not found or found["closed"]:
            raise Refused("This thing is no longer here.")
        if kind not in ("repair", "close") or not 0 <= cents <= 5_000_000:
            raise Refused("Please give the amount in euros.")
        if kind == "repair" and (cents < 100 or not words):
            raise Refused("Say what was repaired and what it cost, one euro or more.")
        with self.lock, self.db:
            if self.one("SELECT 1 FROM motion WHERE thing=? AND state IN ('open','billed')", thing):
                raise Refused("The home is still deciding about something else for this thing.")
            number = self.db.execute(
                "INSERT INTO motion (at,thing,person,kind,cents,words) VALUES (?,?,?,?,?,?)",
                (self.now(), thing, who, kind, cents, words)).lastrowid
        self.decide(number)

    def agree(self, motion: int, who: int) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO agreed VALUES (?,?)", (motion, who))
        self.decide(motion)

    def drop(self, motion: int, who: int) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE motion SET state='dropped' WHERE id=? AND person=? "
                            "AND state='open'", (motion, who))

    def decide(self, number: int) -> None:
        with self.lock:
            motion = self.one("SELECT * FROM motion WHERE id=? AND state='open'", number)
            if not motion:
                return
            who, thing = motion["person"], self.thing(motion["thing"])
            shares = rule.others(thing["shares"], who)
            yes = {row["person"] for row in self.all("SELECT person FROM agreed WHERE motion=?", number)}
            if shares and 2 * sum(shares.get(p, 0) for p in yes) <= sum(shares.values()):
                return
            if motion["kind"] == "repair":
                with self.db:
                    self._enter(thing["id"], who, "repair",
                                {"cents": motion["cents"], "words": motion["words"]})
                    self.db.execute("UPDATE motion SET state='done' WHERE id=?", (number,))
                return
            due = self.coins(motion["cents"]) * sum(shares.values()) // rule.WHOLE
            if not due:
                with self.db:
                    self._close(motion)
                return
            if self.open_bill(who):
                return  # decided again once that bill is paid or taken back
            self._bill(who, due, {"sale": number})
            with self.db:
                self.db.execute("UPDATE motion SET state='billed' WHERE id=?", (number,))

    def _close(self, motion: dict) -> None:
        self._enter(motion["thing"], motion["person"], "close",
                    {"cents": motion["cents"], "words": motion["words"]})
        self.db.execute("UPDATE motion SET state='done' WHERE id=?", (motion["id"],))

    # -- what the till passes on

    def waiting(self) -> dict[int, int]:
        return {row["person"]: row["amount"] for row in self.all(
            "SELECT person, sum(amount) amount FROM credit WHERE payout IS NULL GROUP BY person")}

    def payable(self, fee_for) -> dict[int, int]:
        """Who is paid now. They share the fee equally; `fee_for` tells it for a number of people."""
        have = {p["id"] for p in self.people() if p["address"]}
        owed = {who: amount for who, amount in self.waiting().items() if who in have}
        while owed:
            least = min(owed, key=owed.get)
            if owed[least] * len(owed) >= FEE_AT_MOST * fee_for(len(owed)):
                break
            del owed[least]
        return owed

    def paid_out(self, owed: dict[int, int], tx: str, raw: str, fee: int) -> int:
        """Ties the waiting money of these people to one payment, before it is sent."""
        with self.lock, self.db:
            waiting = self.waiting()
            if {who: waiting.get(who) for who in owed} != owed:
                raise RuntimeError("the till's list changed while a payment was made")
            number = self.db.execute("INSERT INTO payout (at,tx,raw,fee) VALUES (?,?,?,?)",
                                     (self.now(), tx, raw, fee)).lastrowid
            for who in owed:
                self.db.execute("UPDATE credit SET payout=? WHERE person=? AND payout IS NULL",
                                (number, who))
        return number

    def mark_sent(self, payout: int) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE payout SET sent=1, raw='' WHERE id=?", (payout,))

    def balance(self) -> dict:
        """The glass till: what was counted as received was sent on or waits for its owner."""
        counted = self.one("SELECT coalesce(sum(counted),0) n FROM bill")["n"]
        passed = self.one("SELECT coalesce(sum(amount),0) n FROM credit WHERE payout IS NOT NULL")["n"]
        return {"received": counted, "passed_on": passed, "waiting": sum(self.waiting().values())}
