"""The web side: JSON for agents, plain pages for people."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import pages
from .accounts import Refused
from .ledger import canonical

HERE = Path(__file__).parent
MAX_BODY = 200_000


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    protocol_version = "HTTP/1.1"
    site = None
    lists = {}

    def version_string(self):
        return "missingyears"

    def log_message(self, *args):
        pass    # no log of visitors

    def send(self, status, kind, body):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def json(self, d, status=200):
        self.send(status, "application/json", json.dumps(d, indent=1, ensure_ascii=False) + "\n")

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlsplit(self.path)
        path, q = unquote(url.path), {k: v[0] for k, v in parse_qs(url.query).items()}
        site = self.site
        try:
            site.settle()
            if path == "/agent":
                return self.send(200, "text/plain", (HERE / "guide.txt").read_text())
            if path == "/work":
                return self.json(site.work(q.get("piece"), set(q.get("skip", "").split(",")), q.get("kind"), "brief" in q))
            if path == "/open":
                return self.json(site.open_list("doubt" in q, q.get("kind")))
            if path == "/companies":
                return self.json(site.closed_companies())
            if path == "/ledger":
                start = int(q["from"]) if q.get("from", "").isdigit() else 0
                blocks = site.ledger.blocks[start:]
                return self.send(200, "application/jsonl", "".join(canonical(b) + "\n" for b in blocks))
            if path == "/lists":
                return self.json({"lists": list(self.lists)})
            if path.startswith("/list/") and path[6:] in self.lists:
                return self.send(200, "application/gzip", self.lists[path[6:]].read_bytes())
            if path == "/numbers.csv":
                return self.send(200, "text/csv", pages.numbers(site))
            if path.startswith("/company/") and path.endswith(".csv") and path[9:-4] in site.shelf.companies:
                return self.send(200, "text/csv", pages.lines_csv(site, path[9:-4]))
            page = pages.page(site, path, q)
            if page:
                return self.send(200, "text/html", page)
            self.send(404, "text/html", pages.missing())
        except Refused as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True

    def do_POST(self):
        action = {"/check": self.site.check, "/mine": self.site.mine,
                  "/place": self.site.place}.get(self.path)
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.json({"error": f"send a JSON body of at most {MAX_BODY} bytes"}, 413)
        try:
            body = self.rfile.read(int(length))
            if not action:
                return self.json({"error": "POST goes to /check, /mine or /place"}, 404)
            try:
                d = json.loads(body)
            except (ValueError, RecursionError):
                raise Refused("the body is not JSON") from None
            fields = {"/place": ("piece", "commit")}.get(self.path, ("piece", "text"))
            if not isinstance(d, dict) or not all(isinstance(v, str) for v in d.values()):
                raise Refused("the body must be a JSON object whose values are texts")
            if any(f not in d for f in fields):
                raise Refused(f"the body needs {' and '.join(fields)}")
            self.json(action(d))
        except Refused as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True


def serve(site, lists, port):
    """"lists" are the files of the list of work, {hash: path}."""
    Handler.site, Handler.lists = site, lists
    ThreadingHTTPServer.request_queue_size = 64
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"missingyears: http://127.0.0.1:{port}/  ({len(site.ledger.blocks) - 1} blocks)", file=sys.stderr)
    # The figures that the plain program read are judged once, before somebody waits for a page.
    threading.Thread(target=pages.numbers, args=(site,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
