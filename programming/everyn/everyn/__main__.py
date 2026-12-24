"""python3 -m everyn serve | check

serve [--port 28700] [--data data]     the site, on 127.0.0.1 only
check URL|FILE [--head HEIGHT:HASH]    checks a whole ledger, from the first block, on this machine;
                                       --head: the head you remember, to see that it is still there
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from .kernel import Refused
from .ledger import Ledger
from .problems import Problems

LIST = Path(__file__).with_name("list.txt")


def main():
    p = argparse.ArgumentParser(prog="everyn", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["serve", "check"])
    p.add_argument("ledger", nargs="?", help="for check: address of a site, or a file")
    p.add_argument("--port", type=int, default=28700)
    p.add_argument("--data", default=str(LIST.parent.parent / "data"))
    p.add_argument("--head", help="for check: HEIGHT:HASH that you remember")
    a = p.parse_args()
    problems = Problems(LIST)
    if a.command == "serve":
        from .server import serve
        from .site import Site
        serve(Site(problems, a.data), LIST, a.port)
        return
    if not a.ledger:
        p.error("check needs the address of a site or a file")
    if "://" in a.ledger:
        with urllib.request.urlopen(a.ledger.rstrip("/") + "/ledger", timeout=60) as r:
            text = r.read().decode()
    else:
        text = Path(a.ledger).read_text()
    try:
        blocks = [json.loads(line) for line in text.splitlines()]
        ledger = Ledger(problems, blocks[0])
        for b in blocks[1:]:
            ledger.add(b)
        if a.head:
            height, _, known = a.head.partition(":")
            if int(height) >= len(blocks) or blocks[int(height)]["hash"] != known:
                raise Refused(f"block {height} is not the one you remember: the history was changed")
    except Refused as e:
        sys.exit(f"WRONG. {e}")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        sys.exit(f"WRONG. this is not a ledger: {e!r}")
    unsigned = sum(b["sig"] == "" for b in blocks[1:])
    print(f"RIGHT. {len(blocks) - 1} blocks, every proof checked. {unsigned} of them name their miner "
          f"on the site's word only.\nRemember the head: {len(blocks) - 1}:{blocks[-1]['hash']}")


main()
