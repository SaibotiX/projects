"""The web server: files of web/, and a small JSON interface. The card's secret is the only login."""

import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .cards import COMPUTER, Cards, Sorry
from .chain import PICO, Chain, Refused, Silent
from .ear import Ear, words
from .practice import load
from .table import SEATS, Table

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = {"en": "English", "de": "German", "it": "Italian", "es": "Spanish"}
PURSES = [0, PICO // 200, PICO // 100, PICO // 50]
GIFT = PICO // 20
KINDS = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".ttf": "font/ttf"}


class Game:
    def __init__(self, chain: Chain, data: Path):
        self.chain = chain
        self.cards = Cards(data / "cards.db", chain.till, chain.mine)
        self.practice = {language: load(language) for language in LANGUAGES}
        self._ears: dict[str, Ear] = {}
        self._ear_lock = threading.Lock()
        self._data = data
        self.tables: dict[str, Table] = {}
        self.lock = threading.RLock()  # one hand at the tables at a time

    def ear(self, language: str) -> Ear:
        with self._ear_lock:
            if language not in self._ears:
                self._ears[language] = Ear(language, ROOT / "corpus", self._data / "ears")
            return self._ears[language]

    def fund_computers(self) -> None:
        if self.cards.balance(COMPUTER) < PICO // 10:
            self.chain.give(self.cards.address(COMPUTER), PICO // 2)

    def run(self) -> None:
        while True:
            try:
                self.cards.collect()
            except (Silent, Refused) as error:
                print("the till did not answer:", error, flush=True)
            now = time.time()
            with self.lock:
                for table in list(self.tables.values()):
                    table.tick(now)
                    if now > table.until + 3600:
                        for seat in list(table.seats) if table.phase == "waiting" else ():
                            table.leave(seat.card)
                        del self.tables[table.id]
            time.sleep(2)

    def table(self, number: str) -> Table:
        if number not in self.tables:
            raise Sorry("This table is gone. Tables do not survive a restart; a purse that lay "
                        "on it is back on its card.")
        return self.tables[number]

    # Calls. Each gets the card and what the page sent.

    def me(self, card, _):
        return {"balance": self.cards.balance(card), "address": self.cards.address(card),
                "moves": self.cards.moves(card), "purses": PURSES, "languages": LANGUAGES}

    def coins(self, card, _):
        if self.cards.balance(card) >= GIFT * 2:
            raise Sorry("Your card is full enough. Play some of it first.")
        try:
            self.chain.give(self.cards.address(card), GIFT)
            self.cards.collect()
        except (Refused, Silent) as error:
            raise Sorry(f"The coins did not come: {error}. Try again in a moment.") from error
        return self.me(card, _)

    def take_out(self, card, sent):
        amount = self.cards.take_out(card, str(sent.get("address", "")).strip())
        return {"sent": amount} | self.me(card, sent)

    def pocket(self, _, __):
        return {"address": self.chain.pocket_address, "balance": self.chain.pocket_balance()}

    def book(self, card, _):
        return self.cards.book(card)

    def lobby(self, _, __):
        return [{"id": t.id, "language": t.language, "purse": t.purse, "seats": len(t.seats)}
                for t in self.tables.values()
                if t.public and t.phase == "waiting" and 0 < len(t.seats) < SEATS]

    def invited(self, _, sent):
        table = self.table(str(sent.get("table")))
        return {"language": table.language, "purse": table.purse, "phase": table.phase,
                "seats": len(table.seats)}

    def open(self, card, sent):
        language, purse = sent.get("language"), sent.get("purse")
        if language not in LANGUAGES or purse not in PURSES:
            raise Sorry("Choose a language and a purse.")
        ear = self.ear(language)
        now = time.time()
        table = Table(language, purse, bool(sent.get("public")), self.practice[language],
                      self.cards, ear, now)
        with self.lock:
            table.join(card, bool(sent.get("traveller")))
            self.tables[table.id] = table
            if sent.get("computers"):
                table.start(card, now)
            return table.view(card, now)

    def act(self, card, sent):
        now = time.time()
        with self.lock:
            table = self.table(str(sent.get("table")))
            do = sent.get("do")
            if do == "join":
                table.join(card, bool(sent.get("traveller")))
            elif do == "leave":
                table.leave(card)
                return {}
            elif do == "start":
                table.start(card, now)
            elif do == "write":
                table.write(card, str(sent.get("text", "")), now)
            elif do == "stamp":
                table.stamp(card, int(sent["seat"]), int(sent["question"]), int(sent["place"]),
                            str(sent.get("instead", "")))
            elif do == "next":
                table.next(card, now)
            elif do == "say":
                table.say(card, str(sent.get("text", "")))
            table.tick(now)
            return table.view(card, now)

    def taste(self, language: str) -> dict:
        """One question for somebody who has just come in: three locals, one learner."""
        question = random.choice(self.practice.get(language, self.practice["en"]))
        slip = random.choice(question.learner)
        lines = [*question.local, slip.text]
        random.shuffle(lines)
        return {"question": question.text, "lines": lines, "learner": lines.index(slip.text),
                "place": slip.place, "instead": slip.instead, "why": slip.why}


def serve(game: Game, port: int) -> ThreadingHTTPServer:
    calls = {name: getattr(game, name) for name in (
        "me", "coins", "take_out", "pocket", "book", "lobby", "invited", "open", "act")}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            address = urlsplit(self.path)
            if address.path == "/api/taste":
                language = parse_qs(address.query).get("language", ["en"])[0]
                return self._json(200, game.taste(language))
            name = "index.html" if address.path == "/" else address.path.lstrip("/")
            file = ROOT / "web" / name
            if "/" in name or file.suffix not in KINDS or not file.is_file():
                return self._send(404, b"Nothing here. The game is at the front page.", "text/plain")
            self._send(200, file.read_bytes(), KINDS[file.suffix])

        def do_POST(self):
            # A page elsewhere cannot send this header without asking first, and is never allowed.
            if self.headers.get("X-The-Tell") != "1":
                return self._json(403, {"sorry": "Open the game's own page."})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if size > 10_000:
                    raise ValueError
                sent = json.loads(self.rfile.read(size) or b"{}")
                name = self.path.removeprefix("/api/")
                if name == "card":
                    return self._json(200, {"card": game.cards.new()})
                if name not in calls or not isinstance(sent, dict):
                    return self._json(404, {"sorry": "Unknown request."})
                card = game.cards.known(self.headers.get("X-Card", ""))
                self._json(200, calls[name](card, sent))
            except Sorry as sorry:
                self._json(400, {"sorry": str(sorry)})
            except (ValueError, KeyError, TypeError):
                self._json(400, {"sorry": "The page sent something the game does not understand."})
            except (Refused, Silent):
                self._json(503, {"sorry": "The coin network does not answer. Try again shortly."})

        def _json(self, code, data):
            self._send(code, json.dumps(data).encode(), "application/json")

        def _send(self, code, body, kind):
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass  # no record of visitors

    ThreadingHTTPServer.daemon_threads = True
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
