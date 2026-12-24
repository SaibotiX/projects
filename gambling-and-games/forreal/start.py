"""Serves For Real on this computer: python3 start.py [port]"""
import functools
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 30450


class Pages(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'")
        super().end_headers()

    def log_message(self, *args):
        """Keeps no log of who opened what."""


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT),
                                 functools.partial(Pages, directory=Path(__file__).parent / "web"))
    print(f"For Real: open http://127.0.0.1:{PORT}/   Ctrl+C stops it.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
