"""The web side: JSON for agents, plain pages for people."""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import pages
from .kernel import Refused
from .ledger import canonical

HERE = Path(__file__).parent
MAX_BODY = 200_000


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    protocol_version = "HTTP/1.1"
    site = list_file = None

    def version_string(self):
        return "everyn"

    def log_message(self, *args):
        pass    # no log of visitors

    def send(self, status, kind, body):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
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
            if path in ("/agent", "/language"):
                name = {"/agent": "guide.txt", "/language": "language.txt"}[path]
                return self.send(200, "text/plain", (HERE / name).read_text())
            if path == "/work":
                skip = set(q.get("skip", "").split(","))
                return self.json(site.work(q.get("problem"), skip))
            if path == "/open":
                return self.json(pages.open_problems(site))
            if path == "/value":
                return self.json(site.value(q.get("of", ""), q.get("problem", "")))
            if path == "/ledger":
                start = int(q["from"]) if q.get("from", "").isdigit() else 0
                blocks = site.ledger.blocks[start:]
                return self.send(200, "application/jsonl", "".join(canonical(b) + "\n" for b in blocks))
            if path == "/list":
                return self.send(200, "text/plain", self.list_file.read_bytes())
            if path == "/shortcuts.py":
                return self.send(200, "text/x-python", pages.shortcuts(site))
            page = pages.page(site, path)
            if page:
                return self.send(200, "text/html", page)
            self.send(404, "text/html", pages.missing())
        except Refused as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True

    def do_POST(self):
        action = {"/check": self.site.check, "/solve": self.site.solve, "/note": self.site.note,
                  "/place": self.site.place}.get(self.path)
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.json({"error": f"send a JSON body of at most {MAX_BODY} bytes"}, 413)
        try:
            body = self.rfile.read(int(length))
            if not action:
                return self.json({"error": "POST goes to /check, /solve, /note or /place"}, 404)
            try:
                d = json.loads(body)
            except (ValueError, RecursionError):
                raise Refused("the body is not JSON") from None
            fields = {"/place": ("problem", "commit")}.get(self.path, ("problem", "text"))
            if not isinstance(d, dict) or not all(isinstance(v, str) for v in d.values()):
                raise Refused("the body must be a JSON object whose values are texts")
            if any(f not in d for f in fields):
                raise Refused(f"the body needs {' and '.join(fields)}")
            self.json(action(d))
        except Refused as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True


def serve(site, list_file, port):
    Handler.site, Handler.list_file = site, Path(list_file)
    ThreadingHTTPServer.request_queue_size = 64
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"everyn: http://127.0.0.1:{port}/  ({len(site.ledger.blocks) - 1} blocks)", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
