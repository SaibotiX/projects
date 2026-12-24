"""A desk: the letters that wait on it, what became of them, and the answers that stay."""

import hashlib
import hmac
import itertools
import json
import queue
import secrets
import threading
import time
from collections import deque
from urllib.parse import unquote

from . import book, wire
from .pages import question_of

COUNT = itertools.count(1)
OWN = "browser"  # a visitor that is no computer guest
SHOWN = 6000  # characters of a letter or reply shown on the desk


class Exchange:
    """One request and what was sent back for it."""

    def __init__(self, who, line, request, status="waiting"):
        self.id, self.who, self.line, self.request = next(COUNT), who, line, request
        self.at, self.ended = time.time(), None
        self.status = status  # arriving, waiting, sending, open, done, short, gone, silent, kept
        self.pieces = []  # (time, bytes)
        self.inbox = queue.Queue()

    @property
    def sent(self):
        return b"".join(data for _, data in self.pieces)

    @property
    def reply(self):
        return wire.parse_reply(self.sent)

    def view(self):
        return {"id": self.id, "who": self.who, "line": self.line, "at": self.at, "ended": self.ended,
                "status": self.status, "method": self.request.method, "target": self.request.target,
                "question": question_of(self.request.target), "letter": _text(self.request.raw + self.request.body),
                "reply": _text(self.sent), "size": len(self.sent), "pieces": len(self.pieces)}


def _text(data):
    text = data.decode("utf-8", "replace").replace("\r\n", "\n")
    return text if len(text) <= SHOWN else text[:SHOWN] + f"\n[… {len(text) - SHOWN} more characters]"


def place_of(target):
    """Two spellings of one address: /Stove, /stove/ and /stove?x=1 are the same page of a house."""
    return unquote(target.split("?")[0]).lower().rstrip("/") or "/"


class Desk:
    def __init__(self, store, row):
        self.id, self.kind, self.key = row["id"], row["kind"], row["key"]
        self.practice = self.kind == "practice"
        self.changed = threading.Condition(threading.RLock())
        self.version = 0
        self.history = deque(maxlen=300)
        self.guest = None  # the computer guest at the door: {id, name, busy, says, good}
        self.dismiss = lambda: None  # sends that guest away
        self.watchers = []  # addresses from which the desk is open right now
        self._store = store

    def bump(self):
        with self.changed:
            self.version += 1
            self.changed.notify_all()

    # what stays

    def pages(self):
        return self._store.all("SELECT target, reply, plain, at, times FROM page WHERE desk=? ORDER BY target", self.id)

    def page(self, target):
        exact = self._store.one("SELECT * FROM page WHERE desk=? AND target=?", self.id, target)
        if exact:
            return exact
        near = self._store.all("SELECT target FROM page WHERE desk=?", self.id)
        match = next((row["target"] for row in near if place_of(row["target"]) == place_of(target)), None)
        return match and self._store.one("SELECT * FROM page WHERE desk=? AND target=?", self.id, match)

    def keep(self, target, reply, plain=None):
        with self._store.together():
            for row in self._store.all("SELECT target FROM page WHERE desk=?", self.id):
                if place_of(row["target"]) == place_of(target):
                    self._store.run("DELETE FROM page WHERE desk=? AND target=?", self.id, row["target"])
            self._store.run("INSERT INTO page (desk, target, reply, plain, at) VALUES (?,?,?,?,?)", self.id, target,
                            reply, json.dumps(plain) if plain else None, time.time())
            self._forget(target)
        self.bump()

    def unkeep(self, target):
        self._store.run("DELETE FROM page WHERE desk=? AND target=?", self.id, target)
        self.bump()

    def used(self, target):
        self._store.run("UPDATE page SET times=times+1 WHERE desk=? AND target=?", self.id, target)

    def questions(self):
        return self._store.all("SELECT target, first, last, times FROM question WHERE desk=? ORDER BY last DESC", self.id)

    def drop_question(self, target):
        self._forget(target)
        self.bump()

    def _forget(self, target):
        for row in self._store.all("SELECT target FROM question WHERE desk=?", self.id):
            if place_of(row["target"]) == place_of(target):
                self._store.run("DELETE FROM question WHERE desk=? AND target=?", self.id, row["target"])

    # letters

    def arrive(self, exchange):
        with self.changed:
            self.history.append(exchange)
            if not self.practice and exchange.status == "waiting" and exchange.request.method == "GET":
                same = next((q["target"] for q in self.questions()
                             if place_of(q["target"]) == place_of(exchange.request.target)), exchange.request.target)
                if len(self.questions()) < 500:
                    self._store.run("INSERT INTO question VALUES (?,?,?,?,1) ON CONFLICT DO UPDATE SET last=excluded.last,"
                                    " times=times+1", self.id, same, exchange.at, exchange.at)
        self.judge()
        self.bump()

    def waiting(self):
        return [e for e in self.history if e.status in ("waiting", "open", "short")]

    def end(self, exchange, status):
        exchange.status, exchange.ended = status, time.time()
        self.judge()
        self.bump()

    def withdraw(self, exchange):
        """Takes back an unfinished letter once the whole one is there."""
        with self.changed:
            self.history.remove(exchange)

    def _find(self, number, status=("waiting", "open", "short")):
        return next((e for e in self.history if e.id == number and e.status in status), None)

    def answer(self, number, target, text, more=False, count=False, keep=False, plain=None):
        """Sends a reply down the line of a letter. In a house it goes to everybody who waits for that
        address. Returns how many got it; none is an error only if it is not kept either."""
        data = wire.typed(text, count)
        with self.changed:
            letter = self._find(number)
            if letter:
                target = letter.request.target
            lines = [letter] if letter else []
            if not self.practice and (not letter or letter.status == "waiting" and letter.request.method == "GET"):
                lines += [e for e in self.waiting() if e is not letter and e.status == "waiting"
                          and e.request.method == "GET" and place_of(e.request.target) == place_of(target)]
            keep = keep and (not letter or letter.request.method == "GET")
            if not lines and not keep:
                raise LookupError("That visitor has already gone, so nothing was sent.")
            if keep:
                whole = (letter.sent if letter else b"") + data
                self.keep(target.split("?")[0] if not self.practice else target, whole, plain)
            for exchange in lines:
                if not more:
                    exchange.status = "sending"  # so that no second reply is laid on the same letter
                exchange.inbox.put(("send", data, more))
        return len(lines)

    def hang_up(self, number):
        letter = self._find(number, ("arriving", "waiting", "open", "short"))
        if not letter:
            raise LookupError("That line is already closed.")
        letter.inbox.put(("hang up", b"", False))

    # the book

    def ticks(self):
        return [row["deed"] for row in self._store.all("SELECT deed FROM tick WHERE desk=?", self.id)]

    def tick(self, deed):
        if self._store.run("INSERT OR IGNORE INTO tick VALUES (?,?,?)", self.id, deed, time.time()):
            self.bump()

    def judge(self):
        if self.practice:
            with self.changed:
                history, done = list(self.history), set(self.ticks())
            for deed in book.happened(history, done):
                self.tick(deed)

    def fresh(self):
        """A new day: hangs up on everybody and forgets letters and kept answers, but not the book."""
        with self.changed:
            for exchange in self.waiting():
                exchange.inbox.put(("hang up", b"", False))
            self.dismiss()
            self.history.clear()
            self._store.run("DELETE FROM page WHERE desk=?", self.id)
        self.bump()

    def view(self):
        """Everything the desk shows, apart from what the till knows."""
        with self.changed:
            recent = list(self.history)[-40:]
            held = [e for e in self.waiting() if e not in recent]
            kept = [{"target": p["target"], "question": question_of(p["target"]), "times": p["times"], "at": p["at"],
                     "reply": _text(p["reply"]), "plain": json.loads(p["plain"]) if p["plain"] else None}
                    for p in self.pages()]
            return {"version": self.version, "now": time.time(), "letters": [e.view() for e in held + recent],
                    "pages": kept, "guest": self.guest,
                    "ticks": self.ticks(), "ready": book.delivered(self.history) if self.practice else [],
                    "questions": [dict(q, question=question_of(q["target"])) for q in self.questions()]}


