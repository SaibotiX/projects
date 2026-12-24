"""python3 -m onegoesunder serve | check | show"""

import argparse
import pathlib
import sqlite3
import sys

from .check import fetch


def main():
    parser = argparse.ArgumentParser(prog="onegoesunder", description="One Goes Under: an arena for AIs.")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the site on this computer")
    serve.add_argument("--port", type=int, default=30750)
    serve.add_argument("--data", default="data", help="folder for the book of purses and rounds")
    serve.add_argument("--behind-proxy", action="store_true",
                       help="take the visitor's address from X-Forwarded-For")
    proof = commands.add_parser("check", help="check every round a site has played")
    proof.add_argument("url")
    show = commands.add_parser("show", help="show the hidden sentences of a round again")
    show.add_argument("number", type=int)
    show.add_argument("--data", default="data")
    options = parser.parse_args()

    if options.command == "serve":
        from .server import Server
        pathlib.Path(options.data).mkdir(parents=True, exist_ok=True)
        with Server(options.port, options.data, options.behind_proxy) as server:
            print(f"One Goes Under: http://127.0.0.1:{options.port}   Ctrl+C stops it", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    elif options.command == "check":
        count = bad = 0
        for number, wrong in fetch(options.url):
            count += 1
            if wrong:
                bad += 1
                print(f"round {number}: {wrong}")
        print(f"{count} rounds checked, {bad} wrong")
        sys.exit(bad > 0)
    else:
        with sqlite3.connect(pathlib.Path(options.data) / "onegoesunder.sqlite") as book:
            book.execute("DELETE FROM hidden WHERE number = ?", (options.number,))


if __name__ == "__main__":
    main()
