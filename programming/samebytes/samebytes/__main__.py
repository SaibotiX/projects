"""python3 -m samebytes compilers | serve | check | fetch | extend

compilers                               gets the official Solidity compilers, about 700 MB, once
serve [--port 29250] [--data data]      the site, on 127.0.0.1 only
check URL|FILE [--head HEIGHT:HASH]     checks a whole ledger on this machine: every text is compiled
      [--node RPC]                      again; --node also asks an Ethereum node of your choice
                                        whether the bytes of the mined programs are really there
fetch --node RPC [--count 200]          gets the code of the next programs of the list from a node
extend --node RPC --from BLOCK          continues the list with unread programs that were made in the
       [--count 200]                    200 blocks of the chain from BLOCK on; stop the site first
"""

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .compiler import HOME, Refused, compilers
from .evm import Code, split_metadata
from .keccak import keccak
from .ledger import MORE_AT_ONCE, Ledger
from .pieces import Pieces
from .server import serve
from .site import Site

DATA = HOME.parent / "data"
COMPILERS = "https://raw.githubusercontent.com/ethereum/solc-bin/gh-pages/linux-amd64/"
PUBLIC = "https://sourcify.dev/server/v2/contract/1/"
NAMES = "https://api.4byte.sourcify.dev/signature-database/v1/lookup?filter=true&"


def get(url, body=None):
    head = {"User-Agent": "samebytes", "Content-Type": "application/json"}
    with urllib.request.urlopen(urllib.request.Request(url, body, head), timeout=60) as r:
        return r.read()


def get_compilers():
    HOME.mkdir(exist_ok=True)
    for version, (name, digest) in compilers().items():
        path = HOME / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            continue
        data = get(COMPILERS + name)
        if hashlib.sha256(data).hexdigest() != digest:
            sys.exit(f"what came for {name} is not the official compiler: nothing was kept")
        path.write_bytes(data)
        path.chmod(0o755)
        print(version, "is here")
    print("all compilers are here")


def code_of(node, address):
    body = {"jsonrpc": "2.0", "id": 1, "method": "eth_getCode", "params": [address, "latest"]}
    answer = json.loads(get(node, json.dumps(body).encode()))
    if "result" not in answer:
        sys.exit(f"the node says: {json.dumps(answer.get('error'))[:300]}")
    return bytes.fromhex(answer["result"][2:])


def look_up(kind, numbers):
    """Known names of functions or events, from the public database of Sourcify."""
    out, numbers = {}, sorted(numbers)
    for i in range(0, len(numbers), 40):
        q = f"{kind}=" + ",".join("0x" + n for n in numbers[i:i + 40])
        found = json.loads(get(NAMES + q)).get("result", {}).get(kind) or {}
        out |= {k[2:]: [x["name"] for x in v] for k, v in found.items() if v}
    return out


def fetch(pieces, node, count):
    for address in [p for p in pieces.order if p not in pieces.loaded][:count]:
        full = code_of(node, address)
        if keccak(full).hex()[:32] != pieces.about(address).hash:
            print(address, "has other code now (it was destroyed or changed): left out")
            continue
        code = Code(split_metadata(full)[0])
        four, long = code.numbers()
        names = {k: v[:6] for k, v in look_up("function", four).items()}
        if any(s not in names for s in code.entries()):
            print(address, "has a function of unknown name: left out")
            continue
        events = {k: v[0] for k, v in look_up("event", long).items()}
        pieces.store({"id": address, "code": full.hex(), "names": names, "events": events,
                      "at": [address]})
        print(address, "is here")


def ask(node, method, *params):
    answer = json.loads(get(node, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                                              "params": params}).encode()))
    if answer.get("result") is None:
        sys.exit(f"the node says: {json.dumps(answer.get('error'))[:300]}")
    return answer["result"]


