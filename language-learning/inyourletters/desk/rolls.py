"""Rolls of names: sealed pages this program keeps and cannot read, and what a roll's money buys.

A page is encrypted in the browser and has always the same size, so that its length says nothing.
Who may do what follows from two secrets that never arrive here, only their hashes do: the reading
secret of a roll, and the secret of each name, kept by the browser that wrote it."""

import hashlib
import hmac
import re
import sqlite3
import threading
import time
from pathlib import Path

DAY = 86400
MONTH = 30 * DAY
FREE_DAYS, FREE_NAMES, MOST_NAMES = 7, 5, 400
KEPT_AFTER = 30 * DAY
PAGE = 65536 + 93  # a padded name with a recording, the sender's one-time key, and the seal
HEAD_MOST = 1024
ORDER = 32768 + 28
ID = re.compile(r"[\w-]{22}")

TABLES = """
create table if not exists roll (id text primary key, reader text, head blob, place blob, made integer,
    address text, spot integer);
create table if not exists name (roll text, id text, writer text, page blob, made integer,
    primary key (roll, id));
"""


class Refused(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status


def hashed(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()  # 256 random bits need no slow hash


def paid_until(payments: list[dict], price: int, start: int) -> int:
    """Every payment buys time in proportion, from its arrival or from the end of the time there is,
    whichever is later. Nothing is too small, too large or too late."""
    until = start
    for payment in sorted(payments, key=lambda p: p["timestamp"]):
        until = max(until, payment["timestamp"]) + payment["amount"] * MONTH // price
    return until


class Rolls:
    def __init__(self, folder: Path, wallet, price: int, clock=time.time):
        self.wallet, self.price, self.clock = wallet, price, clock
        self.lock = threading.RLock()
        self.db = sqlite3.connect(folder / "rolls.db", check_same_thread=False, isolation_level=None)
        self.db.executescript("pragma journal_mode=truncate; pragma secure_delete=on;" + TABLES)
        self.recent: dict[str, list[float]] = {}

    def _flood(self, what: str, most: int) -> None:
        """At most `most` of one kind in a minute; counts only, no addresses of visitors."""
        now = self.clock()
        times = [t for t in self.recent.get(what, []) if now - t < 60]
        if len(times) >= most:
            raise Refused(429, "Too many at once. Wait a minute and try again.")
        self.recent[what] = [*times, now]
        if len(self.recent) > 5000:
            self.recent = {k: v for k, v in self.recent.items() if now - v[-1] < 60}

    def _roll(self, roll: str) -> tuple:
        row = self.db.execute("select id, reader, head, place, made, address, spot from roll where id=?", (roll,)).fetchone()
        if not row:
            raise Refused(404, "This roll is not here. It may have been removed, or its time is long over.")
        return row

    def _reader(self, roll: str, secret: str) -> tuple:
        row = self._roll(roll)
        if not hmac.compare_digest(row[1], hashed(secret)):
            raise Refused(403, "This link does not open the roll. Copy the whole link, to its last letter.")
        return row

    def standing(self, row: tuple) -> dict:
        free = row[4] + FREE_DAYS * DAY
        if not self.wallet:
            return {"until": free + 10 * 365 * DAY, "most": MOST_NAMES, "paid": 0, "arriving": 0, "held": 0}
        found = self.wallet.call("get_transfers", **{"in": True}, pool=True, account_index=0, subaddr_indices=[row[6]])
        good = [e for e in found.get("in", []) if not (e.get("unlock_time", 0) and e.get("locked", True))]
        paid = sum(e["amount"] for e in good)
        return {
            "until": paid_until(good, self.price, free), "most": MOST_NAMES if paid else FREE_NAMES, "paid": paid,
            "arriving": sum(e["amount"] for e in found.get("pool", [])),
            "held": sum(e["amount"] for e in found.get("in", [])) - paid,
        }

    def create(self, roll: str, reader: str, head: bytes) -> None:
        if not ID.fullmatch(roll) or not re.fullmatch(r"[0-9a-f]{64}", reader) or not 0 < len(head) <= HEAD_MOST:
            raise Refused(400, "This roll could not be read.")
        with self.lock:
            if self.db.execute("select 1 from roll where id=?", (roll,)).fetchone():
                raise Refused(409, "This roll exists already.")
            self._flood("create", 20)
            made = self.wallet.call("create_address", account_index=0) if self.wallet else {"address": "", "address_index": 0}
            self.db.execute("insert into roll values (?,?,?,null,?,?,?)",
                            (roll, reader, head, int(self.clock()), made["address"], made["address_index"]))

    def door(self, roll: str) -> dict:
        """What somebody sees who was asked for a name."""
        row = self._roll(roll)
        standing = self.standing(row)
        return {"head": row[2], "open": standing["until"] > self.clock()}

    def put(self, roll: str, name: str, secret: str, page: bytes) -> None:
        if not ID.fullmatch(name) or len(secret) < 20 or len(page) != PAGE:
            raise Refused(400, "This name could not be read.")
        with self.lock:
            row = self._roll(roll)
            before = self.db.execute("select writer from name where roll=? and id=?", (roll, name)).fetchone()
            if before and not hmac.compare_digest(before[0], hashed(secret)):
                raise Refused(403, "Only the browser that wrote this name can change it.")
            self._flood(roll, 60)
            standing = self.standing(row)
            if standing["until"] <= self.clock():
                raise Refused(402, "The time of this roll is over. Whoever made it can add time; then try again.")
            count = self.db.execute("select count(*) from name where roll=?", (roll,)).fetchone()[0]
            if not before and count >= standing["most"]:
                raise Refused(402, f"This roll is full: it holds {standing['most']} names. Tell whoever made it.")
            self.db.execute("insert into name values (?,?,?,?,?) on conflict (roll, id) do update set page=excluded.page",
                            (roll, name, hashed(secret), page, int(self.clock())))

    def drop(self, roll: str, name: str, secret: str) -> None:
        """The reader of the roll or the writer of the name takes it out."""
        with self.lock:
            row = self._roll(roll)
            writer = self.db.execute("select writer from name where roll=? and id=?", (roll, name)).fetchone()
            if not writer or hashed(secret) not in (writer[0], row[1]):
                raise Refused(403, "This name is not yours to take out.")
            self.db.execute("delete from name where roll=? and id=?", (roll, name))

    def look(self, roll: str, secret: str) -> dict:
        row = self._reader(roll, secret)
        names = self.db.execute("select id, made from name where roll=? order by made, rowid", (roll,)).fetchall()
        return {"head": row[2], "place": row[3], "names": [{"id": n, "made": m} for n, m in names],
                "address": row[5], **self.standing(row)}

    def page(self, roll: str, name: str, secret: str) -> bytes:
        self._reader(roll, secret)
        found = self.db.execute("select page from name where roll=? and id=?", (roll, name)).fetchone()
        if not found:
            raise Refused(404, "This name has been taken out.")
        return found[0]

    def arrange(self, roll: str, secret: str, order: bytes) -> None:
        if len(order) != ORDER:
            raise Refused(400, "This order could not be read.")
        with self.lock:
            self._reader(roll, secret)
            self._flood(roll, 60)
            self.db.execute("update roll set place=? where id=?", (order, roll))

    def remove(self, roll: str, secret: str) -> None:
        with self.lock:
            self._reader(roll, secret)
            self._forget(roll)

    def _forget(self, roll: str) -> None:
        self.db.execute("delete from name where roll=?", (roll,))
        self.db.execute("delete from roll where id=?", (roll,))

    def address(self, roll: str, secret: str) -> str:
        return self._reader(roll, secret)[5]

    def sweep(self) -> int:
        """Forgets rolls whose time ended more than 30 days ago."""
        gone = 0
        for (roll,) in self.db.execute("select id from roll where made < ?", (self.clock() - KEPT_AFTER,)).fetchall():
            with self.lock:
                if self.standing(self._roll(roll))["until"] + KEPT_AFTER < self.clock():
                    self._forget(roll)
                    gone += 1
        return gone
