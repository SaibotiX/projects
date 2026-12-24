"""Fetches the yearly reports of the companies in library/companies.txt for build.py.

    python3 -m pip install --target <packages> duckdb pyarrow
    PYTHONPATH=<packages> python3 tools/fetch.py <folder for texts> [company ...]
    python3 tools/build.py <folder for texts> [company ...]

Source: huggingface.co/datasets/alea-institute/kl3m-data-edgar-10-k, version 1.2, CC BY 4.0. Its 92 files
hold every report as numbers of a word list, in no order of companies, so about 1,400 blocks of 12 MB are
read, 17 GB in all: 40 minutes with four at a time. It can be stopped and started again. The stock market
authority's own site is not asked, because it wants a contact address with every request.
"""

import gzip
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).parent))
from build import companies

FILES = 92
SOURCE = "https://huggingface.co/datasets/alea-institute/kl3m-data-edgar-10-k/resolve/main/data/train-%05d-of-00092.parquet"
WORDS = "https://huggingface.co/alea-institute/kl3m-004-128k-cased/resolve/main/tokenizer.json"
MAIN = ("10-K", "10-K405", "10-KT", "10-KT405", "10-K405T")
BLOCK = 1000


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


ASKING = urllib.request.build_opener(_Stay)
STORES: dict[str, str] = {}


def _store(address: str) -> str:
    """The site counts questions (3,000 in five minutes for everybody at one connection), so it is asked
    once per file where the file lies; the stretches then come from that store. A full count is waited out."""
    for _ in range(30):
        try:
            answer = ASKING.open(urllib.request.Request(address, method="HEAD"), timeout=60)
        except urllib.error.HTTPError as error:
            answer = error
        except OSError:
            time.sleep(10)
            continue
        if answer.status in (301, 302, 303, 307, 308):
            return urllib.parse.urljoin(address, answer.headers["Location"])
        if answer.status == 200:
            return address
        left = re.search(r"t=(\d+)", answer.headers.get("RateLimit") or "")
        time.sleep(int(left[1]) + 5 if left else 60)
    raise SystemExit(f"{address} does not answer.")


def load(address: str, start: int = 0, stop: int = 0) -> tuple[bytes, int]:
    """Bytes start to stop, or all, and the size of the whole file."""
    for attempt in range(8):
        if address not in STORES:
            STORES[address] = _store(address)
        try:
            request = urllib.request.Request(STORES[address], headers={"Range": f"bytes={start}-{stop - 1}"} if stop else {})
            with urllib.request.urlopen(request, timeout=90) as answer:
                content, whole = answer.read(), int(answer.headers.get("Content-Range", "/0").split("/")[1])
            if not stop or len(content) == min(stop, whole) - start:
                return content, whole
        except urllib.error.HTTPError:
            STORES.pop(address, None)     # the address of a store is good for a while only
        except OSError as error:
            print(f"  again: {error}", flush=True)
        time.sleep(3 * (attempt + 1))
    raise SystemExit(f"{address} does not answer.")


class Remote(io.RawIOBase):
    """A file over there of which single stretches are held here."""

    def __init__(self, address: str):
        self.address, self.at = address, 0
        self.size = load(address, 0, 1)[1]
        self.end = (self.size - 2_000_000, load(address, self.size - 2_000_000, self.size)[0])
        self.held = [self.end]

    readable = seekable = lambda self: True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = offset + (0, self.at, self.size)[whence]
        return self.at

    def hold(self, start: int, stop: int):
        self.held = [self.end, (start, load(self.address, start, stop)[0])]

    def read(self, count=-1):
        count = self.size - self.at if count < 0 else count
        start, self.at = self.at, self.at + count
        for place, content in self.held:
            if place <= start and start + count <= place + len(content):
                return content[start - place : start - place + count]
        return load(self.address, start, start + count)[0]


