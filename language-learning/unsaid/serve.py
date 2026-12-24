"""Starts unsaid as an MCP server on standard input and output."""

import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "vendor"
if not VENDOR.exists():
    sys.exit("unsaid is not set up yet. Run: python3 setup.py")
sys.path.insert(0, str(VENDOR))

from unsaid.server import serve

if __name__ == "__main__":
    serve()
