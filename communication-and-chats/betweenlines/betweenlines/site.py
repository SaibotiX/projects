"""The web server: pages, and the few requests they make. It keeps no log of requests."""

import io
import json
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import segno

from .post import Refused
from .till import PRICE, MoneyError

WEB = Path(__file__).resolve().parent.parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8", ".svg": "image/svg+xml"}
PAGES = {"/": "index.html", "/house": "house.html", "/practice": "practice.html", "/see": "see.html"}
LONGEST = 40_000_000
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'self'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}


class Site:
    def __init__(self, post):
        self.post = post
        self.till = self.chain = None
        self.money = "off"  # off, opening, open, or what went wrong

    def act(self, action, wish):
        if action == "found":
            return self.post.found(wish)
        if action == "join":
            return self.post.join(wish)
        if action not in ("pay", "paytoy"):
            return self.post.do(action, wish)
        house = self.post.member(wish)["house"]
        if not self.till:
            return {"money": self.money}
        try:
            if action == "paytoy":
                months = wish.get("months")
                if months not in (1, 3):
                    raise Refused(400, "The practice purse pays for one month or for three.")
                self.chain.pay(self.till.address(house), months * PRICE)
            view = self.till.view(house)
        except MoneyError as error:
            raise Refused(503, f"The till is stuck: {error}. Nothing was lost; try again in a minute.") from error
        code = io.BytesIO()
        segno.make("monero:" + view["address"], error="m").save(code, kind="svg", scale=4, border=2, dark="#1d2b45", light="#fff")
        return {"money": self.money, **view, "code": code.getvalue().decode()}


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "betweenlines", "", "HTTP/1.1"
    timeout = 60
    site = None

    def log_message(self, *_):
        pass  # who asked for what is nobody's business

    def _answer(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, separators=(",", ":")).encode()
        self.send_response(status)
        for name, value in {**HEADERS, "Content-Type": kind, "Content-Length": str(len(data))}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        file = WEB / PAGES.get(path, path.lstrip("/"))
        if file.parent != WEB or not file.is_file() or file.suffix not in TYPES:
            self._answer(404, b"There is no page here. The front page is at /", "text/plain; charset=utf-8")
            return
        self._answer(200, file.read_bytes(), TYPES[file.suffix])

    do_HEAD = do_GET

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > LONGEST:
            self.close_connection = True
            self._answer(413, {"error": "That is too much at once."})
            return
        body = self.rfile.read(int(length))
        try:
            wish = json.loads(body)
            if not self.path.startswith("/api/") or not isinstance(wish, dict):
                raise ValueError
            self._answer(200, self.site.act(self.path[5:], wish))
        except Refused as error:
            self._answer(error.status, {"error": str(error)})
        except ValueError:
            self._answer(400, {"error": "This request makes no sense. Load the page again."})
        except ConnectionError:
            pass  # the visitor left
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._answer(500, {"error": "Something broke on our side. Nothing you wrote was lost; try again."})


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, address)


def serve(site, port):
    handler = type("Bound", (Handler,), {"site": site})
    return Server(("127.0.0.1", port), handler)
