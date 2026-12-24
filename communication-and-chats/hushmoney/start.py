"""Start Hush Money with a private chain and worthless coins: python3 start.py"""

import argparse
import signal
import sys
import threading
from pathlib import Path

from hushmoney.chain import Chain
from hushmoney.store import Store
from hushmoney.web import Site, serve


def main() -> None:
    options = argparse.ArgumentParser(description="Start Hush Money with worthless coins.")
    options.add_argument("--port", type=int, default=28900, help="page; the next 4 are Monero's")
    options.add_argument("--data", type=Path, default=Path(__file__).resolve().parent / "data")
    chosen = options.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print("Starting a private Monero chain with worthless coins. The first time takes a minute "
          "or two.", flush=True)
    chain = Chain(chosen.data / "chain", chosen.port + 1)
    try:
        site = Site(Store(chosen.data / "house.db"), chain)
        threading.Thread(target=site.run, daemon=True).start()
        server = serve(site, chosen.port)
        print(f"\n  Open http://127.0.0.1:{chosen.port}/\n\n  Ctrl+C stops everything.", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        chain.stop()


if __name__ == "__main__":
    main()
