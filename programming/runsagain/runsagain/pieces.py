"""The fixed list and the old texts. list.jsonl.xz is what the first block names by its hash; texts.db
holds the texts, and each one has to fit the hash in its line of the list."""

import hashlib
import json
import lzma
import sqlite3
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LIST, TEXTS = HERE / "list.jsonl.xz", HERE / "texts.db"


def text_hash(files):
    """Over names and bytes of all files of a program. Bytes stand as Latin-1 text everywhere."""
    lines = [f"{hashlib.sha256(b.encode('latin-1')).hexdigest()} {path}" for path, b in sorted(files.items())]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


class Piece:
    """An old program: what the list says of it, and its files, those the script made among them."""

    def __init__(self, line, stored):
        self.id, self.name, self.about = line["id"], line["name"], line
        self.files, self.made = stored["files"], set(stored["made"])
        self.script_says, self.recipe = stored["script_says"], stored["recipe"]
        self.licence_says, self.author = stored["licence_says"], stored["author"]
        self.all_text = "\n".join([*self.files.values(), self.licence_says, line["says"], self.author])


class Pieces:
    def __init__(self, listing=LIST, texts=TEXTS):
        body = Path(listing).read_bytes()
        self.sha256 = hashlib.sha256(body).hexdigest()
        self.lines = {}
        for row in lzma.decompress(body).decode().splitlines():
            d = json.loads(row)
            self.lines[d["id"]] = d
        self.order = [i for i, d in self.lines.items() if d["mine"]]
        self.db = sqlite3.connect(f"file:{texts}?mode=ro", uri=True, check_same_thread=False)
        self.get = lru_cache(60)(self._get)

    def __contains__(self, piece):
        return piece in self.lines

    def __getitem__(self, piece):
        return self.get(piece)

    def _get(self, piece):
        row = self.db.execute("select text from texts where id = ?", (piece,)).fetchone()
        if not row:
            raise KeyError(piece)
        stored = json.loads(lzma.decompress(row[0]))
        if text_hash(stored["files"]) != self.lines[piece]["sha256"]:
            raise SystemExit(f"texts.db: {piece} is not the text that the list names")
        return Piece(self.lines[piece], stored)
