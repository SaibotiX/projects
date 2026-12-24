"""The desk's own website: its pages, and the small interface they use."""

import io
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import segno

from . import book, callers, margin, pages, takehome, till
from .till import MoneyError

WEB = Path(__file__).parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8"}
NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{1,28}[a-z0-9])")
RESERVED = {"desk", "www", "mail", "admin", "house", "root", "postmaster", "abuse"}
HELD_FREE = 48 * 3600  # seconds an unpaid house keeps its name
UNPAID_AT_MOST = 300


class Refused(Exception):
    def __init__(self, status, text):
        super().__init__(text)
        self.status = status


class Shop:
    """What the pages of the desk can ask for."""

    def __init__(self, store, desks, door, base, ports):
        self.store, self.desks, self.door = store, desks, door
        self.base, (self.port, self.visitors) = base, ports
        self.till = self.chain = None
        self.money = "off"  # off, opening, open, or what went wrong
        self.origin = f"http://desk.{base}:{self.port}"

    def is_open(self, desk):
        row = self.store.one("SELECT until FROM desk WHERE id=?", desk.id)
        return bool(row) and row["until"] > time.time()

    def address(self, desk):
        name = self.store.one("SELECT name FROM desk WHERE id=?", desk.id)["name"]
        return f"{name}.{self.base if desk.practice else 'house.' + self.base}:{self.visitors}"

    def state(self, desk):
        view = desk.view()
        view["money"] = self.money
        view["open"] = desk.practice or self.is_open(desk)
        if not desk.practice and self.till:
            view["till"] = self.till.view(desk)
        return view

    def welcome(self, desk):
        name = self.store.one("SELECT name FROM desk WHERE id=?", desk.id)["name"]
        return {"id": desk.id, "kind": desk.kind, "name": name, "visitor": "http://" + self.address(desk)}

    # what a visitor of the desk can do without a key

    def open_practice(self, _):
        desk, key = self.desks.make("practice", None)
        return {**self.welcome(desk), "key": key}

    def open_house(self, wish):
        if self.money == "off":
            raise Refused(409, "This desk was started without money, so houses cannot be opened.")
        name = str(wish.get("name", "")).strip().lower()
        if not NAME.fullmatch(name) or name in RESERVED or name.startswith(("practice", "xn--")):
            raise Refused(400, "A name has 3 to 30 characters: small letters a to z, digits, and hyphens inside.")
        with self.store.together():
            self._free_name(name)
            if self.store.one("SELECT COUNT(*) AS n FROM desk WHERE kind='house' AND until=0")["n"] >= UNPAID_AT_MOST:
                raise Refused(503, "Too many houses are waiting for their first payment. Try again tomorrow.")
            desk, key = self.desks.make("house", name)
        return {**self.welcome(desk), "key": key}

    def _free_name(self, name, but=None):
        """A name nobody ever paid for goes back after two days. The house stays, so a late payment still
        opens it, and its owner picks another name."""
        holder = self.store.one("SELECT id, made, place, until FROM desk WHERE name=?", name)
        if not holder or holder["id"] == but:
            return
        paid = self.store.one("SELECT tx FROM payment WHERE place=?", holder["place"])
        if paid or holder["until"] or time.time() - holder["made"] < HELD_FREE:
            raise Refused(409, "That name is taken. Try another one.")
        self.store.run("UPDATE desk SET name=? WHERE id=?", f"unnamed-{holder['id']}", holder["id"])

    def enter(self, wish):
        desk = self.desks.by_key(str(wish.get("key", "")))
        if not desk:
            raise Refused(404, "No desk has this key. Check it for a slip.")
        return self.welcome(desk)

    # what the holder of a key can do

    def do(self, desk, action, wish):
        acts = {"answer": self._answer, "hangup": lambda d, w: d.hang_up(w.get("id")), "keep": self._keep_again,
                "unkeep": lambda d, w: d.unkeep(str(w["target"])), "drop": lambda d, w: d.drop_question(str(w["target"])),
                "plain": self._plain, "takehome": self._take_home, "rename": self._rename, "leave": self._leave,
                "saw": self._saw, "invite": self._invite, "dismiss": lambda d, _: d.dismiss(),
                "fresh": lambda d, _: d.fresh() if d.practice else None, "paytoy": self._pay_toy, "code": self._code}
        if action not in acts:
            raise Refused(404, "This desk cannot do that.")
        try:
            return acts[action](desk, wish) or {"done": True}
        except LookupError as error:
            raise Refused(409, str(error.args[0])) from error
        except MoneyError as error:
            raise Refused(503, f"The till is stuck: {error}. Nothing was lost; try again in a minute.") from error

    @staticmethod
    def _answer(desk, wish):
        text = str(wish.get("text", ""))
        if not text:
            raise Refused(400, "The sheet is empty. Type a reply first.")
        plain = wish.get("plain")
        return {"reached": desk.answer(wish.get("id"), str(wish.get("target") or "/"), text, bool(wish.get("more")),
                                       bool(wish.get("count")), bool(wish.get("keep")), plain if isinstance(plain, dict) else None)}

    @staticmethod
    def _keep_again(desk, wish):
        """Keeps a reply that was already sent."""
        letter = next((e for e in desk.history if e.id == wish.get("id")), None)
        if not letter or not letter.pieces or letter.request.method != "GET":
            raise Refused(409, "Only a reply to a GET that has been sent can be kept.")
        desk.keep(letter.request.target, letter.sent)

    @staticmethod
    def _plain(desk, wish):
        return {"text": pages.from_plain(str(wish.get("title", "")), str(wish.get("text", "")), ask=not desk.practice)}

    @staticmethod
    def _take_home(desk, _):
        kept = desk.pages()
        if not kept:
            raise Refused(409, "Nothing is kept yet. Tick 'Keep this answer' when you send one.")
        return {"file": takehome.server(kept)}

    def _rename(self, desk, wish):
        name = str(wish.get("name", "")).strip().lower()
        if desk.practice or not NAME.fullmatch(name) or name in RESERVED or name.startswith(("practice", "xn--")):
            raise Refused(400, "A name has 3 to 30 characters: small letters a to z, digits, and hyphens inside.")
        with self.store.together():
            self._free_name(name, but=desk.id)
            self.store.run("UPDATE desk SET name=? WHERE id=?", name, desk.id)
        return self.welcome(desk)

    def _leave(self, desk, wish):
        if desk.practice or not self.till:
            raise Refused(409, "There is nothing to pay back here.")
        address = str(wish.get("address", "")).strip()
        if wish.get("toy") and self.chain:
            address = self.chain.purse_address()
        return {"amount": till.coins(self.till.leave(desk, address))}

    @staticmethod
    def _saw(desk, wish):
        deed = wish.get("deed")
        if deed not in book.delivered(desk.history):
            raise Refused(409, "The reply for this one has not gone to your browser yet.")
        desk.tick(deed)

    def _invite(self, desk, wish):
        guest = wish.get("guest")
        if desk.practice and guest in callers.GUESTS:
            callers.invite(self.door, desk, guest, self.address(desk))
        elif not desk.practice and guest == "cottage" and self.is_open(desk):
            answered = {p["target"].lower() for p in desk.pages()}
            open_ones = [t for t in callers.COTTAGE if t.lower() not in answered]
            target = (open_ones or callers.COTTAGE)[int(time.time()) % len(open_ones or callers.COTTAGE)]
            callers.invite(self.door, desk, guest, self.address(desk), target)
        else:
            raise Refused(409, "That guest cannot come to this desk.")

    def _pay_toy(self, desk, wish):
        if not self.chain or not self.till or desk.practice:
            raise Refused(409, "Worthless coins exist only while this runs on its private chain.")
        address = self.till.view(desk)["address"]
        if not address:
            raise Refused(409, "The till is still writing out your address. Try again in a few seconds.")
        try:
            days = float(wish.get("days", 30))
        except (TypeError, ValueError):
            days = 0
        if not 0.01 <= days <= 1000:
            raise Refused(400, "Choose between 0.01 and 1000 days.")
        self.chain.pay(address, int(days * till.PRICE))

    def _code(self, desk, wish):
        """The payment address as a picture for a telephone's wallet."""
        address = self.till and self.till.view(desk)["address"]
        if not address:
            raise Refused(409, "There is no address yet.")
        picture = io.BytesIO()
        segno.make(f"monero:{address}", error="m").save(picture, kind="svg", scale=4, border=3, dark="#1b2430", light="#ffffff",
                                                        xmldecl=False)
        return {"svg": picture.getvalue().decode()}

    def book(self, _=None):
        return {**book.for_reading(), "margin": margin.for_reading(), "price": till.coins(till.PRICE), "money": self.money,
                "toy": True, "guests": {key: {"name": g[0], "wish": g[1], "program": g[2]} for key, g in callers.GUESTS.items()},
                "ending": f".house.{self.base}:{self.visitors}"}


