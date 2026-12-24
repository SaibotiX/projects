"""What one host remembers, in one SQLite file."""

import json
import sqlite3
import threading

from .keys import Note

TABLES = """
create table if not exists kv(k text primary key, v text);
create table if not exists page(id text primary key, terms text, day int, dropped int, reason text, forgot int,
  asleep int);
create table if not exists version(page text, n int, hash text, body text, pen text, sig text, day int, verdict text,
  primary key(page, hash));
create table if not exists note(name text primary key, kind text, page text, day int, body text, sigs text);
create index if not exists note_page on note(page, kind, day);
create table if not exists income(page text, purse int, txid text, amount int, day int, pid text,
  primary key(page, purse, txid));
create table if not exists purse(page text, n int, wallet text, address text, primary key(page, n));
create table if not exists complaint(ticket text primary key, page text, text text, day int, answer text);
create table if not exists reported(page text, pid text, state text, primary key(page, pid));
create table if not exists trouble(day int, text text, times int, primary key(day, text));
"""


class Store:
    def __init__(self, path):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._lock, self._changes = threading.RLock(), {}
        # secure_delete: a dropped page must be gone from the file, not only from its index.
        for line in ("pragma journal_mode=wal", "pragma synchronous=normal", "pragma secure_delete=on"):
            self._db.execute(line)
        self._db.executescript(TABLES)

    def all(self, sql, *values):
        with self._lock:
            return [dict(row) for row in self._db.execute(sql, values).fetchall()]

    def one(self, sql, *values):
        return next(iter(self.all(sql, *values)), None)

    def run(self, sql, *values):
        with self._lock:
            count = self._db.execute(sql, values).rowcount
            if count:
                self._touch("")
            return count

    def _touch(self, page):
        self._changes[page] = self._changes.get(page, 0) + 1

    def state(self, page):
        """Differs whenever something about this page may have been written since."""
        return self._changes.get(page, 0), self._changes.get("", 0)

    def get(self, key, default=None):
        row = self.one("select v from kv where k=?", key)
        return json.loads(row["v"]) if row else default

    def put(self, key, value):
        self.run("insert or replace into kv values(?,?)", key, json.dumps(value))

    def note(self, name):
        row = self.one("select body, sigs from note where name=?", name)
        return Note(row["body"], json.loads(row["sigs"])) if row else None

    def has(self, note):
        old = self.note(note.name)
        return bool(old) and set(note.sigs) <= set(old.sigs)

    def notes(self, page, *kinds, since=0):
        marks = ",".join("?" * len(kinds))
        return [Note(r["body"], json.loads(r["sigs"])) for r in self.all(
            f"select body, sigs from note where page=? and kind in ({marks}) and day>=? order by day, name",
            page, *kinds, since)]

    def keep(self, note):
        """Stores a note or adds signatures to it. True when that was news."""
        with self._lock:
            old = self.note(note.name)
            if old and set(note.sigs) <= set(old.sigs):
                return False
            sigs = {**note.sigs, **(old.sigs if old else {})}
            self._touch(note.says["page"])
            self._db.execute("insert or replace into note values(?,?,?,?,?,?)", (note.name, note.says["kind"], note.says["page"],
                             note.says["day"], note.body, json.dumps(sigs)))
            return True

    def income(self, page, purse, found):
        """Replaces what this purse took in, but keeps the day on which each coin was first seen."""
        with self._lock:
            seen = {r["txid"]: r["day"] for r in self.all("select txid, day from income where page=? and purse=?", page, purse)}
            self._touch(page)
            self._db.execute("begin")
            self._db.execute("delete from income where page=? and purse=?", (page, purse))
            self._db.executemany("insert into income values(?,?,?,?,?,?)", [
                (page, purse, f["txid"], f["amount"], min(f["day"], seen.get(f["txid"], f["day"])), f["pid"]) for f in found])
            self._db.execute("commit")

    def trouble(self, day, text):
        self.run("insert into trouble values(?,?,1) on conflict(day, text) do update set times=times+1", day, text[:400])
        self.run("delete from trouble where day<?", day - 90)

    def erase_content(self, page):
        self.run("delete from version where page=?", page)
        self._db.execute("pragma wal_checkpoint(truncate)")