class Desks:
    """All desks. An open one is an object in memory, because connections hang on it."""

    def __init__(self, store):
        self._store, self._open, self._lock = store, {}, threading.Lock()

    def make(self, kind, name):
        """(desk, key). The key is shown once and only its fingerprint is stored."""
        key = "-".join("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(5)) for _ in range(5))
        number, now = secrets.token_hex(5), time.time()
        self._store.run("INSERT INTO desk (id, kind, name, key, made, used) VALUES (?,?,?,?,?,?)", number, kind,
                        name or f"practice-{number}", _print(key), now, now)
        return self.by_id(number), key

    def by_id(self, number):
        with self._lock:
            if number not in self._open:
                row = self._store.one("SELECT * FROM desk WHERE id=?", number)
                if not row:
                    return None
                self._open[number] = Desk(self._store, row)
            return self._open[number]

    def by_name(self, name):
        row = self._store.one("SELECT id FROM desk WHERE name=?", name)
        return row and self.by_id(row["id"])

    def enter(self, number, key):
        desk = self.by_id(number)
        if desk and hmac.compare_digest(desk.key, _print(key.strip().lower())):
            self._store.run("UPDATE desk SET used=? WHERE id=? AND used<?", time.time(), number, time.time() - 3600)
            return desk
        return None

    def by_key(self, key):
        row = self._store.one("SELECT id FROM desk WHERE key=?", _print(key.strip().lower()))
        return row and self.by_id(row["id"])

    def sweep(self):
        """Forgets practice desks nobody opened for sixty days."""
        for row in self._store.all("SELECT id FROM desk WHERE kind='practice' AND used<?", time.time() - 60 * 86400):
            desk = self.by_id(row["id"])
            if not desk.watchers:
                for table in ("page", "question", "tick"):
                    self._store.run(f"DELETE FROM {table} WHERE desk=?", row["id"])
                self._store.run("DELETE FROM desk WHERE id=?", row["id"])
                with self._lock:
                    self._open.pop(row["id"], None)


def _print(key):
    return hashlib.sha256(key.encode()).hexdigest()
