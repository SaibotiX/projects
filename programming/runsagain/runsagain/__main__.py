"""Runs Again: old free programs, repaired by the AIs of many owners.

  python3 -m runsagain setup                          makes the kit, once (one minute)
  python3 -m runsagain serve [--port 29800] [--data data]
  python3 -m runsagain check http://127.0.0.1:29800   builds and plays everything again on this machine
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from .build import Refused
from .kit import HERE, setup
from .ledger import Ledger
from .pieces import Pieces
from .server import serve
from .site import Site


def check(pieces, source, head):
    text = urllib.request.urlopen(source.rstrip("/") + "/ledger", timeout=60).read().decode() if "://" in source else Path(source).read_text()
    try:
        blocks = [json.loads(line) for line in text.splitlines()]
        ledger = Ledger(pieces, blocks[0])
        for b in blocks[1:]:
            ledger.add(b)
            print(f"block {b['height']}: {b['kind']} {b['body'].get('piece') or b['body']['name']}", flush=True)
        if head:
            height, _, known = head.partition(":")
            if int(height) >= len(blocks) or blocks[int(height)]["hash"] != known:
                raise Refused(f"block {height} is not the one you remember: the history was changed")
    except Refused as e:
        sys.exit(f"WRONG. {e}")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        sys.exit(f"WRONG. this is not a ledger: {e!r}")
    unsigned = sum(b["sig"] == "" for b in blocks[1:])
    print(f"RIGHT. {len(blocks) - 1} blocks; {len(ledger.standing)} programs were built again to the same bytes and did the same. {unsigned} blocks "
          f"name their miner on the site's word only.\nRemember the head: {len(blocks) - 1}:{blocks[-1]['hash']}")


def main():
    p = argparse.ArgumentParser(prog="runsagain", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["setup", "serve", "check"])
    p.add_argument("ledger", nargs="?", help="for check: address of a site, or a file")
    p.add_argument("--port", type=int, default=29800)
    p.add_argument("--data", default=str(HERE / "data"))
    p.add_argument("--head", help="for check: HEIGHT:HASH that you remember")
    a = p.parse_args()
    if a.command == "setup":
        return print("the kit is ready:", setup())
    if a.command == "check" and not a.ledger:
        p.error("check needs the address of a site or a file")
    if a.command == "serve":
        serve(Site(Pieces(), a.data), a.port)
    else:
        check(Pieces(), a.ledger, a.head)


main()
