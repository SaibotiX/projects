"""Two doors on 127.0.0.1: the giver's desk, and the reading room, which knows only reading links.

They are apart so that a home server can pass on the reading room alone.
"""

import io
import json
import re
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import segno

from .books import BadBook, library
from .chain import CoinTrouble, to_xmr
from .shelf import NotFound, Shelf

STATIC = Path(__file__).resolve().parent / "static"
KINDS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".ttf": "font/ttf", ".png": "image/png"}
MOST = 25_000_000


class _Door(BaseHTTPRequestHandler):
    shelf: Shelf
    protocol_version = "HTTP/1.1"
    home = ""

    def log_message(self, *_: object) -> None:
        pass

    def do_GET(self) -> None:
        self._answer("GET")

    def do_POST(self) -> None:
        self._answer("POST")

    def _answer(self, method: str) -> None:
        self.path_only, _, query = self.path.partition("?")
        self.query = {k: v[0] for k, v in parse_qs(query).items()}
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MOST:
                self.close_connection = True
                raise BadBook("That file is too large. 25 MB is the limit.")
            self.body = self.rfile.read(length)
            if not self.allowed():
                return self._send(403, "text/plain; charset=utf-8", b"Not from here.")
            for verb, pattern, act in self.routes:
                match = re.fullmatch(pattern, self.path_only)
                if verb == method and match:
                    return act(self, *map(unquote, match.groups()))
            raise NotFound("There is nothing at this address.")
        except NotFound as error:
            self._problem(404, error)
        except (BadBook, CoinTrouble) as error:
            self._problem(400, error)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            traceback.print_exc()
            self._problem(400, f"Hollowbook did not understand that ({type(error).__name__}).")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self._problem(500, "Something went wrong inside Hollowbook. The terminal says more. "
                               "Try once more; coins are never lost by trying again.")

    def _problem(self, code: int, error: object) -> None:
        self._send(code, "application/json", json.dumps({"problem": str(error)}).encode())

    def _send(self, code: int, kind: str, body: bytes, **headers: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; frame-ancestors 'none'")
        for name, value in ({"Cache_Control": "no-store"} | headers).items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def json(self, content: object) -> None:
        self._send(200, "application/json", json.dumps(content, ensure_ascii=False).encode())

    def asked(self) -> dict:
        found = json.loads(self.body or b"{}")
        if not isinstance(found, dict):
            raise ValueError("not an object")
        return found

    def picture(self, content: bytes) -> None:
        self._send(200, "image/jpeg", content, Cache_Control="max-age=3600")

    def static(self, name: str) -> None:
        path = STATIC / name
        if path.suffix not in KINDS or not path.is_file():
            raise NotFound("There is nothing at this address.")
        keep = "max-age=86400" if path.suffix == ".ttf" else "no-store"
        self._send(200, KINDS[path.suffix], path.read_bytes(), Cache_Control=keep)

    def allowed(self) -> bool:
        """A page from elsewhere may not make this browser act here."""
        origin = self.headers.get("Origin")
        return self.command == "GET" or not origin or (
            urlsplit(origin).netloc == self.headers.get("Host"))


class Desk(_Door):
    reading_url = ""

    def allowed(self) -> bool:
        # Also refuses names that a stranger's site points at this machine.
        host = (self.headers.get("Host") or "").rpartition(":")[0]
        return host in ("127.0.0.1", "localhost") and super().allowed()

    def start(self) -> None:
        shelf = self.shelf
        self.json({"practice": shelf.chain.practice, "reading": self.reading_url,
                   "library": [shelf.about(b) for b in library().values()], "gifts": shelf.all()})

    def purse(self) -> None:
        coins, settled = self.shelf.chain.balance("purse")
        address = self.shelf.chain.address("purse")
        self.json({"coins": to_xmr(coins), "settled": to_xmr(settled), "address": address})

    def bring(self) -> None:
        self.json(self.shelf.bring(self.body, self.query.get("title", ""),
                                   self.query.get("author", "")))

    def act(self, number: str, deed: str) -> None:
        asked, shelf = self.asked(), self.shelf
        n = asked.get("n", 0)
        if not isinstance(n, int) or not 0 <= n < 24:
            raise BadBook("There are 24 words to choose from.")
        deeds = {"shuffle": lambda: shelf.shuffle(number), "swap": lambda: shelf.swap(number, n),
                 "riddle": lambda: shelf.riddle(number, n, asked["text"]),
                 "bind": lambda: shelf.bind(number), "look": lambda: shelf.look(number),
                 "fill": lambda: shelf.fill(number, asked.get("amount")),
                 "back": lambda: shelf.take_back(number),
                 "remove": lambda: shelf.remove(number) or {}}
        self.json(deeds[deed]())

    def epub(self, number: str) -> None:
        title, content = self.shelf.epub(number)
        self._send(200, "application/epub+zip", content,
                   Content_Disposition=f"attachment; filename*=UTF-8''{quote(title)}.epub")

    def code(self) -> None:
        text = self.query.get("text", "")[:400]
        out = io.BytesIO()
        segno.make(text, error="m").save(out, kind="svg", scale=4, border=2, dark="#1c2430",
                                         light="#fff")
        self._send(200, "image/svg+xml", out.getvalue())

    routes = [
        ("GET", r"/", lambda s: s.static("desk.html")),
        ("GET", r"/static/([\w.-]+)", _Door.static),
        ("GET", r"/api/start", start),
        ("GET", r"/api/purse", purse),
        ("GET", r"/api/words/(\w[\w-]*)", lambda s, b: s.json(s.shelf.carriers(b))),
        ("POST", r"/api/bring", bring),
        ("POST", r"/api/draft", lambda s: s.json(s.shelf.draft(s.asked()))),
        ("GET", r"/api/gift/(\w+)", lambda s, g: s.json(s.shelf.view(s.shelf.gift(g)))),
        ("POST", r"/api/gift/(\w+)/(shuffle|swap|riddle|bind|look|fill|back|remove)", act),
        ("GET", r"/cover/book/(\w[\w-]*)\.jpg", lambda s, b: s.picture(s.shelf.cover(b))),
        ("GET", r"/cover/gift/(\w+)\.jpg",
         lambda s, g: s.picture(s.shelf.cover(s.shelf.gift(g)["slug"], s.shelf.gift(g)))),
        ("GET", r"/gift/(\w+)/book\.epub", epub),
        ("GET", r"/gift/(\w+)/print",
         lambda s, g: s._send(200, KINDS[".html"], s.shelf.printed(g).encode())),
        ("GET", r"/code\.svg", code),
    ]


class ReadingRoom(_Door):
    def cover(self, token: str) -> None:
        gift = self.shelf.by_token(token)
        self.picture(self.shelf.cover(gift["slug"], gift))

    def hint(self, token: str) -> None:
        self.json(self.shelf.hint(token, self.asked().get("have", [])))

    def open(self, token: str) -> None:
        asked = self.asked()
        self.json(self.shelf.open(token, asked["words"], asked.get("answer", "")))

    def claim(self, token: str) -> None:
        asked = self.asked()
        self.json(self.shelf.claim(token, asked["words"], asked.get("answer", ""),
                                   asked["address"]))

    routes = [
        ("GET", r"/r/[\w-]+", lambda s: s.static("read.html")),
        ("GET", r"/static/([\w.-]+)", _Door.static),
        ("GET", r"/api/r/([\w-]+)", lambda s, t: s.json(s.shelf.reading(t))),
        ("GET", r"/api/r/([\w-]+)/chapter/(\d{1,5})",
         lambda s, t, n: s.json({"html": s.shelf.chapter(t, int(n))})),
        ("GET", r"/api/r/([\w-]+)/cover\.jpg", cover),
        ("POST", r"/api/r/([\w-]+)/check",
         lambda s, t: s.json({"n": s.shelf.check(t, s.asked().get("word", ""))})),
        ("POST", r"/api/r/([\w-]+)/hint", hint),
        ("POST", r"/api/r/([\w-]+)/open", open),
        ("POST", r"/api/r/([\w-]+)/claim", claim),
    ]


def serve(shelf: Shelf, port: int, reading_url: str) -> list[ThreadingHTTPServer]:
    """Opens both doors; the reading room is on the next port."""
    doors = []
    try:
        for door, at in ((Desk, port), (ReadingRoom, port + 1)):
            handler = type(door.__name__, (door,), {"shelf": shelf, "reading_url": reading_url})
            doors.append(ThreadingHTTPServer(("127.0.0.1", at), handler))
    except OSError:
        for door in doors:
            door.server_close()
        raise
    for door in doors:
        door.daemon_threads = True
        threading.Thread(target=door.serve_forever, daemon=True).start()
    return doors
