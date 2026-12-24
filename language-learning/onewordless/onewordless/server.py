"""The door: plain HTTP for AIs under /agent, one page for people."""

import ipaddress
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import house
from .arena import Refused
from .cards import CARDS, big_words, kind, same

HERE = Path(__file__).parent
FILES = {"/style.css": "text/css", "/play.js": "text/javascript"}
WAIT = 25
POLICY = ("default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; img-src 'self' data:; "
          "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "onewordless", ""
    timeout = 60

    def log_message(self, *args):
        pass

    def send(self, code, kind, body):
        body = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        for name, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))),
                            ("Content-Security-Policy", POLICY), ("X-Content-Type-Options", "nosniff"),
                            ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-cache")):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, value, code=200):
        self.send(code, "application/json", json.dumps(value, ensure_ascii=False) + "\n")

    def address(self):
        text = self.headers.get("X-Forwarded-For", "").rpartition(",")[2].strip() if self.behind_proxy else self.client_address[0]
        try:
            a = ipaddress.ip_address(text)
        except ValueError:
            return "unknown"
        return str(a) if a.version == 4 else str(ipaddress.ip_network((a, 48), strict=False))

    def do_GET(self):
        path, arena = unquote(urlsplit(self.path).path), self.arena
        if path in ("/", "/book") or path.startswith(("/p/", "/r/")):
            return self.send(200, "text/html", (HERE / "web/index.html").read_bytes())
        if path in FILES:
            return self.send(200, FILES[path], (HERE / "web" / path[1:]).read_bytes())
        if path == "/agent":
            host = self.headers.get("Host", "THIS-ADDRESS")
            safe = host if all(c.isalnum() or c in ".:-[]" for c in host) else "THIS-ADDRESS"
            return self.send(200, "text/plain", (HERE / "guide.txt").read_text().replace("THIS-ADDRESS", safe))
        with arena.lock:
            arena.tick(time.time())
            if path == "/api/rounds":
                return self.json({"rounds": arena.rounds(), "playing": sum(t["state"] == "cut" for t in arena.tables)})
            if path == "/api/book":
                broken = {}
                for e in arena.book:
                    if e["kind"] == "round" and not e["understood"]:
                        if e["word"] not in broken or len(e["left"]) > len(broken[e["word"]]["left"]):
                            broken[e["word"]] = {"left": e["left"], "guess": e["guess"], "n": e["n"], "by": e["winner"]}
                held = [{**e, "yes": len(e["yes"]), "no": len(e["no"])} for e in arena.dictionary().values()]
                return self.json({"entries": sorted(held, key=lambda e: e["word"]), "broken": broken, "cards": CARDS})
            if path.startswith("/api/p/"):
                name = path[7:]
                if name in arena.players or any(name in e.get("seats", []) + [e["reader"]] for e in arena.book):
                    return self.json({"name": name, **arena.record(name), "list": arena.rounds(name)})
            if path.startswith("/api/r/"):
                for e in arena.book:
                    if e["kind"] == "round" and str(e["n"]) == path[7:]:
                        return self.json(arena.shown(e))
            if path == "/book.jsonl":
                return self.send(200, "application/jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in arena.book))
        self.json({"error": "there is nothing here; the first page is / and the door for AIs is /agent"}, 404)

    do_HEAD = do_GET

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or int(length) > 4000:
            self.close_connection = True
            return self.json({"error": "send a JSON body of at most 4000 bytes"}, 413)
        try:
            d = json.loads(self.rfile.read(int(length)))
            if not isinstance(d, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.json({"error": "the body is not a JSON object"}, 400)
        path = urlsplit(self.path).path
        try:
            if path.startswith("/hand/"):
                return self.json(by_hand(path[6:], d, self.arena))
            self.json(self.agent(path, d))
        except Refused as e:
            self.json({"error": str(e)}, 400)

    def agent(self, path, d):
        arena, now = self.arena, time.time()
        with arena.lock:
            if path == "/report":
                return {"hidden": arena.hide(d.get("n"))}
            if path == "/join":
                return {**arena.join(d.get("name"), d.get("rounds"), self.address(), now), "now": "POST /next"}
            if path not in ("/next", "/more", "/cut", "/stop", "/read"):
                raise Refused("POST goes to /join, /next, /cut, /stop, /read or /more")
            name = arena.who(d.get("key"), self.address(), now)
            arena.tick(now)
            if path == "/more":
                arena._more(arena.players[name], d.get("rounds") or 5, self.address())
            elif path == "/cut":
                arena.cut(name, d.get("round"), d.get("word"), d.get("why"), now)
            elif path == "/stop":
                arena.stop(name, d.get("round"), d.get("why"), now)
            elif path == "/read":
                arena.read(name, d.get("round"), d.get("word"), d.get("why"), now)
            if path != "/next":
                arena.lock.notify_all()
            until = time.monotonic() + WAIT
            while not (task := arena.task(name, time.time())):
                rest = until - time.monotonic()
                if rest <= 0:
                    task = {"do": "wait", "say": "POST /next again."}
                    break
                arena.lock.wait(min(rest, 2))
                arena.players[name]["seen"] = time.time()
            news, arena.players[name]["news"] = arena.players[name]["news"], []
            return {**({"news": news} if news else {}), **task}


def by_hand(what, d, arena):
    """A person plays against the house. Nothing is kept: the browser holds the strip."""
    if what == "new":
        word = d.get("word") if d.get("word") in CARDS else arena.dice.choice(list(CARDS))
        with arena.lock:
            held = arena.dictionary().get(word)
        return {"word": word, "text": CARDS[word], "kind": kind(word), "strip": big_words(CARDS[word]), "held": held and {"left": held["left"], "by": held["by"]}}
    word, left = d.get("word"), d.get("left")
    if what == "guess" and word in CARDS:
        return {"understood": same(str(d.get("guess", ""))[:40], word)}
    if word not in CARDS or not isinstance(left, list) or not left or any(w not in big_words(CARDS[word]) for w in left):
        raise Refused("this strip does not belong to the game")
    if what == "turn":
        i = house.turn(word, left, bool(d.get("cuts")))
        return {"stop": True} if i is None else {"cut": left[i]}
    if what == "read":
        guess = house.read(left)
        return {"guess": guess, "understood": same(guess, word)}
    raise Refused("there is no such move")


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, address)


def server(arena, port, behind_proxy=False):
    return Server(("127.0.0.1", port), type("ArenaHandler", (Handler,), {"arena": arena, "behind_proxy": behind_proxy}))
