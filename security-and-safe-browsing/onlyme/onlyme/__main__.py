import os
import signal
import sys
from pathlib import Path

from .line import Line
from .mcp import serve
from .monero import MoneroError, Nodes, Wallets
from .proof import Peers


def main() -> None:
    get = os.environ.get
    if not get("ONLYME_MEMORY"):
        sys.exit("set ONLYME_MEMORY to the folder that holds the agent's memory")
    folder = Path(get("ONLYME_MEMORY")).resolve()
    home = Path(get("ONLYME_HOME") or Path(__file__).resolve().parent.parent / "data").resolve()
    if home.is_relative_to(folder):
        sys.exit("ONLYME_HOME must lie outside ONLYME_MEMORY: it changes with every claim")
    home.mkdir(parents=True, exist_ok=True)
    nodes = Nodes(get("ONLYME_NODES", "http://127.0.0.1:18081").split(","))
    settled = int(get("ONLYME_CONFIRMATIONS", "10"))
    if settled < 1:
        sys.exit("ONLYME_CONFIRMATIONS must be at least 1")
    try:
        network = nodes.network()
    except MoneroError as error:
        sys.exit(str(error))
    if network == "mainnet" and get("ONLYME_MAINNET") != "yes":
        sys.exit("this node is on mainnet: set ONLYME_MAINNET=yes to use real money")
    wallets = Wallets(get("ONLYME_WALLET_RPC", "monero-wallet-rpc"), nodes.urls[0], network)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # so that the wallet stops too
    try:
        serve(Line(home, folder, nodes, wallets, settled), Peers(home, nodes, settled), home)
    finally:
        wallets.stop()


main()
