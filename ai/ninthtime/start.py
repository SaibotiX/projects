#!/usr/bin/env python3
"""python3 start.py [--port 30500] [--data FOLDER] [--no-browser]"""

import argparse
import os
import webbrowser

from ninthtime.server import Server

here = os.path.dirname(os.path.abspath(__file__))
options = argparse.ArgumentParser(description="The Ninth Time: what you look up again and again, "
                                              "on one sheet for the wall.")
options.add_argument("--port", type=int, default=30500)
options.add_argument("--data", default=os.path.join(here, "data"), help="where your cards are kept")
options.add_argument("--no-browser", action="store_true", help="only print the address")
given = options.parse_args()
os.makedirs(given.data, exist_ok=True)
try:
    server = Server(given.port, given.data)
except OSError as e:
    raise SystemExit(f"Port {given.port} cannot be used ({e.strerror}). Try: python3 start.py --port "
                     f"{given.port + 1}")
address = f"http://127.0.0.1:{given.port}/#{server.key}"
print(f"The Ninth Time is open at\n\n    {address}\n\nKeep this window open. Ctrl+C ends it.",
      flush=True)
if not given.no_browser:
    webbrowser.open(address)
try:
    server.serve_forever()
except KeyboardInterrupt:
    print("\nClosed. The history I read is forgotten; your cards are kept.")
