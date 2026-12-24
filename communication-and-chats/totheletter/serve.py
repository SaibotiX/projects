#!/usr/bin/env python3
"""Serves To the Letter on this computer: python3 serve.py [port]. Keeps nothing and logs nothing."""
import functools
import http.server
import pathlib
import sys

WEB = pathlib.Path(__file__).resolve().parent / "web"
POLICY = ("default-src 'none'; script-src 'self'; worker-src 'self'; style-src 'self' 'unsafe-inline'; "
          "font-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Page(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".ttf": "font/ttf"}

    def end_headers(self):
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 30350
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Page, directory=str(WEB)))
    except OSError:
        sys.exit(f"Port {port} is taken. Try another one: python3 serve.py {port + 1}")
    print(f"To the Letter is at http://127.0.0.1:{port} (stop with Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
