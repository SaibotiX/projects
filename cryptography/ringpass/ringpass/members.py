"""Members of one gate, in SQLite. The gate counts in memory and syncs; the operator tools ban."""
import sqlite3
import threading
import time
from contextlib import closing

_SCHEMA = """CREATE TABLE IF NOT EXISTS members (
    member TEXT PRIMARY KEY, first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
    requests INTEGER NOT NULL DEFAULT 0, ban_reason TEXT)"""


class Members:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.pending = {}  # member -> [requests, last seen]
        with closing(self._open()) as db, db:
            db.execute(_SCHEMA)
        self.banned = self._read_bans()

    def _open(self):
        return sqlite3.connect(self.path, timeout=20)

    def _read_bans(self):
        with closing(self._open()) as db:
            return dict(db.execute(
                "SELECT member, ban_reason FROM members WHERE ban_reason IS NOT NULL"))

    def _count(self, member, requests):
        with self.lock:
            entry = self.pending.setdefault(member, [0, 0])
            entry[0] += requests
            entry[1] = int(time.time())

    def admitted(self, member):
        self._count(member, 0)

    def seen(self, member):
        self._count(member, 1)

    def sync(self):
        with self.lock:
            pending, self.pending = self.pending, {}
        if pending:
            with closing(self._open()) as db, db:
                db.executemany(
                    "INSERT INTO members (member, first_seen, last_seen, requests) VALUES (?,?,?,?)"
                    " ON CONFLICT (member) DO UPDATE SET last_seen = excluded.last_seen,"
                    " requests = requests + excluded.requests",
                    [(member, at, at, count) for member, (count, at) in pending.items()])
        self.banned = self._read_bans()

    def listing(self):
        with closing(self._open()) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                "SELECT * FROM members ORDER BY requests DESC LIMIT 500")]

    def set_ban(self, member, reason):
        """reason None lifts the ban. False when there is no such member."""
        with closing(self._open()) as db, db:
            return db.execute("UPDATE members SET ban_reason = ? WHERE member = ?",
                              (reason, member)).rowcount == 1
