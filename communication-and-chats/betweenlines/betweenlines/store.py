"""What must survive a restart: houses, their seats, sealed boxes, payments."""

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS house (id TEXT PRIMARY KEY, title TEXT, practice INTEGER, made REAL, until REAL,
    place INTEGER UNIQUE, address TEXT);
CREATE TABLE IF NOT EXISTS seat (house TEXT, id INTEGER, label TEXT, by INTEGER, invite TEXT, pass TEXT, card TEXT,
    locker TEXT, gone INTEGER DEFAULT 0, PRIMARY KEY (house, id));
CREATE TABLE IF NOT EXISTS box (id INTEGER PRIMARY KEY, house TEXT, receiver INTEGER, sender INTEGER, batch TEXT,
    sealed TEXT, number INTEGER);
CREATE INDEX IF NOT EXISTS box_of ON box (house, receiver, number);
CREATE INDEX IF NOT EXISTS box_batch ON box (house, batch);
CREATE TABLE IF NOT EXISTS payment (tx TEXT, place INTEGER, amount INTEGER, at REAL, PRIMARY KEY (tx, place));
"""


class Store:
    def __init__(self, folder):
        Path(folder).mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(Path(folder) / "betweenlines.sqlite", check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")  # one wait for the disk per change instead of three
        self._db.execute("PRAGMA secure_delete=ON")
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

    @contextmanager
    def together(self):
        """All or nothing."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")
