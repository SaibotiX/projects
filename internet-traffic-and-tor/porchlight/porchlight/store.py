"""What a porch remembers. Everything a visitor wrote is gone after a fortnight; letters stay longer."""

import sqlite3
import threading
import time

DAY = 86400
NOTE_DAYS, LETTER_DAYS, LOOK_DAYS = 14, 365, 14
NOTES_PER_HOUSE, LETTERS_PER_HOUSE = 200, 200

_TABLES = """
CREATE TABLE IF NOT EXISTS house (onion TEXT PRIMARY KEY, state TEXT, looked REAL, visited REAL,
    lit REAL, closed INTEGER DEFAULT 0, heard INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS day (onion TEXT, day INTEGER, lit INTEGER, PRIMARY KEY (onion, day));
CREATE TABLE IF NOT EXISTS note (id INTEGER PRIMARY KEY AUTOINCREMENT, onion TEXT, time REAL, name TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS word (id INTEGER PRIMARY KEY, onion TEXT, time INTEGER, text TEXT, signature BLOB);
CREATE TABLE IF NOT EXISTS envelope (mark BLOB PRIMARY KEY, onion TEXT, time REAL, letter BLOB, reply BLOB,
    view BLOB, spend BLOB, since INTEGER, vouched INTEGER, watch REAL DEFAULT 0, scanned INTEGER);
CREATE TABLE IF NOT EXISTS coin (key BLOB PRIMARY KEY, mark BLOB, amount INTEGER, height INTEGER,
    offset BLOB, image BLOB, gone INTEGER DEFAULT 0);
"""


class Store:
    def __init__(self, path):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("PRAGMA secure_delete = ON;" + _TABLES)
        self._lock = threading.Lock()
        self.changed = threading.Condition()

    def rows(self, sql, *values):
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    def row(self, sql, *values):
        found = self.rows(sql, *values)
        return found[0] if found else None

    def write(self, sql, *values):
        with self._lock:
            count = self._db.execute(sql, values).rowcount
        with self.changed:
            self.changed.notify_all()
        return count

    def visit(self, onion):
        self.write("INSERT INTO house (onion, visited) VALUES (?, ?) ON CONFLICT (onion) DO UPDATE SET"
                   " visited = excluded.visited", onion, time.time())
        return self.house(onion)

    def still_here(self, onion):
        """A visit that is no news to the others, so it wakes nobody."""
        self.rows("UPDATE house SET visited = ? WHERE onion = ?", time.time(), onion)

    def house(self, onion):
        return self.row("SELECT * FROM house WHERE onion = ?", onion)

    def saw(self, onion, state):
        """Record a look. A look that failed on our own side says nothing about the day."""
        now = time.time()
        if state != "unsure":
            self.write("INSERT INTO day VALUES (?, ?, ?) ON CONFLICT (onion, day) DO UPDATE SET"
                       " lit = max(lit, excluded.lit)", onion, int(now // DAY), int(state == "lit"))
        self.write("UPDATE house SET state = ?, looked = ?, lit = CASE WHEN ? = 'lit' THEN ? ELSE lit END"
                   " WHERE onion = ?", state, now, state, now, onion)

    def days(self, onion):
        """The last fourteen days, oldest first: 1 lit, 0 dark, None nobody looked."""
        today = int(time.time() // DAY)
        seen = {row["day"]: row["lit"] for row in self.rows("SELECT * FROM day WHERE onion = ?", onion)}
        return [seen.get(today - back) for back in range(LOOK_DAYS - 1, -1, -1)]

    def purses(self, onion):
        """Coins not known to be gone: (purses, units, purses the porch cannot vouch for)."""
        rows = self.rows("SELECT e.mark, e.vouched, c.amount, c.image FROM coin c JOIN envelope e USING (mark)"
                         " WHERE e.onion = ? AND c.gone = 0", onion)
        return (len({row["mark"] for row in rows}), sum(row["amount"] for row in rows),
                len({row["mark"] for row in rows if not row["vouched"] or not row["image"]}))

    def tidy(self):
        now = time.time()
        self.write("DELETE FROM note WHERE time < ?", now - NOTE_DAYS * DAY)
        self.write("DELETE FROM day WHERE day < ?", int(now // DAY) - LOOK_DAYS)
        self.write("DELETE FROM coin WHERE mark IN (SELECT mark FROM envelope WHERE time < ?)", now - LETTER_DAYS * DAY)
        self.write("DELETE FROM envelope WHERE time < ?", now - LETTER_DAYS * DAY)
        self.write("DELETE FROM house WHERE visited < ? AND onion NOT IN (SELECT onion FROM envelope UNION"
                   " SELECT onion FROM note UNION SELECT onion FROM word)", now - 30 * DAY)
