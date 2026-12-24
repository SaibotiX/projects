"""Entry point: `python3 serve.py` speaks MCP on stdio. An agent starts it; nobody types into it."""
import sys

from ringpass.mcp import serve

if __name__ == "__main__":
    sys.exit(serve())
