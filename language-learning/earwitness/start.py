#!/usr/bin/env python3
"""Starts Earwitness on this computer: python3 start.py, then open the address it prints."""
import argparse
import http.server
import pathlib

WEB = pathlib.Path(__file__).resolve().parent / "web"
RULES = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
    "style-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-cache",
}


class Files(http.server.SimpleHTTPRequestHandler):
    """The files of web/, and nothing else. What visitors write never comes here."""

    extensions_map = http.server.SimpleHTTPRequestHandler.extensions_map | {
        ".js": "text/javascript", ".woff2": "font/woff2", ".gz": "application/octet-stream"}
    server_version, sys_version = "earwitness", ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB, **kwargs)

    def list_directory(self, path):
        self.send_error(404)

    def end_headers(self):
        if self.path.split("?")[0].endswith(".gz"):
            self.send_header("Content-Encoding", "gzip")
        for name, value in RULES.items():
            self.send_header(name, value)
        super().end_headers()

    def log_message(self, *args):
        """Keeps no log."""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=30000)
    port = parser.parse_args().port
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Files)
    except OSError as error:
        raise SystemExit(f"Port {port} cannot be used ({error.strerror}). Try: python3 start.py --port {port + 1}")
    print(f"Earwitness is open at http://127.0.0.1:{port}/   (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
