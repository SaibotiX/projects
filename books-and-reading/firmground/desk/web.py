"""The website: maps, readers' steps, the practice corner and the desk for map cases.

No request is written down. Where a person is in a book, and every book they bring, stays in the browser.
"""

import datetime
import gzip
import io
import json
import re
import threading
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import segno

from .cases import Empty
from .ground import survey
from .monero import PICO, MoneroError
from .play import play
from .steps import TooMany

HERE = Path(__file__).resolve().parents[1]
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".json": "application/json"}
SAFE = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache",
}


def coins(pico: int) -> str:
    return format((Decimal(pico) / PICO).normalize(), "f")


class Site:
    def __init__(self, atlas, steps, cases, chain, price: int):
        self.atlas, self.steps, self.cases, self.chain, self.price = atlas, steps, cases, chain, price
        self.issued: list[float] = []
        self.surveys: dict[str, dict] = {}
        self.lock = threading.Lock()

    def readers(self, slug: str) -> dict:
        with self.lock:
            if slug not in self.surveys:
                self.surveys[slug] = survey(self.steps.weeks(slug), self.atlas.thousandths(slug))
            return self.surveys[slug]

    def step(self, slug: str, place: int, word: str, address: str) -> dict:
        self.steps.add(slug, place, word, address, datetime.date.today())
        with self.lock:
            self.surveys.pop(slug, None)
        return self.readers(slug)

    def may_issue(self) -> bool:
        """At most 30 new cases a minute, so that nobody fills the wallet with empty addresses."""
        with self.lock:
            now = time.monotonic()
            self.issued = [then for then in self.issued if now - then < 60]
            if len(self.issued) >= 30:
                return False
            self.issued.append(now)
            return True


