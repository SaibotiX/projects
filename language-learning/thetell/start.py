"""Start The Tell with a private chain and worthless coins: python3 start.py"""

import argparse
import signal
import sys
import threading
from pathlib import Path

from thetell.chain import Chain
from thetell.web import LANGUAGES, Game, serve


def main() -> None:
    options = argparse.ArgumentParser(description="Start The Tell with worthless coins.")
    options.add_argument("--port", type=int, default=28800, help="page; the next 4 are Monero's")
    options.add_argument("--data", type=Path, default=Path(__file__).resolve().parent / "data")
    chosen = options.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print("Starting a private Monero chain with worthless coins. The first time takes a minute "
          "or two.", flush=True)
    chain = Chain(chosen.data / "chain", chosen.port + 1)
    try:
        game = Game(chain, chosen.data)
        game.fund_computers()
        threading.Thread(target=game.run, daemon=True).start()
        for language in LANGUAGES:
            game.ear(language)
        server = serve(game, chosen.port)
        print(f"\n  Open http://127.0.0.1:{chosen.port}/\n\n  Ctrl+C stops everything.", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        chain.stop()


if __name__ == "__main__":
    main()
