"""The web side: JSON for agents, pages and the running programs for people."""

import gzip
import json
import re
import sys
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import pages
from .build import Refused
from .kit import HERE
from .repair import canonical

GUIDE = Path(__file__).with_name("guide.txt")
MAX_BODY = 600_000
WEB = {"page.js", "worker.js", "machine.js", "terminal.js"}
KIND = {".js": "text/javascript", ".wasm": "application/wasm", ".json": "application/json"}


@lru_cache(200)
def packed(path, changed):
    return gzip.compress(Path(path).read_bytes(), 6)


class Handler(BaseHTTPRequestHandler):
    timeout = 60
    protocol_version = "HTTP/1.1"
    site = None

    def version_string(self):
        return "runsagain"

    def log_message(self, *args):
        pass    # no log of visitors

    def send(self, status, kind, data, more=()):
        if isinstance(data, str):
            data = data.encode("utf-8", "replace")
        self.send_response(status)
        self.send_header("Content-Type", kind if kind.startswith("application/wasm") else kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; "
                         "style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        # Together these let a program wait for a key in a thread of its own.
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for name, value in more:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def json(self, d, status=200):
        self.send(status, "application/json", json.dumps(d, indent=1, ensure_ascii=False) + "\n")

    def file(self, path):
        if "gzip" in self.headers.get("Accept-Encoding", ""):
            return self.send(200, KIND[path.suffix], packed(str(path), path.stat().st_mtime_ns), [("Content-Encoding", "gzip"), ("Cache-Control", "no-cache")])
        self.send(200, KIND[path.suffix], path.read_bytes(), [("Cache-Control", "no-cache")])

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlsplit(self.path)
        path, q = unquote(url.path), {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        site = self.site

        def whole(name, default):
            try:
                return int(q[name]) if q.get(name) else default
            except ValueError:
                raise Refused(f"{name} must be a number") from None
        try:
            site.settle()
            if path == "/agent":
                return self.send(200, "text/plain", GUIDE.read_text())
            if path == "/work":
                return self.json(site.work(q.get("piece"), set(q.get("skip", "").split(",")), q.get("shelf", ""), whole("max", 10 ** 9)))
            if path == "/text":
                return self.send(200, "text/plain", site.text(q.get("piece", ""), q.get("file", ""), whole("from", 1), whole("lines", 0)))
            if path == "/search":
                return self.send(200, "text/plain", site.search(q.get("piece", ""), q.get("words", "")) + "\n")
            if path == "/closed":
                return self.json(site.closed(q.get("shelf", ""), q.get("words", "")[:60]))
            if path == "/runs":
                return self.json(site.runs(q.get("words", "")))
            if path == "/block":
                height = whole("height", 0)
                if not 0 <= height < len(site.ledger.blocks):
                    raise Refused("there is no such block")
                return self.json(site.ledger.blocks[height])
            if path == "/ledger":
                return self.send(200, "application/jsonl", "".join(canonical(b) + "\n" for b in site.ledger.blocks[max(0, whole("from", 0)):]))
            if path.startswith("/web/") and path[5:] in WEB:
                return self.file(HERE / "web" / path[5:])
            m = re.fullmatch(r"/program/(\d+|w-[\w.+-]+)\.(wasm|json)", path)
            if m and (site.folder / "programs" / f"{m[1]}.{m[2]}").exists():
                return self.file(site.folder / "programs" / f"{m[1]}.{m[2]}")
            if path.startswith("/program/") and "about" in q:
                d = site.program(path[9:])
                return self.json(d | {"who": pages.who(site, d), "about": pages.asleep(site, d["id"]) if "waits" in d else pages.about(site, d["id"])}) if d else self.json({"error": "it does not run yet"}, 404)
            page = None
            if path == "/" or path.startswith("/p/") and site.program(path[3:]):
                page = pages.index(site, path[3:])
            elif path == "/waiting":
                page = pages.waiting(site, q.get("q", "")[:60])
            elif path == "/blocks":
                page = pages.blocks(site)
            elif path == "/how":
                host = self.headers.get("Host", "")
                page = pages.how("http://" + host if re.fullmatch(r"[\w.:-]{1,100}", host) else "http://ADDRESS")
            elif path.startswith("/text/") and path[6:] in site.pieces:
                page = pages.old_text(site, path[6:], q.get("file", ""))
            self.send(200 if page else 404, "text/html", page or pages.missing())
        except Refused as e:
            self.json({"error": str(e)}, 400)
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
        except Refused as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True


def serve(site, port):
    Handler.site = site
    ThreadingHTTPServer.request_queue_size = 64
    ThreadingHTTPServer.daemon_threads = True
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"runsagain: http://127.0.0.1:{port}/  ({len(site.ledger.blocks) - 1} blocks)", file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
