"""Opens In Your Letters on this machine with worthless coins: python3 start.py"""

import argparse
import shutil
import signal
import socket
import threading
from pathlib import Path

from desk import practice, web
from desk.monero import PICO, MoneroError
from desk.rolls import Rolls

HERE = Path(__file__).resolve().parent


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=29600, help="the website; the four ports after it are used too")
    options.add_argument("--data", type=Path, default=HERE / "data", help="rolls and the practice chain")
    options.add_argument("--fresh", action="store_true", help="forget all rolls and practice coins first")
    options.add_argument("--no-money", action="store_true", help="starts nothing of Monero; every roll is free")
    options.add_argument("--price", default="0.01", help="what 30 days of a roll cost, in Monero; an example")
    chosen = options.parse_args()

    if not chosen.no_money and not (practice.TOOLS / "monerod").exists():
        raise SystemExit(f"The Monero programs are missing in {practice.TOOLS}. Without them: python3 start.py --no-money")
    for port in range(chosen.port, chosen.port + (1 if chosen.no_money else 5)):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is in use. Is the program open already? Else add --port 29610.")
    if chosen.fresh and chosen.data.exists():
        shutil.rmtree(chosen.data)
    chosen.data.mkdir(parents=True, exist_ok=True)

    def leave(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, leave)
    price = round(float(chosen.price) * PICO)
    chain = None if chosen.no_money else practice.Chain(chosen.data, chosen.port + 1)
    done = threading.Event()
    try:
        if chain:
            print("Starting the practice coins. The first time takes up to a minute.", flush=True)
            chain.start()
        rolls = Rolls(chosen.data, chain and chain.till, price)
        threading.Thread(target=tidy, args=(rolls, done), daemon=True).start()
        print(f"Open http://127.0.0.1:{chosen.port}  (Ctrl+C closes everything)", flush=True)
        web.serve(web.Site(rolls, chain), chosen.port).serve_forever()
    except KeyboardInterrupt:
        print("Closing ...", flush=True)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        done.set()
        if chain:
            chain.stop()


def tidy(rolls: Rolls, done: threading.Event) -> None:
    while not done.wait(3600):
        try:
            rolls.sweep()
        except MoneroError as error:
            print(f"Monero: {error}", flush=True)


if __name__ == "__main__":
    main()
