"""python3 -m safematch serve [--port 28950] [--data DIR] [--list list.json]
python3 -m safematch check LEDGER.jsonl [--list list.json]   replays and checks a whole ledger
python3 -m safematch sign SECRET_HEX MESSAGE_FILE              Ed25519 signature, for miners' tools
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    a = argparse.ArgumentParser(prog="safematch")
    sub = a.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=28950)
    s.add_argument("--data", default=os.path.join(HERE, "data"))
    s.add_argument("--list", default=os.path.join(HERE, "list.json"))
    c = sub.add_parser("check")
    c.add_argument("ledger")
    c.add_argument("--list", default=os.path.join(HERE, "list.json"))
    g = sub.add_parser("sign")
    g.add_argument("secret")
    g.add_argument("message_file")
    args = a.parse_args()
    if args.cmd == "serve":
        from .server import serve
        from .site import Site
        print(f"safematch on http://127.0.0.1:{args.port}", flush=True)
        serve(Site(args.data, args.list), args.port)
    elif args.cmd == "check":
        from .ledger import replay
        from .syntax import Refused
        try:
            led = replay(open(args.list, encoding="utf-8").read(),
                         open(args.ledger, encoding="utf-8"))
        except Refused as e:
            print("WRONG:", e)
            sys.exit(1)
        print(f"right: {len(led.blocks) - 1} blocks, {len(led.best)} pieces solved, head "
              f"{led.head['hash']}")
        for m, p in sorted(led.points.items(), key=lambda x: -x[1]):
            print(f"  {p:6d}  {m}")
    else:
        from . import ed25519
        msg = open(args.message_file, "rb").read()
        key = bytes.fromhex(args.secret)
        print(ed25519.public(key).hex(), ed25519.sign(key, msg).hex())


main()
