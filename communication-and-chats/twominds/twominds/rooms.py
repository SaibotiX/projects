"""Rooms, the people in them and what they say. All rules of behaviour live here and in rules.py."""

import hashlib
import hmac
import json
import random
import secrets
import sqlite3
import threading
from collections.abc import Callable
from contextlib import contextmanager

from . import safety
from .rules import STEPS, paid_steps, shares

MIN_PURSE = 10**10
MAX_PURSE = 10**14
MAX_HOURS = 24 * 14
MAX_PEOPLE = 200
PAUSE = 2  # seconds between two messages of one person

_FIRST = "Amber Brisk Calm Dapper Early Frank Gentle Hazel Idle Jolly Keen Lucid Mellow Noble Odd " \
    "Plum Quiet Rusty Sober Tidy Upbeat Velvet Wry Young Zesty".split()
_LAST = "Anchor Badger Candle Drum Ember Ferry Gull Harbour Inkwell Jackdaw Kettle Lantern Moth " \
    "Needle Otter Pebble Quill Raven Saddle Thistle Umbrella Violin Walnut Yarrow Zephyr".split()

_SCHEMA = """
create table if not exists rooms (
  id text primary key, question text, a text, b text, story text, start int,
  needle int,  -- 0 to 100: how much of the mind is with answer a
  purse int, postage int, received int default 0, hours int, closes_at real, listed int,
  state text, account int, address text, proof text, decision text, reason text,
  later text, later_at real, created real, scripted int
);
create table if not exists people (
  id integer primary key, room text, asker int, name text, key text, address text,
  put_out int default 0, gone int default 0, scripted int, last_said real default 0,
  share int default 0, pay text default 'none', tx text, tx_key text, trouble text
);
create table if not exists entries (
  id integer primary key, room text, kind text, person int, side text, text text, at real,
  before int, after int, about int, steps int default 0, struck int default 0,
  removed int default 0
);
create table if not exists settings (name text primary key, value text);
create table if not exists reports (
  id integer primary key, room text, entry int, reason text, at real, done int default 0
);
"""


class Refused(Exception):
    """Something a person may not do here; the text is shown to them."""


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _text(value: object, name: str, longest: int, needed: bool = True) -> str:
    if not isinstance(value, str):
        raise Refused(f"{name} must be text.")
    value = value.strip()
    if needed and not value:
        raise Refused(f"{name} is empty.")
    if len(value) > longest:
        raise Refused(f"{name} is too long: {longest} characters at most.")
    return value


