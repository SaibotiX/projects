"""Opens the register on this machine with worthless coins: python3 start.py"""

import argparse
import shutil
import signal
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=29350, help="the website; the four ports after it are used too")
    options.add_argument("--data", type=Path, default=HERE / "data", help="tickets, search index and practice chain")
    options.add_argument("--fresh", action="store_true", help="forget all tickets and practice coins first")
    options.add_argument("--no-money", action="store_true", help="without the Monero chain: only the open companies and the search")
    options.add_argument("--price", default="0.05", help="what a year costs, in Monero; an example")
    chosen = options.parse_args()
    try:
        import segno  # noqa: F401
    except ImportError:
        raise SystemExit("One package is missing. Run: python3 -m pip install --target vendor -r requirements.txt")
    from desk import practice, web
    from desk.monero import PICO
    from desk.search import Search, prepare
    from desk.tickets import Tickets

    if not chosen.no_money and not (practice.TOOLS / "monerod").exists():
        raise SystemExit(f"The Monero programs are missing in {practice.TOOLS}. Without them: python3 start.py --no-money")
    for port in range(chosen.port, chosen.port + 5):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is in use. Is the register open already? Else add --port 29360.")
    if chosen.fresh and chosen.data.exists():
        shutil.rmtree(chosen.data)
    chosen.data.mkdir(parents=True, exist_ok=True)

    def leave(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, leave)
    chain = None
    try:
        print("Opening the register. The first time takes a minute or two.", flush=True)
        price = round(float(chosen.price) * PICO)
        site = web.Site(Search(prepare(chosen.data)), price)
        server = web.serve(site, chosen.port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"Open http://127.0.0.1:{chosen.port}  (Ctrl+C closes everything)", flush=True)
        if not chosen.no_money:
            chain = practice.Chain(chosen.data, chosen.port + 1)
            chain.start()
            site.chain, site.tickets = chain, Tickets(chosen.data / "tickets.json", chain.till, price)
            print("The desk for tickets is open too.", flush=True)
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Closing ...", flush=True)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if chain:
            chain.stop()


if __name__ == "__main__":
    main()
