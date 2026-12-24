#!/usr/bin/env python3
"""Starts In Joe's House: serves the folder web on this computer only. Ctrl+C stops it."""
import argparse, functools, http.server, os, sys


class Pages(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".gz": "application/octet-stream", ".woff2": "font/woff2"}
    server_version, sys_version = "pages", ""

    def end_headers(self):
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                    "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)

    def log_message(self, *args):
        pass  # which bank somebody looked at is nobody's business


def server(port):
    web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Pages, directory=web))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=30400)
    port = p.parse_args().port
    try:
        s = server(port)
    except OSError:
        sys.exit(f"Port {port} is taken. Try: python3 start.py --port {port + 1}")
    print(f"In Joe's House is open at http://127.0.0.1:{port}   (Ctrl+C stops it)", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print()
