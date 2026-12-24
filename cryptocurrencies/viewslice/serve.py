"""Starts viewslice for an MCP client."""

import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE), str(_HERE / "vendor")]

from viewslice.mcp import Service, serve  # noqa: E402

if __name__ == "__main__":
    get = os.environ.get
    user, _, password = get("VIEWSLICE_WALLET_LOGIN", "").partition(":")
    serve(Service(get("VIEWSLICE_NODE", "http://127.0.0.1:18081"), get("VIEWSLICE_WALLET"),
                  (user, password) if user else None,
                  Path(get("VIEWSLICE_HOME") or _HERE / "data")))
