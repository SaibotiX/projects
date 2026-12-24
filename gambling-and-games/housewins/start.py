#!/usr/bin/env python3
"""Starts housewins with worthless practice coins and opens nothing to the network."""

import argparse
import importlib
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEEDS = ["py_ecc==8.0.0", "segno==1.6.6"]
sys.path.insert(0, str(HERE / "deps"))


def get_needs() -> None:
    try:
        import py_ecc  # noqa: F401
        import segno  # noqa: F401
    except ImportError:
        print("First start: fetching two libraries ...", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target",
                        str(HERE / "deps"), *NEEDS], check=True)
        importlib.invalidate_caches()  # Python remembers that the folder was not there.


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=28850, help="this port and the four after it")
    options.add_argument("--data", type=Path, default=HERE / "data")
    options.add_argument("--monero", type=Path, default=Path(
        os.environ.get("MONERO_DIR", HERE.parent.parent / ".tools" / "monero")),
        help="the folder with monerod and monero-wallet-rpc")
    options.add_argument("--stagenet", metavar="HOST:PORT",
                         help="use Monero's public test network through this node; no practice pocket")
    options.add_argument("--public-clock", action="store_true",
                         help="lock practice jars with the public clock drand, which cannot jump")
    chosen = options.parse_args()
    get_needs()
    from housewins import book, monero, practice, timelock, web

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    network = "stagenet" if chosen.stagenet else "regtest"
    data = chosen.data / network
    data.mkdir(parents=True, exist_ok=True)
    programs, stop, workers = monero.Programs(chosen.monero, data), threading.Event(), []
    try:
        print("Setting the table ...", flush=True)
        if chosen.stagenet:
            host, _, port = chosen.stagenet.rpartition(":")
            node, address, pocket = monero.Rpc(host, int(port)), chosen.stagenet, None
            if node.call("get_info")["nettype"] != "stagenet":
                sys.exit("That node is not on stagenet.")
        else:
            node, address = programs.node(chosen.port + 1), f"127.0.0.1:{chosen.port + 1}"
        till = programs.wallets("house", chosen.port + 3, address, network)
        if not chosen.stagenet:
            pocket = practice.Pocket(node, programs.wallets("own", chosen.port + 4, address,
                                                            network))
            workers.append(threading.Thread(target=pocket.run, args=(stop,)))
        public = chosen.stagenet or chosen.public_clock
        kept = book.Book(data, network, till, node, pocket, timelock.Drand() if public else None)

        def look():
            while not stop.wait(1.5):
                kept.tick()

        workers.append(threading.Thread(target=look))
        for worker in workers:
            worker.start()
        web.serve(kept, chosen.port)
        print(f"The table is set: http://127.0.0.1:{chosen.port}   (stop with Ctrl+C)", flush=True)
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    except monero.MoneroError as error:
        sys.exit(f"The Monero programs did not start: {error}")
    finally:
        stop.set()
        for worker in workers:
            worker.join()
        programs.stop()


if __name__ == "__main__":
    main()