def serve(shop):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version, sys_version = "byhand", ""
        timeout = 60

        def log_message(self, *_):
            pass  # no record of who visited

        def _head(self, status, kind, length=None, *more):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            if length is not None:
                self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                             f"font-src 'self'; img-src data:; connect-src 'self'; frame-src http://*.{shop.base}:{shop.visitors}; "
                             "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            for name, value in more:
                self.send_header(name, value)
            self.end_headers()

        def _json(self, status, value):
            data = json.dumps(value).encode()
            self._head(status, "application/json", len(data))
            self.wfile.write(data)

        def _desk(self):
            number, _, key = self.headers.get("Authorization", "").removeprefix("Bearer ").partition(".")
            desk = shop.desks.enter(number, key)
            if not desk:
                raise Refused(401, "This desk does not know your key.")
            return desk

        def do_GET(self):
            path = self.path.split("?")[0]
            host = self.headers.get("Host", "")
            if host != f"desk.{shop.base}:{shop.port}":
                self._head(302 if host in (f"127.0.0.1:{shop.port}", f"localhost:{shop.port}") else 421, "text/plain", 0,
                           ("Location", shop.origin + "/"))
                return
            try:
                if path == "/api/book":
                    self._json(200, shop.book())
                elif path == "/api/watch":
                    self._watch(self._desk())
                else:
                    self._file({"/": "desk.html", "/house": "desk.html", "/about": "about.html"}.get(path, path.lstrip("/")))
            except Refused as error:
                self._json(error.status, {"error": str(error)})
            except OSError:
                self.close_connection = True

        do_HEAD = do_GET

        def _file(self, name):
            file = WEB / name
            if "/" in name or file.suffix not in TYPES or not file.is_file():
                raise Refused(404, "There is no such page at the desk.")
            data = file.read_bytes()
            self._head(200, TYPES[file.suffix], len(data))
            if self.command != "HEAD":
                self.wfile.write(data)

        def _watch(self, desk):
            """One line of JSON whenever something changes on the desk, and an empty one every ten seconds."""
            self.close_connection = True
            self._head(200, "application/x-ndjson", None, ("Connection", "close"))
            peer, seen = self.client_address[0], -1
            desk.watchers.append(peer)
            try:
                while True:
                    with desk.changed:
                        desk.changed.wait_for(lambda: desk.version != seen, 10)
                        news, seen = desk.version != seen, desk.version
                    self.wfile.write(json.dumps(shop.state(desk)).encode() + b"\n" if news else b"\n")
                    self.wfile.flush()
                    time.sleep(0.05)
            finally:
                desk.watchers.remove(peer)

        def do_POST(self):
            try:
                if self.headers.get("Host") != f"desk.{shop.base}:{shop.port}" or self.headers.get("Origin") != shop.origin:
                    self.close_connection = True
                    raise Refused(403, "This can only be asked from the desk itself.")
                length = self.headers.get("Content-Length", "")
                if not length.isdigit() or int(length) > 300_000:
                    self.close_connection = True
                    raise Refused(413, "That is too much for one sheet. Keep it under 300,000 characters.")
                try:
                    wish = json.loads(self.rfile.read(int(length)) or b"{}")
                except ValueError as error:
                    raise Refused(400, "The desk could not read that.") from error
                if not isinstance(wish, dict):
                    raise Refused(400, "The desk could not read that.")
                free = {"/api/practice": shop.open_practice, "/api/house": shop.open_house, "/api/enter": shop.enter}
                if self.path in free:
                    self._json(200, free[self.path](wish))
                elif self.path.startswith("/api/do/"):
                    self._json(200, shop.do(self._desk(), self.path.removeprefix("/api/do/"), wish))
                else:
                    raise Refused(404, "This desk cannot do that.")
            except Refused as error:
                self._json(error.status, {"error": str(error)})
            except OSError:
                self.close_connection = True

    server = ThreadingHTTPServer(("127.0.0.1", shop.port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
