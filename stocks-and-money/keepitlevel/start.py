"""Serves Keep It Level on this computer only."""

import argparse
import functools
import http.server
import pathlib

FILES = {"/": "index.html", "/index.html": "index.html", "/main.js": "main.js",
         "/view.js": "view.js", "/rules.js": "rules.js"}


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8"}

    def send_head(self):
        name = FILES.get(self.path.split("?")[0])
        if name is None:
            self.send_error(404, "There is only one page here: /")
            return None
        self.path = "/" + name
        return super().send_head()

    def end_headers(self):
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=30650)
    port = options.parse_args().port
    here = functools.partial(Handler, directory=str(pathlib.Path(__file__).resolve().parent))
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), here)
    except OSError as why:
        raise SystemExit(f"Port {port} cannot be used ({why.strerror}). Try: python3 start.py --port {port + 1}")
    print(f"Keep It Level: open http://127.0.0.1:{port}   (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