def _whole(value: object, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise Refused(f"{name} must be a whole number from {low} to {high}.")
    return value


class Rooms:
    def __init__(self, path: str, now: Callable[[], float]):
        self._now = now
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("pragma journal_mode=wal")
        self._db.execute("pragma synchronous=normal")
        self._db.executescript(_SCHEMA)
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)
        self._versions: dict[str, int] = {}

    # --- storage helpers

    @contextmanager
    def _change(self):
        """All or nothing: what happens inside is written together, or not at all."""
        with self._lock:
            if self._db.in_transaction:
                yield
                return
            self._db.execute("begin")
            try:
                yield
            except BaseException:
                self._db.execute("rollback")
                raise
            self._db.execute("commit")

    def _all(self, sql: str, *values) -> list[dict]:
        with self._lock:
            return [dict(row) for row in self._db.execute(sql, values)]

    def _one(self, sql: str, *values) -> dict | None:
        rows = self._all(sql, *values)
        return rows[0] if rows else None

    def _run(self, sql: str, *values) -> int:
        return self._db.execute(sql, values).lastrowid

    def _touch(self, room: str) -> None:
        self._versions[room] = self._versions.get(room, 0) + 1
        self._changed.notify_all()

    def room(self, room: str) -> dict:
        found = self._one("select * from rooms where id=?", room)
        if not found:
            raise Refused("There is no such question. The link may be cut off.")
        return found

    def _person(self, room: str, key: str) -> dict | None:
        return self._one("select * from people where room=? and key=?", room, _hash(key or ""))

    def _member(self, room: str, key: str) -> dict:
        person = self._person(room, key)
        if not person:
            raise Refused("Come in first: this browser has no seat in this room.")
        return person

    def _asker(self, room: str, key: str) -> dict:
        person = self._member(room, key)
        if not person["asker"]:
            raise Refused("Only the person who asked can do that.")
        return person

    def _open_room(self, room: str) -> dict:
        found = self.room(room)
        if found["state"] != "open":
            raise Refused("This conversation is not open.")
        return found

    def _said(self, room: str, entry: object) -> dict:
        found = self._one(
            "select * from entries where id=? and room=? and kind='say'", entry, room
        )
        if not found:
            raise Refused("That message is not here any more.")
        return found

    # --- opening a room

    def ask(self, wish: dict, address: Callable[[str], tuple[int, str]], postage: int,
            scripted: bool = False) -> dict:
        """Create a room that waits for its purse. `address` gives it an account of the wallet."""
        question = _text(wish.get("question"), "The question", 140)
        a, b = (_text(wish.get(side), "Each answer", 28) for side in ("a", "b"))
        story = _text(wish.get("story", ""), "The story", 1500, needed=False)
        name = _text(wish.get("name", ""), "Your name here", 24, needed=False) or self._name()
        if a.lower() == b.lower():
            raise Refused("The two answers are the same.")
        if safety.about_life(question, a, b, story):
            raise Refused(safety.HELP)
        start = _whole(wish.get("start"), "Where you stand", 0, STEPS)
        hours = _whole(wish.get("hours"), "The time", 1, MAX_HOURS)
        purse = _whole(wish.get("purse"), "The purse in piconero", MIN_PURSE, MAX_PURSE)
        room, key = secrets.token_urlsafe(9), secrets.token_urlsafe(24)
        account, pay_to = address(room)
        with self._change():
            self._run(
                "insert into rooms (id, question, a, b, story, start, needle, purse, postage, "
                "hours, listed, state, account, address, created, scripted) "
                "values (?,?,?,?,?,?,?,?,?,?,?,'waiting',?,?,?,?)",
                room, question, a, b, story, start, start, purse, postage, hours,
                int(bool(wish.get("listed"))), account, pay_to, self._now(), int(scripted),
            )
            self._run(
                "insert into people (room, asker, name, key, scripted) values (?,1,?,?,?)",
                room, name, _hash(key), int(scripted),
            )
        return {"id": room, "key": key}

    def received(self, room: str, amount: int) -> None:
        with self._change():
            if self.room(room)["received"] != amount:
                self._run("update rooms set received=? where id=?", amount, room)
                self._touch(room)

    def open(self, room: str, proof: str) -> None:
        """The purse is there and spendable. Whatever was paid beyond the price is added to it."""
        with self._change():
            found = self.room(room)
            self._run(
                "update rooms set state='open', proof=?, purse=received-postage, closes_at=? "
                "where id=? and state='waiting'",
                proof, self._now() + found["hours"] * 3600, room,
            )
            self._touch(room)

    # --- talking

    def _name(self) -> str:
        return f"{random.choice(_FIRST)} {random.choice(_LAST)}"

    def join(self, room: str, name: object = "", scripted: bool = False) -> dict:
        name = _text(name, "The name", 24, needed=False)
        with self._change():
            self._open_room(room)
            taken = {p["name"].lower() for p in self._all(
                "select name from people where room=?", room)}
            if len(taken) >= MAX_PEOPLE:
                raise Refused("This room is full.")
            if name and name.lower() in taken:
                raise Refused("Somebody here already has that name. Take another.")
            while not name or name.lower() in taken:
                name = self._name()
            key = secrets.token_urlsafe(24)
            self._run(
                "insert into people (room, asker, name, key, scripted) values (?,0,?,?,?)",
                room, name, _hash(key), int(scripted),
            )
            self._touch(room)
        return {"key": key, "name": name}

    def say(self, room: str, key: str, text: object, side: object) -> int:
        text = _text(text, "The message", 1500)
        if side not in ("a", "b", "none"):
            raise Refused("Say which answer you speak for, or neither.")
        if safety.about_life(text):
            raise Refused(safety.HELP)
        with self._change():
            self._open_room(room)
            person = self._member(room, key)
            if person["put_out"]:
                raise Refused("The person who asked has put you out of this room.")
            if person["gone"]:
                raise Refused("You have left this room.")
            if not person["scripted"] and self._now() - person["last_said"] < PAUSE:
                raise Refused("One breath between two messages, please.")
            self._run("update people set last_said=? where id=?", self._now(), person["id"])
            entry = self._run(
                "insert into entries (room, kind, person, side, text, at) values (?,'say',?,?,?,?)",
                room, person["id"], "none" if person["asker"] else side, text, self._now(),
            )
            self._touch(room)
            return entry

    def _earned(self, room: str) -> dict[int, int]:
        """Steps each person has moved the needle, without the messages struck as untrue."""
        rows = self._all(
            "select s.person who, sum(m.steps) steps from entries m join entries s on s.id=m.about "
            "where m.room=? and m.kind='move' and s.struck=0 group by s.person", room)
        return {row["who"]: row["steps"] for row in rows if row["steps"]}

    def move(self, room: str, key: str, to: object, about: object = None) -> dict:
        to = _whole(to, "The needle", 0, STEPS)
        with self._change():
            found, asker = self._open_room(room), self._asker(room, key)
            before = found["needle"]
            if to == before:
                raise Refused("The needle is already there.")
            steps = 0
            if about is not None:
                cause = self._said(room, about)
                if cause["person"] == asker["id"]:
                    raise Refused("Your own words cannot earn from your purse.")
                if cause["struck"] or cause["removed"]:
                    raise Refused("That message no longer counts.")
                steps = paid_steps(before, to, sum(self._earned(room).values()))
            self._run("update rooms set needle=? where id=?", to, room)
            self._run(
                "insert into entries (room, kind, person, at, before, after, about, steps) "
                "values (?,'move',?,?,?,?,?,?)",
                room, asker["id"], self._now(), before, to, about, steps,
            )
            self._touch(room)
            return {"steps": steps}

    def strike(self, room: str, key: str, entry: object) -> None:
        """The asker found it untrue: it earns nothing, and its steps go back to the purse."""
        with self._change():
            self._open_room(room)
            asker, said = self._asker(room, key), self._said(room, entry)
            if said["person"] == asker["id"]:
                raise Refused("That is your own message.")
            self._run("update entries set struck=1 where id=?", entry)
            self._touch(room)

    def put_out(self, room: str, key: str, person: object) -> None:
        with self._change():
            self._asker(room, key)
            self._run("update people set put_out=1 where id=? and room=? and asker=0", person, room)
            self._touch(room)

    def leave(self, room: str, key: str) -> None:
        """Takes the person's words with them. What they earned stays theirs."""
        with self._change():
            person = self._member(room, key)
            if person["asker"]:
                raise Refused("You asked, so you close the room instead of leaving it.")
            self._run("update people set gone=1 where id=?", person["id"])
            self._run("update entries set removed=1, text='' where person=? and kind='say'",
                      person["id"])
            self._touch(room)

    # --- ending

    def close(self, room: str, key: str, decision: object, reason: object, to: object) -> None:
        reason = _text(reason, "The reason", 500, needed=False)
        if decision not in ("a", "b", "neither"):
            raise Refused("Say what you decided: one of the two, or neither.")
        with self._change():
            self._open_room(room)
            self._asker(room, key)
            chosen = []
            if not self._earned(room) and self._writers(room):
                if to not in self._writers(room):
                    raise Refused("Nobody moved you, but the purse is still spent. Choose who "
                                  "gets it.")
                chosen = [to]
            self._finish(room, decision, reason, chosen)

    def close_late(self) -> list[str]:
        """End every room whose time is up; the purse goes to its writers without the asker."""
        with self._change():
            late = self._all(
                "select id from rooms where state='open' and closes_at<=?", self._now())
            for row in late:
                self._finish(row["id"], None, "", self._writers(row["id"]))
            return [row["id"] for row in late]

    def _writers(self, room: str) -> list[int]:
        """Who may get the purse when nobody moved the needle. If the asker struck or put out
        everybody, it is everybody again: striking must never bring the purse back to them."""
        rows = self._all(
            "select distinct p.id from people p join entries e on e.person=p.id where p.room=? "
            "and p.asker=0 and e.kind='say' and e.struck=0 and p.put_out=0 and p.gone=0", room)
        rows = rows or self._all(
            "select distinct p.id from people p join entries e on e.person=p.id where p.room=? "
            "and p.asker=0 and e.kind='say'", room)
        return [row["id"] for row in rows]

    def _finish(self, room: str, decision: str | None, reason: str, otherwise: list[int]) -> None:
        asker = self._one("select id from people where room=? and asker=1", room)["id"]
        split = shares(self.room(room)["purse"], self._earned(room), otherwise or [asker])
        for person, amount in split.items():
            self._run("update people set share=?, pay='due' where id=?", amount, person)
        self._run(
            "update rooms set state='closed', closes_at=?, decision=?, reason=? where id=?",
            self._now(), decision, reason, room,
        )
        self._touch(room)

    def later(self, room: str, key: str, text: object) -> None:
        text = _text(text, "The note", 1000)
        with self._change():
            self._asker(room, key)
            if self.room(room)["state"] != "closed":
                raise Refused("Close the room first.")
            self._run("update rooms set later=?, later_at=? where id=?", text, self._now(), room)
            self._touch(room)

    # --- paying out; the wallet side is purse.py

    def set_address(self, room: str, key: str, address: str) -> None:
        with self._change():
            person = self._member(room, key)
            if person["pay"] in ("sending", "sent"):
                raise Refused("Your share is already on its way.")
            self._run("update people set address=?, trouble=null where id=?", address, person["id"])
            self._touch(room)

    def waiting(self) -> list[dict]:
        return self._all("select * from rooms where state='waiting'")

    def owed(self, pay: str = "due") -> dict[str, list[dict]]:
        rows = self._all(
            "select * from people where pay=? and address is not null order by room, id", pay)
        rooms: dict[str, list[dict]] = {}
        for row in rows:
            rooms.setdefault(row["room"], []).append(row)
        return rooms

    def mark(self, room: str, people: list[int], pay: str, tx: str | None = None,
             tx_key: str | None = None, trouble: str | None = None) -> None:
        with self._change():
            for person in people:
                self._run("update people set pay=?, tx=?, tx_key=?, trouble=? where id=?",
                          pay, tx, tx_key, trouble, person)
            self._touch(room)

    # --- reading

    def view(self, room: str, key: str = "", since: int = -1, wait: float = 0) -> dict:
        """The room as this person may see it. Waits up to `wait` seconds for news after `since`."""
        with self._lock:
            self.room(room)
            if self._versions.get(room, 0) == since:
                self._changed.wait_for(lambda: self._versions.get(room, 0) != since, wait)
            found, me = self.room(room), self._person(room, key)
            asker = bool(me and me["asker"])
            if found["state"] == "waiting" and not asker:
                raise Refused("This question is not open yet: its purse has not arrived.")
            earned = self._earned(room)
            people = [
                {
                    "id": p["id"], "name": p["name"], "asker": bool(p["asker"]),
                    "scripted": bool(p["scripted"]), "gone": bool(p["gone"]),
                    "put_out": bool(p["put_out"]), "steps": earned.get(p["id"], 0),
                    "share": p["share"], "sent": p["pay"] == "sent",
                }
                for p in self._all("select * from people where room=? order by id", room)
            ]
            entries = self._all(
                "select id, kind, person, side, text, at, before, after, about, steps, struck, "
                "removed from entries where room=? order by id", room)
            hidden = ("account", "proof") + (() if asker else ("address", "received", "postage"))
            shown = {name: value for name, value in found.items() if name not in hidden}
            mine = me and {
                name: me[name] for name in
                ("id", "name", "asker", "address", "put_out", "gone", "share", "pay", "tx",
                 "tx_key", "trouble")
            }
            return shown | {
                "version": self._versions.get(room, 0), "now": self._now(), "people": people,
                "entries": entries, "me": mine, "steps_paid": sum(earned.values()),
                "writers": self._writers(room),
            }

    def listed(self) -> list[dict]:
        rows = self._all(
            "select id, question, a, b, start, needle, purse, closes_at, state, decision, scripted, "
            "(select count(*) from entries e where e.room=rooms.id and kind='say') said "
            "from rooms where listed=1 and state!='waiting' "
            "order by state desc, closes_at limit 60")
        for row in rows:
            moves = self._all(
                "select after from entries where room=? and kind='move' order by id", row["id"])
            row["path"] = [row["start"]] + [move["after"] for move in moves]
        return rows

    # --- the host

    def report(self, room: str, entry: object, reason: object) -> None:
        reason = _text(reason, "The reason", 300)
        with self._change():
            self.room(room)
            if entry is not None:
                self._said(room, entry)
            self._run("insert into reports (room, entry, reason, at) values (?,?,?,?)",
                      room, entry, reason, self._now())

    def reports(self) -> list[dict]:
        return self._all(
            "select r.id, r.room, r.entry, r.reason, r.at, o.question, o.state, e.text, "
            "e.removed from reports r join rooms o on o.id=r.room "
            "left join entries e on e.id=r.entry where r.done=0 order by r.id")

    def settle_report(self, report: object, action: object) -> None:
        with self._change():
            found = self._one("select * from reports where id=?", report)
            if not found:
                raise Refused("That report is not there.")
            if action == "remove" and found["entry"]:
                self._run("update entries set removed=1, struck=1, text='' where id=?",
                          found["entry"])
            elif action == "close":
                if self.room(found["room"])["state"] == "open":
                    self._finish(found["room"], None, "", self._writers(found["room"]))
                self._run("update rooms set listed=0 where id=?", found["room"])
            elif action != "dismiss":
                raise Refused("Unknown action.")
            self._run("update reports set done=1 where id=?", report)
            self._touch(found["room"])

    # --- small settings that must survive a restart

    def remember(self, name: str, make: Callable[[], object]) -> object:
        with self._change():
            row = self._one("select value from settings where name=?", name)
            if row:
                return json.loads(row["value"])
            value = make()
            self._run("insert into settings values (?,?)", name, json.dumps(value))
            return value


def same(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode(), right.encode())
