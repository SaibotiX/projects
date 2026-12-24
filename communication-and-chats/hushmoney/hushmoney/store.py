"""The database: one connection, one lock, and all-or-nothing changes."""

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS houses(id TEXT PRIMARY KEY, name TEXT, flats INTEGER, cap INTEGER,
    trial INTEGER, skew REAL);
CREATE TABLE IF NOT EXISTS slips(code TEXT PRIMARY KEY, house TEXT);
CREATE TABLE IF NOT EXISTS flats(id TEXT PRIMARY KEY, house TEXT, computer TEXT, spot INTEGER,
    address TEXT);
CREATE TABLE IF NOT EXISTS moves(account TEXT, amount INTEGER, kind TEXT, ref TEXT, at REAL);
CREATE INDEX IF NOT EXISTS moves_account ON moves(account);
CREATE TABLE IF NOT EXISTS paid_in(ref TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS notices(id TEXT PRIMARY KEY, house TEXT, kind TEXT, author TEXT,
    who TEXT, title TEXT, text TEXT, starts REAL, ends REAL, answers_by REAL, state TEXT,
    why TEXT, price INTEGER, music INTEGER);
CREATE TABLE IF NOT EXISTS answers(notice TEXT, flat TEXT, coins INTEGER,
    PRIMARY KEY(notice, flat));
CREATE TABLE IF NOT EXISTS heard(notice TEXT, half INTEGER, flat TEXT,
    PRIMARY KEY(notice, half, flat));
CREATE TABLE IF NOT EXISTS signs(notice TEXT, flat TEXT, sign INTEGER,
    PRIMARY KEY(notice, flat), UNIQUE(notice, sign));
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, notice TEXT, flat TEXT, text TEXT,
    struck INTEGER DEFAULT 0);
"""


class Store:
    def __init__(self, path: Path | str):
        self._base = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._base.row_factory = sqlite3.Row
        self._base.execute("PRAGMA secure_delete = ON")  # erased answers must not stay in the file
        self._base.executescript(TABLES)
        self._lock = threading.RLock()
        self._depth = 0

    @contextmanager
    def change(self):
        """Everything inside happens, or none of it. May be nested."""
        with self._lock:
            if self._depth == 0:
                self._base.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield
            except BaseException:
                self._depth -= 1
                if self._depth == 0:
                    self._base.execute("ROLLBACK")
                raise
            self._depth -= 1
            if self._depth == 0:
                self._base.execute("COMMIT")

    def run(self, sql: str, *values) -> int:
        with self._lock:
            return self._base.execute(sql, values).rowcount

    def rows(self, sql: str, *values) -> list[sqlite3.Row]:
        with self._lock:
            return self._base.execute(sql, values).fetchall()

    def row(self, sql: str, *values) -> sqlite3.Row | None:
        with self._lock:
            return self._base.execute(sql, values).fetchone()

    def close(self) -> None:
        with self._lock:
            self._base.close()
