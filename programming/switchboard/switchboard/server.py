"""The web side: pages for people, a small machine interface for agents, on 127.0.0.1 only."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from . import pages
from .judge import Refused
from .ledger import canonical

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BODY = 40000


class Handler(BaseHTTPRequestHandler):
    site = None
    timeout = 60

    def version_string(self):
        return "switchboard"

    def log_message(self, *args):
        pass                                                    # no log of visitors

    def send(self, status, kind, body, more=()):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind if kind.startswith("image/") else kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; "
                         "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for name, value in more:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def json(self, d, status=200):
        self.send(status, "application/json", json.dumps(d, indent=1, ensure_ascii=False) + "\n")

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url, site = urlsplit(self.path), self.site
        q = {key: values[0] for key, values in parse_qs(url.query).items()}
        path = unquote(url.path) if url.path.count("/") < 2 else url.path.rsplit("/", 1)[0].replace("%20", " ") + "/" + url.path.rsplit("/", 1)[1]
        try:
            if path == "/agent":
                return self.send(200, "text/plain", open(HERE + "/guide.txt").read())
            if path == "/work":
                return self.json(site.work(q.get("command"), q.get("piece"), set(q.get("skip", "").split(",")), q.get("shelf")))
            if path == "/manual":
                text = site.pieces.manual(q.get("command", ""))
                return self.send(200, "text/plain", text) if text else self.json({"error": "no such command"}, 404)
            if path == "/closed":
                return self.json(site.closed(q.get("name", "")))
            if path == "/state":
                return self.json(site.standing())
            if path == "/packages.txt":
                return self.send(200, "text/plain", "".join(s.packages for s in site.pieces.shelves.values()))
            if path == "/ledger.jsonl":
                first = int(q.get("from", "0")) if q.get("from", "0").isdigit() else 0
                return self.send(200, "application/jsonl", "".join(canonical(b) + "\n" for b in site.ledger.blocks[first:]))
            if path == "/picture":
                piece, run = q.get("piece", ""), q.get("run")
                found = pages.picture_of(site, piece, run, q.get("name", "")) if run in ("with", "without") and piece in site.pieces \
                    and pages.outcome(site, piece) else None
                return self.send(200, *found) if found else self.send(404, "text/html", pages.missing())
            if path == "/find":
                target, page = pages.find(site, q.get("q", "")[:100])
                return self.send(303, "text/plain", "", [("Location", target)]) if target else self.send(200, "text/html", page)
            page = pages.page(site, path, self.headers.get("Host", "ADDRESS")[:80])
            self.send(200, "text/html", page) if page else self.send(404, "text/html", pages.missing())
        except Refused as problem:
            self.json({"error": str(problem)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True

    def do_POST(self):
        action = {"/try": self.site.attempt, "/mine": self.site.mine, "/place": self.site.place}.get(self.path)
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.json({"error": f"send a JSON body of at most {MAX_BODY} bytes"}, 413)
        try:
            body = self.rfile.read(int(length))
            if not action:
                return self.json({"error": "POST goes to /try, /mine or /place"}, 404)
            try:
                d = json.loads(body)
            except (ValueError, RecursionError):
                raise Refused("the body is not JSON") from None
            if not isinstance(d, dict):
                raise Refused("the body must be a JSON object")
            self.json(action(d))
        except Refused as problem:
            self.json({"error": str(problem)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True


def serve(site, port):
    Handler.site = site
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"switchboard: http://127.0.0.1:{port}/  ({len(site.ledger.solved)} switches shown)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
