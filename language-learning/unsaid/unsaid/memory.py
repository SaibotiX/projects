"""What was heard, per learner and session. Only counts are kept, never a sentence."""

import json
import os
import sqlite3
from pathlib import Path

DATA = Path(os.environ.get("UNSAID_DATA") or Path(__file__).resolve().parent.parent / "data")

SCHEMA = """
create table if not exists heard (
    learner text, speaker text, session text, kind text, words integer, counts text, broken text,
    primary key (learner, speaker, session, kind));
create table if not exists invitation (
    id integer primary key, learner text, structure text, echo integer, taken integer);
"""


def add(a, b):
    return {k: a.get(k, 0) + b.get(k, 0) for k in {*a, *b}}


class Memory:
    def __init__(self, folder=DATA):
        Path(folder).mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(Path(folder) / "unsaid.db", isolation_level=None)
        # Written ahead, so that a lesson never waits for a slow disk and a crash breaks nothing.
        self.db.execute("pragma journal_mode = wal")
        self.db.execute("pragma synchronous = normal")
        self.db.executescript(SCHEMA)

    def sessions(self, learner, speaker):
        """[(kind, words, counts, broken)] in the order the sessions began."""
        return [(kind, words, json.loads(counts), json.loads(broken)) for kind, words, counts, broken
                in self.db.execute("select kind, words, counts, broken from heard "
                                   "where learner = ? and speaker = ? order by rowid",
                                   (learner, speaker))]

    def hear(self, learner, speaker, session, kind, words, counts, broken, invitation, taken):
        key = (learner, speaker, session, kind)
        self.db.execute("begin immediate")
        try:
            row = self.db.execute("select words, counts, broken from heard where learner = ? "
                                  "and speaker = ? and session = ? and kind = ?", key).fetchone()
            if row:
                self.db.execute(
                    "update heard set words = ?, counts = ?, broken = ? where learner = ? "
                    "and speaker = ? and session = ? and kind = ?",
                    (row[0] + words, json.dumps(add(json.loads(row[1]), counts)),
                     json.dumps(add(json.loads(row[2]), broken)), *key))
            else:
                self.db.execute("insert into heard values (?, ?, ?, ?, ?, ?, ?)",
                                (*key, words, json.dumps(counts), json.dumps(broken)))
            if invitation:
                self.db.execute("update invitation set taken = ? where id = ?", (taken, invitation))
            self.db.execute("commit")
        except BaseException:
            self.db.execute("rollback")
            raise

    def unhear(self, learner, structure):
        """Takes back the latest counted use by the learner. False if there is none."""
        for row, counts in self.db.execute("select rowid, counts from heard where learner = ? and "
                                           "speaker = 'learner' order by rowid desc", (learner,)):
            counts = json.loads(counts)
            if counts.get(structure):
                counts[structure] -= 1
                if not counts[structure]:
                    del counts[structure]
                self.db.execute("update heard set counts = ? where rowid = ?",
                                (json.dumps(counts), row))
                return True
        return False

    def invite(self, learner, structure, echo):
        return self.db.execute("insert into invitation (learner, structure, echo) values (?, ?, ?)",
                               (learner, structure, echo)).lastrowid

    def invitation(self, learner, number):
        """(structure, echo, taken), or None."""
        return self.db.execute("select structure, echo, taken from invitation "
                               "where learner = ? and id = ?", (learner, number)).fetchone()

    def invitations(self, learner):
        """{structure: (answered, taken without an echo in the question, taken)}"""
        return {s: (n, free or 0, taken or 0) for s, n, free, taken in self.db.execute(
            "select structure, count(*), sum(taken and not echo), sum(taken) from invitation "
            "where learner = ? and taken is not null group by structure", (learner,))}

    def forget(self, learner):
        gone = self.db.execute("delete from heard where learner = ?", (learner,)).rowcount
        gone += self.db.execute("delete from invitation where learner = ?", (learner,)).rowcount
        return gone
