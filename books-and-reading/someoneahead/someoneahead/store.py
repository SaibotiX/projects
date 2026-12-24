"""The database. Tables have no hidden row numbers, so nothing tells in which order things came."""

import sqlite3
import threading
from contextlib import contextmanager

TABLES = """
CREATE TABLE IF NOT EXISTS setting (name TEXT PRIMARY KEY, value) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS door (id TEXT PRIMARY KEY, title TEXT, voices TEXT, ending TEXT, keeper TEXT,
    until REAL, place INTEGER UNIQUE, address TEXT) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS payment (tx TEXT, place INTEGER, amount INTEGER, PRIMARY KEY (tx, place)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ticket (name BLOB PRIMARY KEY, sealed BLOB, month INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS note (id TEXT PRIMARY KEY, road TEXT, day INTEGER, text TEXT, opens INTEGER,
    checked INTEGER, met INTEGER DEFAULT 0, reports INTEGER DEFAULT 0, example INTEGER DEFAULT 0) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS note_day ON note (road, day);
CREATE TABLE IF NOT EXISTS question (id TEXT PRIMARY KEY, road TEXT, stretch INTEGER, text TEXT,
    checked INTEGER, reports INTEGER DEFAULT 0, example INTEGER DEFAULT 0) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS answer (id TEXT PRIMARY KEY, road TEXT, question TEXT, stretch INTEGER, text TEXT,
    checked INTEGER, reports INTEGER DEFAULT 0, example INTEGER DEFAULT 0) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tally (road TEXT, kind TEXT, day INTEGER, people INTEGER,
    PRIMARY KEY (road, kind, day)) WITHOUT ROWID;
"""


class Store:
    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(folder / "someoneahead.sqlite", check_same_thread=False, isolation_level=None)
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

    def setting(self, name, default=None):
        row = self.one("SELECT value FROM setting WHERE name=?", name)
        return row["value"] if row else default

    def set(self, name, value):
        self.run("INSERT OR REPLACE INTO setting VALUES (?,?)", name, value)

    @contextmanager
    def together(self):
        with self._lock:
            self._db.execute("BEGIN")
            try:
                yield
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")
