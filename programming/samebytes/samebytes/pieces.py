"""The fixed list of programs to read, and their code.

list.txt.xz has one line for each program: address, first half of the Keccak-256 of its code, compiler
version, size, number of equal copies, block that made it. The list is what the ledger is bound to.
codes.jsonl.xz has the code of the first few thousand, with the known names of the numbers in it;
"python3 -m samebytes fetch" gets more from any Ethereum node. Code is checked against the list and
names against their numbers, so neither the file nor the node has to be trusted.
"""

import hashlib
import json
import lzma
import re
import sqlite3
import threading
from pathlib import Path

from .compiler import TABLE, Refused, compilers
from .evm import Code, split_metadata
from .keccak import checksum, keccak

HERE = Path(__file__).resolve().parent.parent
LINE = re.compile(r"(0x[0-9a-f]{40}) [0-9a-f]{32} (\d+\.\d+\.\d+) (\d{1,5}) \d{1,9} \d{1,10}")
LIST, CODES = HERE / "list.txt.xz", HERE / "codes.jsonl.xz"
# Block numbers at which the years began, for "made in 2021".
YEARS = ((6988615, 2019), (9193266, 2020), (11565019, 2021), (13916166, 2022), (16308190, 2023),
         (18908895, 2024), (21525891, 2025))


def odd(name):
    """Public name lists hold jokes whose hash fits by force; the plainest name comes first."""
    word = name.split("(")[0]
    return sum(c.isdigit() for c in word) + 3 * word.count("_") + len(word) // 25, len(name)


class Piece:
    def __init__(self, line, more):
        self.id, self.hash, self.version, size, copies, block = line.split()
        self.size, self.copies, self.block = int(size), int(copies), int(block)
        self.loaded = more is not None
        if not more:
            return
        d = json.loads(more)
        full = bytes.fromhex(d["code"])
        if keccak(full).hex()[:32] != self.hash:
            raise Refused(f"the code kept for {self.id} is not the code of the list")
        self.at = d["at"]
        self.code = Code(split_metadata(full)[0])
        self.names = {k: n for k, v in d["names"].items()
                      if (n := sorted((x for x in v if keccak(x.encode()).hex()[:8] == k), key=odd)[:3])}
        self.events = {k: v for k, v in d["events"].items() if keccak(v.encode()).hex() == k}
        self.functions = {s: self.names[s] for s in self.code.entries() if s in self.names}

    @property
    def year(self):
        return max((y for b, y in YEARS if self.block >= b), default=2018)

    def constants(self):
        """What the longer numbers in the code may mean: addresses and pieces of text."""
        places, texts = set(), []
        for _, op, arg in self.code.ins:
            if arg and len(arg) == 20 and arg != b"\xff" * 20:
                places.add(checksum(arg.hex()))
            elif arg and len(arg) >= 5:
                s = arg.strip(b"\0")
                if len(s) >= 4 and s != b"NH{q" and all(32 <= c < 127 for c in s) and s.decode() not in texts:
                    texts.append(s.decode())
        return sorted(places), texts


class Pieces:
    """order: addresses as the list has them. sha256: of the list and the table of compilers."""

    def __init__(self, folder, listed=LIST, codes=CODES):
        self.path, self.local, self.cache = Path(folder) / "pieces.db", threading.local(), {}
        self.later = {}     # pieces that blocks of the ledger added to the list
        if not self.path.exists():
            self.unpack(listed, codes)
        db = self.db()
        self.sha256 = db.execute("select sha256 from about").fetchone()[0]
        self.order = [r[0] for r in db.execute("select id from list order by n")]
        self.loaded = {r[0] for r in db.execute("select id from codes")}

    def unpack(self, listed, codes):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_suffix(".new")
        new.unlink(missing_ok=True)
        db = sqlite3.connect(new)
        db.executescript("create table list(n integer primary key, id text unique, line text);"
                         "create table codes(id text primary key, line text);"
                         "create table places(address text, id text);"
                         "create index by_address on places(address); create table about(sha256 text);")
        text = lzma.decompress(Path(listed).read_bytes())
        db.executemany("insert into list values(?,?,?)", (
            (n, line[:42], line) for n, line in enumerate(text.decode().splitlines())))
        db.execute("insert into about values(?)",
                   (hashlib.sha256(text + TABLE.read_bytes()).hexdigest(),))
        with lzma.open(codes, "rt") as f:
            for line in f:
                self.keep(db, line)
        db.commit()
        db.close()
        new.rename(self.path)

    @staticmethod
    def keep(db, line):
        d = json.loads(line)
        db.execute("insert or replace into codes values(?,?)", (d["id"], line.strip()))
        db.executemany("insert into places values(?,?)", [(a, d["id"]) for a in d["at"]])

    def store(self, d):
        """Takes in the code of one more program."""
        piece = Piece(self.line(d["id"]), json.dumps(d))
        db = self.db()
        self.keep(db, json.dumps(d))
        db.commit()
        self.loaded.add(piece.id)

    def db(self):
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(self.path, timeout=30)
        return self.local.db

    def line(self, piece):
        row = self.db().execute("select line from list where id=?", (piece,)).fetchone()
        return row[0] if row else self.later.get(piece)

    def add(self, lines):
        """Takes in lines that continue the list, after checking what can be checked without a node."""
        for line in lines:
            m = LINE.fullmatch(line) if isinstance(line, str) else None
            if not m or m.group(2) not in compilers() or not 200 <= int(m.group(3)) <= 24576:
                raise Refused(f"this line cannot continue the list: {str(line)[:200]}")
            if line[:42] in self and self.later.get(line[:42]) != line:
                raise Refused(f"{line[:42]} is on the list already")
        self.later |= {line[:42]: line for line in lines}

    def __contains__(self, piece):
        return isinstance(piece, str) and self.line(piece) is not None

    def __getitem__(self, piece):
        if piece not in self.cache:
            row = self.db().execute("select line from codes where id=?", (piece,)).fetchone()
            if not row:
                raise Refused(f"the code of {piece} is not on this machine yet: "
                              "python3 -m samebytes fetch gets it")
            if len(self.cache) > 400:
                self.cache.clear()
            self.cache[piece] = Piece(self.line(piece), row[0])
        return self.cache[piece]

    def with_name(self, name):
        """[(piece, known names of numbers in its code)] of the programs here that use such a name."""
        rows = self.db().execute("select id, line from codes where line like ?",
                                 ("%" + re.sub(r"\W", "", name) + "%",)).fetchall()
        for piece, line in rows:
            names = [min(v, key=odd) for v in json.loads(line)["names"].values()]
            if any(name.lower() in n.lower() for n in names):
                yield piece, names

    def has_hash(self, h):
        return self.db().execute("select 1 from list where line like ? limit 1",
                                 (f"%{h}%",)).fetchone() is not None

    def about(self, piece):
        """A piece as the list has it, without its code."""
        return Piece(self.line(piece), None)

    def find(self, address):
        address = address.strip().lower()
        row = self.db().execute("select id from places where address=?", (address,)).fetchone()
        return row[0] if row else address if address in self else None
