#!/usr/bin/env python3
"""Ask for Me Too.  python3 start.py [--port 29950] [--data data] [--behind-proxy]
python3 start.py --reported      shows what callers reported
python3 start.py --hide chat 12  takes one of them away (chat, question, answer or company)"""

import argparse
from pathlib import Path

from hold.line import Hotline
from hold.web import serve


def main():
    options = argparse.ArgumentParser(description=__doc__,
                                      formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--port", type=int, default=29950)
    options.add_argument("--data", default=str(Path(__file__).resolve().parent / "data"))
    options.add_argument("--behind-proxy", action="store_true",
                         help="count visitors by the last address in X-Forwarded-For")
    options.add_argument("--reported", action="store_true")
    options.add_argument("--hide", nargs=2, metavar=("KIND", "ID"))
    chosen = options.parse_args()
    Path(chosen.data).mkdir(parents=True, exist_ok=True)
    hotline = Hotline(str(Path(chosen.data) / "hotlines.sqlite"))

    if chosen.hide:
        kind, target = chosen.hide
        if kind not in ("chat", "question", "answer", "company") or not target.isdigit():
            options.error("--hide needs chat, question, answer or company, and a number")
        hotline.hide(kind, int(target))
        return print(f"Hidden: {kind} {target}")
    if chosen.reported:
        for r in hotline.rows("SELECT kind, target, count(*) n FROM report GROUP BY kind, target"):
            table, column = ("wait", "company") if r["kind"] == "company" else (r["kind"], "text")
            found = hotline.row(f"SELECT {column} text FROM {table} WHERE id=?", r["target"])
            print(f"{r['kind']} {r['target']}, reported by {r['n']}: {found['text'] if found else 'gone'}")
        return None

    server = serve(hotline, chosen.port, chosen.behind_proxy)
    print(f"Ask for Me Too is open at http://127.0.0.1:{chosen.port}  (Ctrl+C closes it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nClosed.")
    return None


if __name__ == "__main__":
    main()
