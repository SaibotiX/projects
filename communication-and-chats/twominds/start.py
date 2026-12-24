"""Start twominds with a private chain and worthless coins: python3 start.py [--fresh]"""

import argparse
import secrets
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor"))

from twominds.chain import Chain  # noqa: E402
from twominds.demo import Demo  # noqa: E402
from twominds.purse import Purse  # noqa: E402
from twominds.rooms import Rooms  # noqa: E402
from twominds.web import App, serve  # noqa: E402


def main() -> None:
    options = argparse.ArgumentParser(description="Start twominds with worthless coins.")
    options.add_argument("--port", type=int, default=28450, help="page; the next 4 are Monero's")
    options.add_argument("--data", type=Path, default=HERE / "data")
    options.add_argument("--fresh", action="store_true", help="throw the practice town away first")
    chosen = options.parse_args()
    if chosen.fresh and (chosen.data / "rooms.db").exists():
        shutil.rmtree(chosen.data)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print("Starting a private Monero chain with worthless coins. Half a minute, or a few on "
          "a busy machine.",
          flush=True)
    chain = Chain(chosen.data / "chain", chosen.port + 1)
    rooms = Rooms(str(chosen.data / "rooms.db"), time.time)
    purse = Purse(chain.house, chain.node, rooms, after_send=chain.mine)
    purse.recover()
    demo = Demo(chain, rooms, purse)
    host_key = rooms.remember("host key", lambda: secrets.token_urlsafe(24))
    threading.Thread(target=purse.run, daemon=True).start()
    server = serve(App(rooms, purse, demo, host_key), chosen.port)
    print(f"\n  Open      http://127.0.0.1:{chosen.port}/\n"
          f"  For the host: http://127.0.0.1:{chosen.port}/host#key={host_key}\n\n"
          "  Ctrl+C stops everything.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        chain.stop()


if __name__ == "__main__":
    main()
