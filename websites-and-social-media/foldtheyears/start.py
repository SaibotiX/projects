#!/usr/bin/env python3
"""Starts Fold the Years in Half on this computer only. Ctrl+C stops it."""
import argparse, functools, http.server, json, os, re, sys, urllib.parse

import archive


class Pages(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}
    server_version, sys_version = "pages", ""

    def end_headers(self):
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src blob: data:; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        where = urllib.parse.urlsplit(self.path)
        if not where.path.startswith("/api/"):
            return super().do_GET()
        # Only this page may make this computer ask the Archive: no other site, and no other name for this address.
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return self.send_error(403)
        asked = {k: v[0] for k, v in urllib.parse.parse_qs(where.query).items()}
        try:
            url = archive.address(asked.get("page", ""))
            if where.path == "/api/versions":
                years = [y if re.fullmatch(r"(19|20)\d\d", y) else "" for y in (asked.get("from", ""), asked.get("to", ""))]
                self.answer(200, {"page": url, "times": archive.versions(url, *years)})
            elif where.path == "/api/page" and re.fullmatch(r"\d{14}", asked.get("at", "")):
                at, lines = archive.page(url, asked["at"])
                self.answer(200, {"at": at, "lines": [x[:600] for x in lines[:900]]})
            else:
                self.send_error(404)
        except archive.Trouble as e:
            self.answer(502, {"trouble": str(e), "lost": e.lost})

    def answer(self, status, what):
        body = json.dumps(what).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def list_directory(self, path):
        self.send_error(404)

    def log_message(self, *args):
        pass  # who folds what is nobody's business


def server(port):
    web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Pages, directory=web))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=30600)
    port = p.parse_args().port
    try:
        s = server(port)
    except OSError:
        sys.exit(f"Port {port} is taken. Try: python3 start.py --port {port + 1}")
    print(f"Fold the Years in Half is open at http://127.0.0.1:{port}   (Ctrl+C stops it)", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print()
