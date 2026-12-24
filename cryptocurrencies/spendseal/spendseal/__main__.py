"""Starts one agent's spendseal from environment variables; README.md lists them."""

import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))

from .buyer import Buyer  # noqa: E402
from .mcp import serve  # noqa: E402
from .monero import MoneroError, Node, Wallet, to_pico  # noqa: E402
from .seller import Seller  # noqa: E402
from .shop import open_shop  # noqa: E402


def main() -> None:
    env = os.environ.get
    node = Node(env("SPENDSEAL_NODE", "http://127.0.0.1:18081"))
    wallet = Wallet(env("SPENDSEAL_WALLET", "http://127.0.0.1:18083"), env("SPENDSEAL_WALLET_LOGIN"))
    home = Path(env("SPENDSEAL_HOME", str(ROOT / "data")))
    try:
        if node.network() == "mainnet" and env("SPENDSEAL_MAINNET") != "yes":
            sys.exit("spendseal: this node is on mainnet; set SPENDSEAL_MAINNET=yes for real money")
        wallet.address()
    except MoneroError as error:
        sys.exit(f"spendseal: {error}")
    buyer = Buyer(wallet, node, home / "bought", to_pico(env("SPENDSEAL_LIMIT_XMR", "0.01")))
    seller = Seller(wallet, home / "sold", int(env("SPENDSEAL_CONFIRMATIONS", "1")))
    port = env("SPENDSEAL_SHOP_PORT")
    if port:
        open_shop(seller, int(port))
    if sys.argv[1:] == ["shop"]:
        if not port:
            sys.exit("spendseal: set SPENDSEAL_SHOP_PORT")
        threading.Event().wait()
    serve(buyer, seller, f"http://127.0.0.1:{port}" if port else None)


if __name__ == "__main__":
    main()