class Handler(BaseHTTPRequestHandler):
    site: Site
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "maps", ""
    timeout = 60

    def log_message(self, *_):
        pass

    def do_GET(self):
        self._answer(self._get)

    def do_POST(self):
        self._answer(self._post)

    def _answer(self, work):
        try:
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self._json(421, {"error": "These maps answer on 127.0.0.1 only."})
            work()
        except MoneroError as error:
            print(f"Monero: {error}", flush=True)
            self._json(503, {"error": "The desk cannot look at the coins right now. Try again in a minute; nothing is lost."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    def _get(self):
        site, url = self.site, urlsplit(self.path)
        path, asked = url.path, {key: values[0] for key, values in parse_qs(url.query).items()}
        if path == "/library/check.json":
            return self._send(200, "application/json", (HERE / "library/check.json").read_bytes())
        if path == "/library/wall.json":
            return self._send(200, "application/json", site.atlas.wall)
        if found := re.fullmatch(r"/library/(maps|text)/([a-z-]+)\.json", path):
            if found[2] not in site.atlas.maps:
                return self._json(404, {"error": "There is no map of this book here."})
            if found[1] == "maps":
                return self._send(200, "application/json", (HERE / path[1:]).read_bytes())
            return self._send(200, "application/json", (HERE / f"library/text/{found[2]}.json.gz").read_bytes(), packed=True)
        if found := re.fullmatch(r"/api/readers/([a-z-]+)", path):
            if found[1] not in site.atlas.maps:
                return self._json(404, {"error": "There is no map of this book here."})
            return self._json(200, site.readers(found[1]))
        if found := re.fullmatch(r"/api/play/([a-z-]+)", path):
            if found[1] not in site.atlas.maps:
                return self._json(404, {"error": "There is no map of this book here."})
            weeks, flood = asked.get("weeks", "0"), asked.get("flood", "0")
            if not (re.fullmatch(r"\d{1,2}", weeks) and re.fullmatch(r"\d{1,4}", flood)):
                return self._json(400, {"error": "Weeks go from 0 to 99, false votes from 0 to 9999."})
            return self._json(200, play(found[1], site.atlas.thousandths(found[1]), int(weeks), int(flood)))
        if path == "/firmground.koplugin.zip":
            signs = [site.atlas.signs(slug, site.readers(slug)) for slug in site.atlas.order]
            address = f"http://{self.headers.get('Host')}"
            return self._send(200, "application/zip", site.atlas.addon(signs, address), name="firmground.koplugin.zip")
        if path == "/api/signs":
            return self._json(200, {"books": [site.atlas.signs(slug, site.readers(slug)) for slug in site.atlas.order]})
        if path == "/api/desk":
            return self._json(200, {"price": coins(site.price)})
        if path == "/api/case":
            case = site.cases.look(self.headers.get("X-Case", ""))
            return self._json(200, self._case(case, True)) if case else self._unknown()
        name = "index.html" if path == "/" else path[1:]
        if re.fullmatch(r"[\w-]+\.(html|js|css|svg)", name) and (HERE / "web" / name).is_file():
            return self._send(200, TYPES[Path(name).suffix], (HERE / "web" / name).read_bytes())
        self._json(404, {"error": "There is nothing at this address."})

    def _post(self):
        site = self.site
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > 2000:
            self.close_connection = True
            return self._json(413, {"error": "This is too long."})
        try:
            asked = json.loads(self.rfile.read(int(length)) or "{}")
        except ValueError:
            asked = None
        # A page of another site cannot send this type without asking first, and is then refused.
        if not isinstance(asked, dict) or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._json(400, {"error": "This request cannot be read."})
        if self.path == "/api/step":
            book, place, word = asked.get("book"), asked.get("place"), asked.get("word")
            if book not in site.atlas.maps or type(place) is not int or not isinstance(word, str) or len(asked) != 3:
                return self._json(400, {"error": "A step is a book, a place from 0 to 1000 and one word."})
            try:
                return self._json(200, site.step(book, place, word, self.client_address[0]))
            except ValueError as error:
                return self._json(400, {"error": str(error)})
            except TooMany:
                return self._json(429, {"error": "Enough steps for this book came from your network today. This keeps a crowd from bending the map. Try again tomorrow."})
        if self.path == "/api/case":
            if not site.may_issue():
                return self._json(429, {"error": "Too many new map cases at once. Try again in a minute."})
            return self._json(200, {"code": site.cases.issue()})
        if self.path == "/api/case/open":
            try:
                case = site.cases.open(self.headers.get("X-Case", ""), str(asked.get("mark")))
            except Empty:
                return self._json(402, {"error": "There is no map left in this case. Put in what one more book costs; what is in it already counts."})
            except ValueError as error:
                return self._json(400, {"error": str(error)})
            return self._json(200, self._case(case)) if case else self._unknown()
        if self.path == "/api/practice-pay":
            case = site.cases.look(self.headers.get("X-Case", ""))
            books = asked.get("books")
            if not case:
                return self._unknown()
            if books not in (0.5, 1, 3):
                return self._json(400, {"error": "Pay for half a book, one or three."})
            site.chain.pay(case["address"], int(site.price * books))
            return self._json(200, {"sent": coins(int(site.price * books))})
        self._json(404, {"error": "There is nothing at this address."})

    def _case(self, case: dict, square: bool = False) -> dict:
        shown = {"address": case["address"], "opened": case["opened"], "left": case["left"],
                 **{name: coins(case[name]) for name in ("paid", "arriving", "held", "over")}}
        if square:
            picture = io.BytesIO()
            segno.make("monero:" + case["address"], error="m").save(picture, kind="svg", border=2, omitsize=True)
            shown["square"] = picture.getvalue().decode()
        return shown

    def _unknown(self):
        self._json(404, {"error": "This map case is not known here. Compare the code with your slip, letter by letter."})

    def _json(self, status: int, content: dict):
        self._send(status, "application/json", json.dumps(content).encode())

    def _send(self, status: int, kind: str, content: bytes, packed: bool = False, name: str = ""):
        if not packed and len(content) > 2000 and "gzip" in self.headers.get("Accept-Encoding", "") and kind != "application/zip":
            content, packed = gzip.compress(content, 5), True
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        if packed:
            self.send_header("Content-Encoding", "gzip")
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        for key, value in SAFE.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)


def serve(site: Site, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), type("Bound", (Handler,), {"site": site}))
    server.daemon_threads = True
    return server
