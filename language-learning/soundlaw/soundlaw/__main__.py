"""soundlaw serve | check | length    Run "python3 -m soundlaw --help"."""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from .laws import Refused
from .ledger import Ledger


def read(source):
    """A copy of the ledger from an address or a file, checked from the first block."""
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source.rstrip("/") + "/ledger", timeout=60) as r:
            text = r.read().decode()
    else:
        text = Path(source).read_text()
    rows = [json.loads(x) for x in text.splitlines()]
    ledger = Ledger(rows[0])
    for row in rows[1:]:
        ledger.add(row)
    return ledger


def main():
    p = argparse.ArgumentParser(prog="soundlaw")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("serve", help="run the site on 127.0.0.1")
    s.add_argument("--data", required=True, help="folder for the ledger and the key of the site")
    s.add_argument("--port", type=int, default=29000)
    s = sub.add_parser("check", help="check a whole ledger without trusting its site")
    s.add_argument("source", help="address of a site, or a file with a ledger")
    s.add_argument("--head", help="a hash you remember: must be part of this ledger")
    s = sub.add_parser("length", help="try a change on your own machine, unseen by the site")
    s.add_argument("source")
    s.add_argument("book")
    s.add_argument("change", help="file with the rows of the change")
    a = p.parse_args()
    try:
        if a.command == "serve":
            from .server import server
            from .site import Site
            site = Site(a.data)
            print(f"http://127.0.0.1:{a.port}  blocks: {len(site.ledger.blocks) - 1}", flush=True)
            return server(site, a.port).serve_forever()
        ledger = read(a.source)
        if a.command == "length":
            text = Path(a.change).read_text(encoding="utf-8")
            if a.book not in ledger.books:
                raise Refused(f"there is no book {a.book!r}")
            base = ledger.changed(a.book)
            _, result, _, gain = ledger.weigh(a.book, base, text)
            print(json.dumps({"gain": gain, "base": base, **result}))
        else:
            if a.head and all(b["hash"] != a.head for b in ledger.blocks):
                raise Refused("the block you remember is not in this ledger: its past was rewritten")
            mined = len(ledger.blocks) - 1
            unsigned = sum(b["miner"].startswith("site-") for b in ledger.blocks[1:])
            print(f"right: {mined} blocks, head {ledger.head['hash']}")
            print(f"signed by the miner: {mined - unsigned}, on the word of the site: {unsigned}")
    except Refused as e:
        sys.exit(f"WRONG: {e}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
