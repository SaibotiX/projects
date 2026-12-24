"""The database. No table has row numbers or times that would tell in which order people came."""

import sqlite3
import threading
from contextlib import contextmanager

TABLES = """
CREATE TABLE IF NOT EXISTS matter (id TEXT PRIMARY KEY, sheet TEXT, seal TEXT, key TEXT, day INTEGER,
    wanted INTEGER DEFAULT 0, bought INTEGER DEFAULT 0, payer TEXT, at INTEGER, salt TEXT, example INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS look (matter TEXT, voter TEXT, pick INTEGER, who TEXT, PRIMARY KEY (matter, voter)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ticket (id TEXT PRIMARY KEY, coins INTEGER DEFAULT 0, earned INTEGER DEFAULT 0,
    checks INTEGER DEFAULT 0, hits INTEGER DEFAULT 0, now TEXT, place INTEGER UNIQUE, address TEXT) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS payment (tx TEXT, place INTEGER, amount INTEGER, PRIMARY KEY (tx, place)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS refund (id TEXT PRIMARY KEY, ticket TEXT, address TEXT, amount INTEGER, state TEXT,
    tx TEXT, sealed TEXT, note TEXT) WITHOUT ROWID;
"""


class Store:
    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(folder / "lineup.sqlite", check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA secure_delete=ON")
        self._db.executescript(TABLES)

    def all(self, sql, *values):
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    def one(self, sql, *values):
        with self._lock:
            return self._db.execute(sql, values).fetchone()

    def run(self, sql, *values):
        with self._lock:
            return self._db.execute(sql, values).rowcount

    @contextmanager
    def together(self):
        """All or nothing. May be nested; the outermost one decides."""
        with self._lock:
            if self._db.in_transaction:
                yield
                return
            self._db.execute("BEGIN")
            try:
                yield
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")
