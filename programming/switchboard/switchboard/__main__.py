"""python3 -m switchboard serve [--port 30200] [--data data] | check ADDRESS_OR_FILE [--head HASH] | extend SHELF [--data data]"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request

from .judge import Refused
from .ledger import Ledger, shown_hash
from .pieces import HERE, Shelves


def need_root():
    if not shutil.which("bwrap"):
        raise SystemExit("bubblewrap is missing: install the package bubblewrap (command bwrap)")
    if not os.path.exists(HERE + "/root/etc/passwd"):
        raise SystemExit("the programs to experiment with are missing. Get them once, 230 MB: python3 tools/build.py FOLDER_FOR_DOWNLOADS")


def in_a_cage(arguments):
    """Starts the program again with a limit on its memory and processes, if systemd can do that here."""
    if os.environ.get("SWITCHBOARD_CAGE") or not shutil.which("systemd-run"):
        return
    cage = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=1500M", "-p", "MemorySwapMax=0", "-p", "OOMPolicy=continue", "-p", "TasksMax=400"]
    if subprocess.run([*cage, "true"], capture_output=True).returncode == 0:
        os.environ["SWITCHBOARD_CAGE"] = "1"
        os.execvp(cage[0], [*cage, sys.executable, "-m", "switchboard", *arguments])
    print("warning: systemd-run does not work here, so the experiments together have no limit on memory", file=sys.stderr)


def check(source, head):
    if source.startswith("http"):
        text = urllib.request.urlopen(source.rstrip("/") + "/ledger.jsonl", timeout=60).read().decode()
    else:
        text = open(source).read()
    blocks = [json.loads(line) for line in text.splitlines()]
    other = 0
    try:
        ledger = Ledger(Shelves(), blocks[0])
        for block in blocks[1:]:
            result = ledger.add(block)
            if result and shown_hash(result) != block["shown"]:
                other += 1
                print(f"block {block['height']} ({block['piece']}): the switch makes a difference here too, but not the same one")
            print(f"\r{block['height']} of {len(blocks) - 1}", end="", file=sys.stderr, flush=True)
    except Refused as problem:
        raise SystemExit(f"\nWRONG: {problem}")
    if head and all(b["hash"] != head for b in blocks):
        raise SystemExit("\nWRONG: the head you remember is not in this ledger: the site shows another past")
    by_word = sum(b.get("miner", "").startswith("site-") for b in blocks[1:])
    print(f"\nRight: {len(ledger.solved)} switches, all experiments made again, {other} with another result. "
          f"{by_word} blocks have a miner on the word of the site only. Head {blocks[-1]['hash']}")


def main():
    parser = argparse.ArgumentParser(prog="switchboard", description=__doc__)
    orders = parser.add_subparsers(dest="order", required=True)
    serving = orders.add_parser("serve")
    serving.add_argument("--port", type=int, default=30200)
    serving.add_argument("--data", default=HERE + "/data")
    extending = orders.add_parser("extend")
    extending.add_argument("shelf")
    extending.add_argument("--data", default=HERE + "/data")
    checking = orders.add_parser("check")
    checking.add_argument("source")
    checking.add_argument("--head")
    given = parser.parse_args()
    need_root()
    in_a_cage(sys.argv[1:])
    if given.order == "check":
        return check(given.source, given.head)
    from .server import serve
    from .site import Site
    site = Site(Shelves(), given.data)
    if given.order == "extend":
        site.extend(given.shelf)
        return print(site.standing())
    serve(site, given.port)


main()