def contents(folder: Path) -> duckdb.DuckDBPyConnection:
    """What the 92 files hold, without the texts."""
    base = duckdb.connect(str(folder / "contents.duckdb"))
    base.execute("install httpfs; load httpfs; set memory_limit='1GB'")
    base.execute("create table if not exists documents(file int, row bigint, accession varchar, form varchar, "
                 "filed date, ciks varchar[], type varchar, name varchar, sequence int)")
    for file in range(FILES):
        if not base.execute("select 1 from documents where file = ? limit 1", [file]).fetchone():
            base.execute(f"insert into documents select {file}, file_row_number, accession, form, filing_date, ciks, document_type, "
                         f"filename, sequence from read_parquet('{SOURCE % file}', file_row_number=true)")
            print(f"contents of file {file + 1} of {FILES}", flush=True)
    return base


def spell(folder: Path) -> dict[int, bytes]:
    """The word list: number -> bytes, undone from the letters that stand for bytes in it."""
    path = folder / "words.json"
    if not path.exists():
        path.write_bytes(load(WORDS)[0])
    listed = json.loads(path.read_text())
    plain = [*range(33, 127), *range(161, 173), *range(174, 256)]
    letters = {chr(byte): byte for byte in plain} | {chr(256 + i): byte for i, byte in enumerate(b for b in range(256) if b not in plain)}
    out = {number: bytes(letters[c] for c in word) if all(c in letters for c in word) else word.encode() for word, number in listed["model"]["vocab"].items()}
    return out | {entry["id"]: entry["content"].encode() for entry in listed["added_tokens"]}


def pull(job: tuple[Path, int, list[tuple[int, list]]]):
    folder, file, blocks = job
    spelled, remote = spell(folder), Remote(SOURCE % file)
    table = pq.ParquetFile(remote, pre_buffer=False)
    for block, wanted in blocks:
        about = table.metadata.row_group(block)
        for i in range(about.num_columns):
            column = about.column(i)
            if column.path_in_schema.startswith("tokens"):
                start = min(column.dictionary_page_offset or column.data_page_offset, column.data_page_offset)
                remote.hold(start, start + column.total_compressed_size)
        held = table.read_row_group(block, columns=["tokens"], use_threads=False)["tokens"]
        for row, name in wanted:
            text = b"".join(spelled[number] for number in held[row - block * BLOCK].as_py()).decode("utf-8", "replace")
            (folder / "part").with_suffix(f".{file}").write_bytes(gzip.compress(text.encode()))
            (folder / "part").with_suffix(f".{file}").rename(folder / name)
    return file


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    base, found, jobs = contents(folder), {}, {}
    for company in (c for c in companies() if not sys.argv[2:] or c["slug"] in sys.argv[2:]):
        filings = {}
        for cik, *_ in company["spans"]:
            for file, row, accession, filed, kind, name, sequence in base.execute(
                    "select file, row, accession, filed, type, name, sequence from documents where list_has_any(ciks, ?) and form in "
                    f"{MAIN} and (type in {MAIN} or type like 'EX-13%') order by filed, accession, sequence", [[str(cik), str(cik).zfill(10)]]).fetchall():
                kept = f"{accession}_{sequence}.gz"
                filing = filings.setdefault((cik, accession), {"cik": cik, "accession": accession, "date": str(filed), "parts": []})
                filing["parts"].append({"file": kept, "type": kind, "name": name or ""})
                if not (folder / kept).exists():
                    jobs.setdefault(file, {}).setdefault(row // BLOCK, []).append((row, kept))
        found[company["slug"]] = list(filings.values())
    (folder / "found.json").write_text(json.dumps(found))
    spell(folder)
    with ProcessPoolExecutor(4) as pool:
        for done, file in enumerate(pool.map(pull, [(folder, file, sorted(blocks.items())) for file, blocks in jobs.items()]), 1):
            print(f"file {file}: {done} of {len(jobs)}", flush=True)
