"""Starts Slowly Ours on this machine with worthless coins: python3 start.py"""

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
    options.add_argument("--empty", action="store_true", help="a home of your own, without computer flatmates")
    options.add_argument("--fresh", action="store_true", help="forget the practice so far and begin again")
    options.add_argument("--port", type=int, default=29050, help="the website; the four ports after it are used too")
    options.add_argument("--data", type=Path, default=HERE / "data")
    chosen = options.parse_args()
    try:
        import segno  # noqa: F401
    except ImportError:
        raise SystemExit("One package is missing. Run: python3 -m pip install --target vendor -r requirements.txt")
    from slowlyours import keeper, practice, web
    from slowlyours.home import Home

    if not (practice.TOOLS / "monerod").exists():
        raise SystemExit(f"The Monero programs are missing in {practice.TOOLS}.")
    for port in range(chosen.port, chosen.port + 5):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is in use. Is Slowly Ours already running? Else add --port 29070.")
    folder = chosen.data / ("own" if chosen.empty else "flat")
    if chosen.fresh and folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)

    def leave(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, leave)
    print("Starting the practice chain. The first start takes about a minute.", flush=True)
    chain, watcher = practice.Chain(folder, chosen.port + 1), None
    try:
        chain.start()

        def new_address():
            made = chain.till.call("create_address", account_index=0)
            return made["address"], made["address_index"]

        home = Home(folder / "home.sqlite", new_address)
        if not chosen.empty and not home.get("you"):
            if home.people():
                raise SystemExit("The first start was interrupted. Start once more with --fresh.")
            keeper.furnish(home, chain)
        watcher = keeper.Keeper(home, chain)
        site = web.serve(web.Site(home, watcher, chain, chosen.port))
        watcher.start()
        print(f"Open http://127.0.0.1:{chosen.port}  (Ctrl+C stops everything)", flush=True)
        site.serve_forever()
    except KeyboardInterrupt:
        print("Stopping ...", flush=True)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if watcher:
            watcher.stop()
        chain.stop()


if __name__ == "__main__":
    main()
