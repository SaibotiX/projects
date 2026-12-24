"""Finds a word or phrase in every sentence of every company, and in which yearly reports it stood."""

import gzip
import json
import sqlite3
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "library"
TOO_MANY = 120_000


def _mark() -> str:
    """Changes when the library was built again, so that an old index is not used with new texts."""
    packs = sorted((LIBRARY / "companies").glob("*.gz"))
    return json.dumps([[pack.name, pack.stat().st_size] for pack in packs])


def prepare(folder: Path, tell=print) -> Path:
    """The index is made once, at the first start, from the packed companies."""
    path = folder / "search.sqlite"
    if path.exists():
        with sqlite3.connect(path) as ready:
            row = ready.execute("select value from about").fetchone()
        ready.close()
        if row and row[0] == _mark():
            return path
        path.unlink()
    half = folder / "search.half"
    half.unlink(missing_ok=True)
    base = sqlite3.connect(half)
    base.executescript("""
        pragma journal_mode=off; pragma synchronous=off; pragma page_size=8192;
        create table about(value text);
        create table said(id integer primary key, company text, life integer, reports integer, text text);
        create virtual table words using fts5(text, content='said', content_rowid='id', tokenize='porter unicode61');
    """)
    packs = sorted((LIBRARY / "companies").glob("*.gz"))
    for done, pack in enumerate(packs, 1):
        company = json.loads(gzip.decompress(pack.read_bytes()))
        reports = [0] * len(company["texts"])
        for at, order in enumerate(company["order"]):
            for wording in order:
                reports[wording] |= 1 << at
        base.executemany("insert into said(company, life, reports, text) values(?,?,?,?)", (
            (company["slug"], number, reports[wording], company["texts"][wording])
            for number, life in enumerate(company["lives"]) for wording in life[3]))
        if done % 20 == 0 or done == len(packs):
            tell(f"  reading the reports: {done} of {len(packs)} companies", flush=True)
    base.execute("insert into words(words) values('rebuild')")
    base.execute("insert into about values(?)", (_mark(),))
    base.commit()
    base.close()
    half.rename(path)
    return path


class Search:
    def __init__(self, path: Path):
        self.path = path

    def look(self, phrase: str) -> dict:
        """Per company: how many sentences of each report hold the phrase, with the first and the last of them."""
        parts = [part for part in "".join(c if c.isalnum() else " " for c in phrase).split()][:8]
        if not parts:
            return {"companies": {}}
        base = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        try:
            found = base.execute(
                "select company, life, reports, said.id from words join said on said.id = words.rowid "
                "where words match ? limit ?", ('"' + " ".join(parts) + '"', TOO_MANY + 1)).fetchall()
            if len(found) > TOO_MANY:
                return {"common": True, "companies": {}}
            out: dict[str, dict] = {}
            for company, life, reports, number in found:
                entry = out.setdefault(company, {"counts": {}, "first": None, "last": None})
                bits = [at for at in range(reports.bit_length()) if reports >> at & 1]
                if not bits:
                    continue
                for at in bits:
                    entry["counts"][at] = entry["counts"].get(at, 0) + 1
                if not entry["first"] or bits[0] < entry["first"][0]:
                    entry["first"] = (bits[0], number, life)
                if not entry["last"] or bits[-1] > entry["last"][0]:
                    entry["last"] = (bits[-1], number, life)
            out = {company: entry for company, entry in out.items() if entry["first"]}
            for entry in out.values():
                for end in ("first", "last"):
                    at, number, life = entry[end]
                    text = base.execute("select text from said where id = ?", (number,)).fetchone()[0]
                    entry[end] = {"at": at, "life": life, "text": text}
            return {"companies": out}
        finally:
            base.close()
