"""Packs the code of the first programs of the list, with the known names of the numbers in them.

make_codes.py list.txt bytecodes.zip contracts.zip signatures.txt HOW-MANY out.jsonl
signatures.txt: lines "hash name(types)" from the public signature tables of Sourcify
"""

import collections
import json
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from samebytes.evm import Code, split_metadata      # noqa: E402

PLACES = 20         # addresses of equal copies that are kept for looking up


def rows(path):
    with open(path, "rb") as f:
        n, m = struct.unpack("<HH", f.read(30)[26:30])
        f.read(n + m)
        z, rest = zlib.decompressobj(-15), b""
        while not z.eof and (data := f.read(1 << 20)):
            part = (rest + z.decompress(data)).split(b"\n")
            rest = part.pop()
            yield from part


def main(listed, codes, contracts, signatures, most, out):
    want = {}
    for line in open(listed):
        if len(want) == int(most):
            break
        address, h, *_ = line.split()
        want[h] = {"id": address, "at": [address]}
    keys = {bytes.fromhex(h)[:12]: h for h in want}
    for row in rows(codes):
        h = row[2:34].decode()
        if h in want:
            want[h]["code"] = row.split(b",", 1)[1].strip(b'"\r\\').decode().removeprefix("0").removeprefix("x")
    for row in rows(contracts):
        h = keys.get(bytes.fromhex(row[45:69].decode()) if len(row) > 110 else b"")
        if h and len(want[h]["at"]) < PLACES and (a := row[:42].decode().lower()) != want[h]["id"]:
            want[h]["at"].append(a)
    four, long = collections.defaultdict(list), {}
    for d in want.values():
        d["four"], d["long"] = Code(split_metadata(bytes.fromhex(d["code"]))[0]).numbers()
        for n in d["four"]:
            four[n] = []
        for n in d["long"]:
            long[n] = None
    for line in open(signatures):
        h, name = line.rstrip("\n").split(" ", 1)
        if h[:8] in four:
            four[h[:8]].append(name)
        if h in long:
            long[h] = name
    with open(out, "w") as f:
        for d in want.values():
            names = {n: four[n][:6] for n in sorted(d.pop("four")) if four[n]}
            events = {n: long[n] for n in sorted(d.pop("long")) if long[n]}
            f.write(json.dumps(d | {"names": names, "events": events}) + "\n")


main(*sys.argv[1:])
