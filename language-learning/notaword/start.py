"""Serves Not a Word of Chinese on this computer. What a reader writes stays in their browser."""
import argparse, http.server, sys
from functools import partial
from pathlib import Path


class Pages(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".woff2": "font/woff2"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, *args):
        pass  # keep no record of who read what


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--port", type=int, default=29900)
port = parser.parse_args().port
try:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), partial(Pages, directory=Path(__file__).resolve().parent / "web"))
except OSError as error:
    sys.exit(f"Port {port} cannot be used ({error.strerror}). Try: python3 start.py --port {port + 1}")
print(f"Not a Word of Chinese: open http://127.0.0.1:{port}   (Ctrl+C stops it)", flush=True)
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
