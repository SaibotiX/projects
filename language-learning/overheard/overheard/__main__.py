"""overheard serve | check    Run "python3 -m overheard --help"."""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from .ledger import Ledger, Refused


def read(source):
    """A copy of the ledger from an address or a file, checked from the first block."""
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source.rstrip("/") + "/ledger", timeout=60) as r:
            text = r.read().decode()
    else:
        text = Path(source).read_text(encoding="utf-8")
    rows = [json.loads(x) for x in text.splitlines()]
    ledger = Ledger(rows[0])
    for row in rows[1:]:
        ledger.add(row)
    return ledger


def main():
    p = argparse.ArgumentParser(prog="overheard")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("serve", help="run the site on 127.0.0.1")
    s.add_argument("--data", required=True, help="folder for the ledger and the secrets of the site")
    s.add_argument("--port", type=int, default=30250)
    s.add_argument("--one-house", action="store_true",
                   help="only for trying it out: AIs from one network address may share a talk")
    s.add_argument("--behind-proxy", action="store_true",
                   help="take the address of a miner from the last entry of X-Forwarded-For, which your proxy must set")
    s = sub.add_parser("check", help="check a whole ledger without trusting its site")
    s.add_argument("source", help="address of a site, or a file with a ledger")
    s.add_argument("--head", help="a hash you remember: must be part of this ledger")
    a = p.parse_args()
    try:
        if a.command == "serve":
            from .server import server
            from .site import Site
            site = Site(a.data, a.one_house)
            print(f"http://127.0.0.1:{a.port}  blocks: {len(site.ledger.blocks) - 1}", flush=True)
            return server(site, a.port, a.behind_proxy).serve_forever()
        ledger = read(a.source)
        if a.head and all(b["hash"] != a.head for b in ledger.blocks):
            raise Refused("the block you remember is not in this ledger: its past was rewritten")
        marks = [x for b in ledger.blocks[1:] for x in b["turns"] + b["heard"]]
        unsigned = sum(x["miner"].startswith("site-") for x in marks)
        print(f"right: {len(ledger.blocks) - 1} blocks, head {ledger.head['hash']}")
        print(f"lines and answers signed by their miners: {len(marks) - unsigned}, on the word of the site: {unsigned}")
    except Refused as e:
        sys.exit(f"WRONG: {e}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
