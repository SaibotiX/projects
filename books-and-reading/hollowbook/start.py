"""Starts Hollowbook: python3 start.py, then open the address it prints. Ctrl+C stops everything."""

import argparse
import os
import shutil
import signal
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from hollowbook.chain import Chain, CoinTrouble  # noqa: E402
from hollowbook.shelf import Shelf  # noqa: E402
from hollowbook.web import serve  # noqa: E402


EXAMPLES = [
    {"slug": "library-boat", "to": "you", "from": "Hollowbook", "style": "both",
     "dedication": "A short one to begin with. It takes ten minutes, and it is about a girl who "
                   "does what you are about to do."},
    {"slug": "alice", "to": "Mia", "from": "Aunt June", "style": "dots",
     "dedication": "For your eleventh birthday. Read slowly, and look closely.",
     "question": "What was the name of our boat?", "answer": "dragonfly"},
    {"slug": "pinocchio", "to": "Leo", "from": "Nonna", "style": "gaps",
     "dedication": "Per il tuo italiano. Un capitolo alla sera!"},
]


def give(shelf: Shelf, wanted: dict, coins: str) -> tuple[str, list[str]]:
    gift = shelf.draft(wanted, example=True)
    shelf.bind(gift["id"])
    shelf.fill(gift["id"], coins)
    return gift["token"], [f["word"] for f in gift["finds"]]


def more_examples(shelf: Shelf, done: threading.Event) -> None:
    """One that waits, and one that somebody has emptied, made while the first is being read."""
    try:
        give(shelf, EXAMPLES[1], "0.75")
        token, words = give(shelf, EXAMPLES[2], "0.4")
        shelf.claim(token, words, "", "practice")
    except Exception:
        if not done.is_set():  # Closing the shop meanwhile is no failure.
            raise


def main() -> int:
    ask = argparse.ArgumentParser(description="Hollowbook: give a book with a treasure in it.")
    ask.add_argument("--port", type=int, default=28500,
                     help="the desk; the reading room is one higher, the coin programs 10 to 13 higher")
    ask.add_argument("--data", type=Path, default=HERE / "data", help="where the books are kept")
    ask.add_argument("--fresh", action="store_true", help="throw the practice books away first")
    ask.add_argument("--node", default="", metavar="HOST:PORT",
                     help="use this Monero node and its real coins instead of practice coins")
    ask.add_argument("--network", choices=("mainnet", "stagenet"), default="mainnet")
    ask.add_argument("--reading-url", default="", metavar="URL",
                     help="how readers reach the reading room, if a home server passes it on")
    chosen = ask.parse_args()
    # Practice coins and real coins never share a folder.
    data = chosen.data / (chosen.network if chosen.node else "practice")
    if chosen.fresh and not chosen.node and data.exists():
        shutil.rmtree(data)
    done = threading.Event()
    for sign in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sign, lambda *_: done.set())
    chain, doors = None, []
    try:
        print("Opening the shop. The first time takes about a minute …", flush=True)
        tools = Path(os.environ.get("MONERO_DIR") or HERE.parent.parent / ".tools" / "monero")
        chain = Chain(data, tools, chosen.port + 10,
                      chosen.node, chosen.network)
        shelf = Shelf(data, chain)
        new = chain.practice and not shelf.all()
        if new:
            give(shelf, EXAMPLES[0], "0.5")
        doors = serve(shelf, chosen.port,
                      (chosen.reading_url or f"http://127.0.0.1:{chosen.port + 1}").rstrip("/"))
        print(f"Hollowbook is open at http://127.0.0.1:{chosen.port}  (Ctrl+C closes it)",
              flush=True)
        if new:
            threading.Thread(target=more_examples, args=(shelf, done), daemon=True).start()
        done.wait()
        print("Closing …", flush=True)
        return 0
    except (CoinTrouble, OSError) as error:
        print(f"Hollowbook could not start: {error}", file=sys.stderr)
        return 1
    finally:
        for door in doors:
            door.shutdown()
            door.server_close()
        if chain:
            chain.stop()


if __name__ == "__main__":
    sys.exit(main())
