"""python3 -m missingyears serve | check | shelf

serve [--port 29500] [--data data]     the site, on 127.0.0.1 only
check URL|FILE [--head HEIGHT:HASH]    checks a whole ledger, from the first block, on this machine;
                                       --head: the head you remember, to see that it is still there
shelf FILE [--data data]               puts a further list, made by tools/make_shelf.py, into the
                                       folder of lists and into the ledger; stop the site first
"""

import argparse
import json
import shutil
import sys
import urllib.request
from pathlib import Path

from .accounts import Refused
from .ledger import Ledger, Shelf, sha256

LIST = Path(__file__).with_name("shelf.jsonl.gz")


def further(folder):
    """Lists that were added later, kept beside the ledger."""
    return sorted((Path(folder) / "lists").glob("*.gz"))


def main():
    p = argparse.ArgumentParser(prog="missingyears", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["serve", "check", "shelf"])
    p.add_argument("ledger", nargs="?", help="for check: address of a site, or a file; for shelf: the file")
    p.add_argument("--port", type=int, default=29500)
    p.add_argument("--data", default=str(LIST.parent.parent / "data"))
    p.add_argument("--head", help="for check: HEIGHT:HASH that you remember")
    a = p.parse_args()
    if a.command != "serve" and not a.ledger:
        p.error(f"{a.command} needs a file{' or the address of a site' if a.command == 'check' else ''}")
    if a.command == "shelf":
        from .site import Site
        site = Site(Shelf(LIST, further(a.data)), a.data)
        target = Path(a.data) / "lists" / f"{len(site.ledger.blocks)}.gz"
        target.parent.mkdir(exist_ok=True)
        block = site.add_shelf(a.ledger)
        shutil.copyfile(a.ledger, target)
        print(f"block {block['height']} adds the list {block['shelf']}")
        return
    shelf = Shelf(LIST, further(a.data))
    if a.command == "serve":
        from .server import serve
        from .site import Site
        lists = {sha256(f.read_bytes()): f for f in [LIST, *further(a.data)]}
        serve(Site(shelf, a.data, address=f"127.0.0.1:{a.port}"), lists, a.port)
        return
    if "://" in a.ledger:
        with urllib.request.urlopen(a.ledger.rstrip("/") + "/ledger", timeout=60) as r:
            text = r.read().decode()
    else:
        text = Path(a.ledger).read_text()
    try:
        blocks = [json.loads(line) for line in text.splitlines()]
        ledger = Ledger(shelf, blocks[0])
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
    unsigned = sum(b.get("sig") == "" for b in blocks[1:])
    print(f"RIGHT. {len(blocks) - 1} blocks, every sum added again. {unsigned} of them name their miner "
          f"on the site's word only.\nRemember the head: {len(blocks) - 1}:{blocks[-1]['hash']}")


main()
