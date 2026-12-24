"""Knock Before You Enter: serves the page on this computer.

    python3 start.py [--port 30850]
"""

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
                      ".dat": "text/plain; charset=utf-8", "": "application/octet-stream"}

    def __init__(self, *args):
        super().__init__(*args, directory=str(WEB))

    def end_headers(self):
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)

    def log_message(self, *args):
        pass  # nothing about visitors is written down


if __name__ == "__main__":
    options = argparse.ArgumentParser(description="Knock Before You Enter")
    options.add_argument("--port", type=int, default=30850)
    port = options.parse_args().port
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        raise SystemExit(f"Port {port} is taken. Try: python3 start.py --port {port + 1}")
    print(f"Knock Before You Enter: http://127.0.0.1:{port}/   (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
