"""What must survive a restart: desks, kept answers, open questions, ticks in the book, money."""

import sqlite3
import threading
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS desk (id TEXT PRIMARY KEY, kind TEXT, name TEXT UNIQUE, key TEXT, made REAL,
    used REAL, until REAL DEFAULT 0, place INTEGER UNIQUE, address TEXT);
CREATE TABLE IF NOT EXISTS page (desk TEXT, target TEXT, reply BLOB, plain TEXT, at REAL, times INTEGER DEFAULT 0,
    PRIMARY KEY (desk, target));
CREATE TABLE IF NOT EXISTS question (desk TEXT, target TEXT, first REAL, last REAL, times INTEGER,
    PRIMARY KEY (desk, target));
CREATE TABLE IF NOT EXISTS tick (desk TEXT, deed TEXT, at REAL, PRIMARY KEY (desk, deed));
CREATE TABLE IF NOT EXISTS payment (tx TEXT, place INTEGER, amount INTEGER, at REAL, PRIMARY KEY (tx, place));
CREATE TABLE IF NOT EXISTS refund (id INTEGER PRIMARY KEY, desk TEXT, address TEXT, amount INTEGER, state TEXT,
    tx TEXT, sealed TEXT, note TEXT, at REAL);
"""


class Store:
    def __init__(self, folder):
        Path(folder).mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(Path(folder) / "byhand.sqlite", check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")  # one wait for the disk per change instead of three
        self._db.executescript(TABLES)
        self._lock = threading.RLock()

    def all(self, sql, *values):
        with self._lock:
            return [dict(row) for row in self._db.execute(sql, values).fetchall()]

    def one(self, sql, *values):
        return next(iter(self.all(sql, *values)), None)

    def run(self, sql, *values):
        """The number of rows changed."""
        with self._lock:
            return self._db.execute(sql, values).rowcount

    def together(self):
        """All or nothing: 'with store.together(): ...'."""
        return _Together(self._db, self._lock)


class _Together:
    def __init__(self, db, lock):
        self._db, self._lock = db, lock

    def __enter__(self):
        self._lock.acquire()
        self._db.execute("BEGIN IMMEDIATE")

    def __exit__(self, kind, *_):
        try:
            self._db.execute("ROLLBACK" if kind else "COMMIT")
        finally:
            self._lock.release()
