"""Brings in the yearly reports of companies, for make_shelf.py.

    python3 -m pip install pyarrow
    python3 tools/fetch.py tools/shelf1.txt FOLDER [quarterly]

shelf1.txt has one company in each line, NUMBER|NAME, the number being the SEC's. FOLDER gets an index
of all reports (once, about 60 MB in small requests; one folder for each data set) and reports.jsonl; a second start goes on where
the first stopped. Source: the data sets alea-institute/kl3m-data-edgar-10-k and -10-q on Hugging
Face, CC BY 4.0, which hold every yearly and quarterly report with its text unchanged. Nobody has to say who they are. The site
asks for pauses with status 429, and this program keeps them.
"""

import collections
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

QUARTERLY = sys.argv[3:] == ["quarterly"]
DATA, REVISION, TYPES = (
    ("alea-institute/kl3m-data-edgar-10-q", "62798a429492eb747fff4d5329d7a8d1f78e0b88", ("10-Q", "10Q", "EX-13")) if QUARTERLY else
    ("alea-institute/kl3m-data-edgar-10-k", "db0a4540aaf4b7409bb07f704d3e17d55bf4db90", ("10-K", "10K", "EX-13")))
TOKENIZER = "https://huggingface.co/alea-institute/kl3m-004-128k-cased/resolve/main/tokenizer.json"
COLUMNS = ["accession", "form", "filing_date", "ciks", "sequence", "document_type", "n_tokens", "text_sha256"]
LAST_YEAR, SHORTEST = 2008, 5000


def get(url, headers={}):
    for attempt in range(12):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
            time.sleep(int(e.headers.get("Retry-After") or 30) + 1)
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"no answer from {url}")


class Remote(io.RawIOBase):
    """A file on the web of which only the needed parts are read."""

    def __init__(self, url, size):
        self.url, self.size, self.at = url, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = {0: 0, 1: self.at, 2: self.size}[whence] + offset
        return self.at

    def read(self, n=-1):
        n = self.size - self.at if n < 0 else n
        if not n:
            return b""
        data = get(self.url, {"Range": f"bytes={self.at}-{self.at + n - 1}"})
        self.at += len(data)
        return data


def index(folder):
    """Paths of one small table for each of the 92 files of the data set, made once."""
    files = json.loads(get(f"https://huggingface.co/api/datasets/{DATA}/tree/{REVISION}/data"))
    out = []
    for f in sorted((f for f in files if f["path"].endswith(".parquet")), key=lambda f: f["path"]):
        path = folder / "index" / Path(f["path"]).name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            remote = Remote(f"https://huggingface.co/datasets/{DATA}/resolve/{REVISION}/{f['path']}", f["size"])
            table = pq.read_table(pa.PythonFile(remote, mode="r"), columns=COLUMNS)
            pq.write_table(table, path.with_suffix(".part"))
            path.with_suffix(".part").rename(path)
        out.append(path)
    return out


def decoder(folder):
    """The words of the tokenizer as bytes; joined they are the text."""
    path = folder / "tokenizer.json"
    if not path.exists():
        path.write_bytes(get(TOKENIZER))
    t = json.loads(path.read_text())
    plain = [*range(33, 127), *range(161, 173), *range(174, 256)]
    code = {chr(b): b for b in plain}
    code |= {chr(256 + i): b for i, b in enumerate(b for b in range(256) if b not in plain)}
    words = {i: bytes(code[c] for c in w) for w, i in t["model"]["vocab"].items() if all(c in code for c in w)}
    words |= {a["id"]: a["content"].encode() for a in t["added_tokens"]}
    return lambda tokens: b"".join(words[i] for i in tokens).decode("utf-8", "replace")


def main():
    names = dict(s.split("|") for s in Path(sys.argv[1]).read_text().splitlines() if s)
    folder = Path(sys.argv[2])
    order, wanted, start = {int(c): i for i, c in enumerate(names)}, collections.defaultdict(list), 0
    for path in index(folder):
        rows = pq.read_table(path, columns=COLUMNS).to_pylist()
        for i, x in enumerate(rows):
            if x["filing_date"].year <= LAST_YEAR and x["document_type"].startswith(TYPES) \
                    and not x["form"].endswith("/A") and x["n_tokens"] > SHORTEST:
                cik = next((int(c) for c in x["ciks"] if c and int(c) in order), None)
                if cik is not None:
                    wanted[cik].append((start + i, x))
        start += len(rows)
    text_of = decoder(folder)
    target = folder / "reports.jsonl"
    done = {(r["accession"], r["sequence"]) for r in map(json.loads, open(target))} if target.exists() else set()
    with open(target, "a") as out:
        for cik in order:
            for row, x in wanted[cik]:
                if (x["accession"], x["sequence"]) in done:
                    continue
                answer = json.loads(get("https://datasets-server.huggingface.co/rows?config=default&split=train&length=1"
                                        f"&dataset={DATA.replace('/', '%2F')}&offset={row}"))["rows"][0]
                if answer["truncated_cells"] or answer["row"]["text_sha256"] != x["text_sha256"]:
                    raise SystemExit(f"row {row} is not the report of the index: the data set has changed")
                text = text_of(answer["row"]["tokens"])
                out.write(json.dumps({
                    "cik": cik, "name": names[str(cik)], "shelf_order": order[cik], "accession": x["accession"],
                    "sequence": x["sequence"], "form": x["form"], "filed": str(x["filing_date"]), "text": text,
                    # Not equal where the data set wrote rare signs in another way; then compare by eye.
                    "same_as_source": hashlib.sha256(text.encode()).hexdigest() == x["text_sha256"]}) + "\n")
                out.flush()
                time.sleep(.5)


main()
