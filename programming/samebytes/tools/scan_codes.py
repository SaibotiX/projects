"""Reads all code ever put on Ethereum and says of each program what make_list.py needs.

scan_codes.py sourcify OUT             signatures.txt, selectors.npy and public.npy from the public
                                       tables of Sourcify (about 2 GB are read)
scan_codes.py codes bytecodes.zip OUT  codes.txt; bytecodes.zip and contracts.zip are the files of
                                       huggingface.co/datasets/Zellic/all-ethereum-contracts
Needs numpy and pyarrow.
"""

import collections
import hashlib
import io
import re
import struct
import sys
import threading
import urllib.request
import zlib
from array import array
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from samebytes.evm import split_metadata        # noqa: E402

TABLES = "https://storage.googleapis.com/sourcify-production-parquet-export"
NAME = re.compile(r"[A-Za-z_$][\w$]{0,80}\([\w\[\](),]*\)")
NOTE = b"64736f6c6343"      # "dsolcC", the start of the compiler version, in hex
# What stays in the shape of a program: everything but the arguments of PUSH20 and PUSH32.
KEEP = "|".join(["[^\\x60-\\x7f]"] + [f"\\x{0x5f + n:02x}.{{{n}}}" for n in range(1, 32) if n != 20])
SHAPE = re.compile(f"((?:{KEEP})+)|(\\x73).{{0,20}}|(\\x7f).{{0,32}}".encode(), re.S)
SELECTOR = re.compile(rb"\x63(....)[\x80-\x82]?\x14[\x60-\x62]", re.S)


class Remote(io.RawIOBase):
    """A file on a web server, of which only the needed parts are read."""

    def __init__(self, url, size):
        self.url, self.size, self.at = url, size, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, n, how=0):
        self.at = (0, self.at, self.size)[how] + n
        return self.at

    def tell(self):
        return self.at

    def read(self, n=-1):
        n = self.size - self.at if n < 0 else n
        r = urllib.request.Request(self.url, headers={"Range": f"bytes={self.at}-{self.at + n - 1}"})
        data = urllib.request.urlopen(r, timeout=60).read()
        self.at += len(data)
        return data


def files(table):
    out, last = [], ""
    while True:
        x = urllib.request.urlopen(f"{TABLES}?prefix=v2/{table}/&marker={last}").read().decode()
        found = re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", x, re.S)
        out += [(f"{TABLES}/{k}", int(n)) for k, n in found]
        if "<IsTruncated>true" not in x or not found:
            return out
        last = found[-1][0]


def sourcify(out):
    import pyarrow.parquet as parquet
    selectors = array("I")
    with open(out / "signatures.txt", "w") as f:
        for url, size in files("signatures"):
            t = parquet.read_table(Remote(url, size), columns=["signature_hash_32", "signature"])
            for h, name in zip(t[0].to_pylist(), t[1].to_pylist()):
                if NAME.fullmatch(name):
                    selectors.append(int.from_bytes(h[:4], "big"))
                    f.write(f"{h.hex()} {name}\n")
    np.save(out / "selectors.npy", np.unique(np.frombuffer(selectors, dtype=np.uint32)))

    def hashes(x):
        t = parquet.ParquetFile(Remote(*x)).read(columns=["code_hash_keccak"])
        return np.array([int.from_bytes(h[:8], "big") for h in t[0].to_pylist() if h], dtype=np.uint64)
    with ThreadPoolExecutor(6) as pool:
        np.save(out / "public.npy", np.unique(np.concatenate(list(pool.map(hashes, files("code"))))))


def has(numbers, n):
    i = int(np.searchsorted(numbers, numbers.dtype.type(n)))
    return i < len(numbers) and int(numbers[i]) == n


def judge(rows):
    out, count = [], collections.Counter()
    for row in rows:
        h, _, x = row.strip().partition(b",")
        x = x.strip(b'"').lstrip(b"\\").removeprefix(b"0").removeprefix(b"x")
        count["all programs"] += 1
        if len(x) < 600 or x[-68:].count(NOTE) != 1 or x.count(NOTE) > 1:
            count["under 300 bytes" if len(x) < 600 else "without version, or holding others"] += 1
            continue
        body, version = split_metadata(bytes.fromhex(x.decode()))
        if not version:
            count["with an odd note"] += 1
            continue
        shape = hashlib.sha256(version.encode())
        for m in SHAPE.finditer(body):
            shape.update(m.group(1) or (m.group(2) or m.group(3)) * 21)
        names = set(SELECTOR.findall(body))
        known = all(has(SELECTORS, int.from_bytes(n, "big")) for n in names)
        out.append(f"{h.decode()} {version} {len(body)} {shape.hexdigest()[:24]} "
                   f"{int(has(PUBLIC, int(h[2:18], 16)))} {int(known)} {len(names)}\n")
    return "".join(out), count


def codes(packed, out):
    global SELECTORS, PUBLIC
    SELECTORS = np.load(out / "selectors.npy", mmap_mode="r")
    PUBLIC = np.load(out / "public.npy", mmap_mode="r")
    waiting, count = threading.Semaphore(24), collections.Counter()

    def rows():
        with open(packed, "rb") as f:
            n, m = struct.unpack("<HH", f.read(30)[26:30])
            f.read(n + m)
            z, rest = zlib.decompressobj(-15), b""
            while not z.eof and (data := f.read(1 << 20)):
                part = (rest + z.decompress(data)).split(b"\n")
                rest = part.pop()
                waiting.acquire()
                yield part
    with Pool(4) as pool, open(out / "codes.txt", "w") as f:
        for text, c in pool.imap(judge, rows()):
            f.write(text)
            count += c
            waiting.release()
    print(count)


if __name__ == "__main__":
    if sys.argv[1] == "sourcify":
        sourcify(Path(sys.argv[2]))
    else:
        codes(sys.argv[2], Path(sys.argv[3]))
