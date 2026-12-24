"""Start the MCP server: python3 serve.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from workreceipt.server import main  # noqa: E402

main()
