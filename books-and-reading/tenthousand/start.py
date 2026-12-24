"""Opens the library on this machine with worthless coins: python3 start.py"""

import argparse
import shutil
import signal
import socket
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=29150, help="the website; the four ports after it are used too")
    options.add_argument("--data", type=Path, default=HERE / "data", help="tickets and the practice chain")
    options.add_argument("--fresh", action="store_true", help="forget all tickets and practice coins first")
    options.add_argument("--price", default="0.05", help="what a year costs, in Monero; an example")
    chosen = options.parse_args()
    try:
        import segno  # noqa: F401
    except ImportError:
        raise SystemExit("One package is missing. Run: python3 -m pip install --target vendor -r requirements.txt")
    from desk import practice, web
    from desk.monero import PICO
    from desk.tickets import Tickets

    if not (practice.TOOLS / "monerod").exists():
        raise SystemExit(f"The Monero programs are missing in {practice.TOOLS}.")
    for port in range(chosen.port, chosen.port + 5):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is in use. Is the library open already? Else add --port 29160.")
    if chosen.fresh and chosen.data.exists():
        shutil.rmtree(chosen.data)
    chosen.data.mkdir(parents=True, exist_ok=True)

    def leave(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, leave)
    print("Opening the library. The first time takes up to a minute.", flush=True)
    price = round(float(chosen.price) * PICO)
    chain = practice.Chain(chosen.data, chosen.port + 1)
    try:
        chain.start()
        site = web.Site(Tickets(chosen.data / "tickets.json", chain.till, price), chain, price)
        print(f"Open http://127.0.0.1:{chosen.port}  (Ctrl+C closes everything)", flush=True)
        web.serve(site, chosen.port).serve_forever()
    except KeyboardInterrupt:
        print("Closing ...", flush=True)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        chain.stop()


if __name__ == "__main__":
    main()
