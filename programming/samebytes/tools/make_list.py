"""Builds the list from public files; how each is made stands in README.md. Needs no network.

make_list.py codes.txt contracts.zip out/     step 1: list.txt and first.txt
codes.txt (from scan_codes.py): hash version size shape verified names-known functions
"""

import collections
import struct
import sys
import zlib
from pathlib import Path

LEAST = 200         # bytes; smaller ones are mostly pointers to other programs


def main(codes, contracts, out):
    shapes, count = {}, collections.Counter()
    for line in open(codes):
        h, version, size, shape, verified, named, functions = line.split()
        s = shapes.setdefault(shape, [0, []])
        s[0] |= verified == "1"
        s[1].append((h, version, int(size), named == "1" and int(functions) > 0))
        count["programs with a version"] += 1
    count["shapes"] = len(shapes)
    kind, chosen = {}, []
    for shape, (public, members) in shapes.items():
        count["shapes with public source"] += public
        usable = [m for m in members if m[3] and m[2] >= LEAST]
        if public or not usable:
            count["shapes left out for size or unknown names"] += not public
            continue
        best = min(usable)
        for m in members:
            kind[bytes.fromhex(m[0][2:])[:12]] = len(chosen)
        chosen.append([best, 0, None, None])
    del shapes
    with open(contracts, "rb") as f:
        n, m = struct.unpack("<HH", f.read(30)[26:30])
        f.read(n + m)
        z, rest = zlib.decompressobj(-15), b""
        while not z.eof and (data := f.read(1 << 20)):
            rows = (rest + z.decompress(data)).split(b"\n")
            rest = rows.pop()
            for row in rows:
                i = kind.get(bytes.fromhex(row[45:69].decode()) if len(row) > 110 else b"")
                if i is not None:
                    c = chosen[i]
                    c[1] += 1
                    if row[43:109].decode() == c[0][0]:
                        block = int(row[110:].strip(b'"\r'))
                        if c[3] is None or block < c[3]:
                            c[2], c[3] = row[:42].decode().lower(), block
    lines = sorted((c[0][0][2:34], c) for c in chosen if c[2])
    count["on the list"] = len(lines)
    with open(Path(out) / "list.txt", "w") as f:
        for h, ((_, version, size, _), copies, address, block) in lines:
            f.write(f"{address} {h} {version} {size} {copies} {block}\n")
    for k, v in count.items():
        print(f"{v:>9,} {k}")


main(*sys.argv[1:])