def is_public(address):
    """True if Sourcify has source for this program."""
    try:
        return bool(json.loads(get(PUBLIC + address)).get("match"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise


def extend(site, node, start, count):
    """What the rule in the first block says, for a stretch of the chain."""
    known, found, seen = site.pieces, [], 0
    hashes = {known.about(a).hash for a in known.later}
    for n in range(start, start + count):
        for r in ask(node, "eth_getBlockReceipts", hex(n)):
            address = r.get("contractAddress")
            if not address or r["status"] != "0x1" or address.lower() in known:
                continue
            seen += 1
            address = address.lower()
            full = code_of(node, address)
            body, version = split_metadata(full)
            h = keccak(full).hex()[:32]
            if version not in compilers() or not 200 <= len(body) <= 24576 or h in hashes or \
                    full.count(b"dsolcC") > 1 or known.has_hash(h):
                continue
            code = Code(body)
            four, long = code.numbers()
            names = {k: v[:6] for k, v in look_up("function", four).items()}
            if not code.entries() or any(s not in names for s in code.entries()) or is_public(address) or \
                    int(ask(node, "eth_getBalance", address, "latest"), 16) > 10 ** 17:
                continue
            hashes.add(h)
            events = {k: v[0] for k, v in look_up("event", long).items()}
            found.append((h, f"{address} {h} {version} {len(body)} 1 {n}",
                          {"id": address, "code": full.hex(), "names": names, "events": events,
                           "at": [address]}))
    found = [(line, d) for _, line, d in sorted(found, key=lambda x: x[0])]
    for i in range(0, len(found), MORE_AT_ONCE):
        site.continue_list(found[i:i + MORE_AT_ONCE])
    print(f"{seen} programs were made there; {len(found)} unread ones are on the list now")


def check(pieces, source, head, node):
    text = get(source.rstrip("/") + "/ledger").decode() if "://" in source else Path(source).read_text()
    try:
        blocks = [json.loads(line) for line in text.splitlines()]
        ledger = Ledger(pieces, blocks[0])
        for b in blocks[1:]:
            ledger.add(b)
        if head:
            height, _, known = head.partition(":")
            if int(height) >= len(blocks) or blocks[int(height)]["hash"] != known:
                raise Refused(f"block {height} is not the one you remember: the history was changed")
        texts = [b for b in blocks if "text" in b]
        for b in texts if node else []:
            if keccak(code_of(node, b["piece"])).hex()[:32] != pieces.about(b["piece"]).hash:
                print(f"note: {b['piece']} (block {b['height']}) has other code on the chain today")
    except Refused as e:
        sys.exit(f"WRONG. {e}")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        sys.exit(f"WRONG. this is not a ledger: {e!r}")
    unsigned = sum(b["sig"] == "" for b in texts)
    print(f"RIGHT. {len(blocks) - 1} blocks with {len(texts)} programs, every text compiled again to the same bytes as on the list"
          f"{' and on the chain' if node else ''}. {unsigned} of them name their miner on the site's "
          f"word only.\nRemember the head: {len(blocks) - 1}:{blocks[-1]['hash']}")


def main():
    p = argparse.ArgumentParser(prog="samebytes", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["compilers", "serve", "check", "fetch", "extend"])
    p.add_argument("ledger", nargs="?", help="for check: address of a site, or a file")
    p.add_argument("--port", type=int, default=29250)
    p.add_argument("--data", default=str(DATA))
    p.add_argument("--head", help="for check: HEIGHT:HASH that you remember")
    p.add_argument("--node", help="address of an Ethereum node that answers JSON-RPC")
    p.add_argument("--count", type=int, default=200)
    p.add_argument("--from", type=int, dest="start", help="for extend: number of a block of the chain")
    a = p.parse_args()
    if a.command == "compilers":
        return get_compilers()
    if a.command == "check" and not a.ledger:
        p.error("check needs the address of a site or a file")
    if a.command in ("fetch", "extend") and not a.node or a.command == "extend" and not a.start:
        p.error("fetch needs --node, extend needs --node and --from")
    pieces = Pieces(a.data)
    if a.command == "serve":
        serve(Site(pieces, a.data), a.port)
    elif a.command == "extend":
        extend(Site(pieces, a.data), a.node, a.start, a.count)
    elif a.command == "check":
        check(pieces, a.ledger, a.head, a.node)
    else:
        fetch(pieces, a.node, a.count)


main()
