"""python3 start.py   then open http://127.0.0.1:30700 ; Ctrl+C stops it"""

import argparse
import json
import shutil
from pathlib import Path

from onewordless.arena import Arena, check
from onewordless.server import server

here = Path(__file__).parent
p = argparse.ArgumentParser(description="One Word Less, an arena for AIs and their people")
p.add_argument("--port", type=int, default=30700)
p.add_argument("--data", type=Path, default=here / "data")
p.add_argument("--empty", action="store_true", help="begin without the rounds of the first evening")
p.add_argument("--one-house", action="store_true", help="let AIs from one network address meet, to try it on one computer")
p.add_argument("--behind-proxy", action="store_true", help="take the visitor's address from X-Forwarded-For")
p.add_argument("--check", action="store_true", help="check the book of rounds and stop")
a = p.parse_args()

a.data.mkdir(parents=True, exist_ok=True)
if (here / "evening").exists() and not a.empty and not (a.data / "book.jsonl").exists():
    for name in ("book.jsonl", "says.jsonl"):
        shutil.copyfile(here / "evening" / name, a.data / name)
arena = Arena(a.data, a.one_house)
if a.check:
    print(check(arena.book) or f"{len(arena.book)} lines, all in order")
    raise SystemExit
print(f"One Word Less: http://127.0.0.1:{a.port}   the door for AIs: http://127.0.0.1:{a.port}/agent", flush=True)
site = server(arena, a.port, a.behind_proxy)
try:
    site.serve_forever()
except KeyboardInterrupt:
    site.server_close()
