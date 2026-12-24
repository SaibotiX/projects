"""Starts everything: a private Monero chain with worthless coins, and the exchange in the browser.

    python3 start.py [--port 29100] [--data data]
"""

import argparse
import signal
import sys
import threading
from pathlib import Path

from house.book import Book
from house.chain import Chain
from house.hall import Hall
from house.web import server


def main() -> None:
    ask = argparse.ArgumentParser(description="Kiteflyers, a game about cheques that may be good.")
    ask.add_argument("--port", type=int, default=29100, help="the page; the three ports from ten above it are for Monero")
    ask.add_argument("--data", type=Path, default=Path(__file__).resolve().parent / "data")
    options = ask.parse_args()
    enough = threading.Event()
    for each in (signal.SIGINT, signal.SIGTERM):
        signal.signal(each, lambda *_: enough.set())
    print("Starting a private Monero chain. The first time this takes up to a minute.", flush=True)
    chain = Chain(options.data, options.port + 10)
    try:
        hall = Hall(chain, Book(options.data / "book.json"))
        try:
            page = server(hall, options.port)
        except OSError:
            sys.exit(f"Port {options.port} is in use. Choose another one with --port.")
        threading.Thread(target=page.serve_forever, daemon=True).start()
        print(f"Open http://127.0.0.1:{options.port} in your browser. Stop with Ctrl+C.", flush=True)
        enough.wait()
        print("Closing.", flush=True)
        page.shutdown()
        hall.stop()
    finally:
        chain.stop()


if __name__ == "__main__":
    main()
