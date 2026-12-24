"""The website people see. It plays the reader's phone, asks the listener what it guessed, and keeps nothing of what
was typed."""

import io
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import segno

from .case import STEP
from .library import simple
from .listener import Reading, weight
from .monero import MoneyError, UNIT
from .tickets import PAGES, PRICE, Trouble, coins

WEB = Path(__file__).resolve().parent.parent / "web"
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".py": "text/plain; charset=utf-8", ".mjs": "text/plain; charset=utf-8"}
PAGES_OF_SITE = {"/": "index", "/stranger": "stranger", "/machine": "machine", "/crowd": "crowd", "/flat": "flat",
                 "/ledger": "ledger", "/yours": "yours", "/about": "about"}
BODY, READERS, LONGEST, STEPS = 20_000, 200, 40, (0, 1024)


class Reader:
    """One visitor's search field: a phone that asks, and the post that listens to it."""

    def __init__(self, phone, listener):
        self.phone, self._listener = phone, listener
        self.reading, self.typed, self.used, self.lock = Reading(listener), "", time.monotonic(), threading.Lock()

    def type(self, text, step):
        """Sends what a search field sends: one question for every letter."""
        same = 0
        while same < min(len(text), len(self.typed)) and text[same] == self.typed[same]:
            same += 1
        stops = [text[:n] for n in range(same + 1, len(text) + 1)]
        if len(text) == same and same < len(self.typed):
            stops = [text]  # letters were taken away
        elif same == 0:
            self.reading = Reading(self._listener)
        elif same < len(self.typed):
            stops.insert(0, text[:same])
        found, letters = [], []
        for stop in stops:
            found, seen = self.phone.suggest(stop, step)
            up, down = weight(seen)
            letters.append({"up": up, "down": down})
            if not step:
                self.reading.hear(seen)
        self.typed = text
        return {"suggestions": found, "letters": letters, "post": self.reading.guess() if not step else None}


class Site:
    def __init__(self, port, address, shelf, talks, listener, phone, cases, tickets, checks):
        self.shelf, self.talks, self.listener, self._phone = shelf, talks, listener, phone
        self.cases, self.tickets, self.checks = cases, tickets, checks
        self.money, self.chain, self.paid = "closed", None, None
        self._readers, self._lock = {}, threading.Lock()
        self.server = ThreadingHTTPServer((address, port), type("Answer", (Answer,), {"site": self}))
        self.server.daemon_threads = True

    def reader(self, name):
        if not re.fullmatch(r"[\w-]{16,64}", str(name)):
            raise Trouble("Load the page again.")
        with self._lock:
            if name not in self._readers:
                if len(self._readers) >= READERS:
                    oldest = min(self._readers, key=lambda n: self._readers[n].used)
                    self._readers.pop(oldest).phone.hang_up()
                self._readers[name] = Reader(self._phone(), self.listener)
            reader = self._readers[name]
            reader.used = time.monotonic()
            return reader

    def hang_up_idle(self):
        with self._lock:
            for name in [n for n, r in self._readers.items() if time.monotonic() - r.used > 400]:
                self._readers.pop(name).phone.hang_up()

    def pay(self, address, amount):
        """Pays from the practice purse and keeps what the ledger shows of it."""
        self.paid = self.chain.outside(self.chain.pay(address, amount))

    def open_page(self, asked):
        slug, step = asked.get("page"), asked.get("step")
        if slug not in self.shelf.topics or step not in STEPS:
            raise LookupError("The library has no such page.")
        reader = self.reader(asked.get("who"))
        with reader.lock:
            text, seen = reader.phone.topic(slug, step)
        known = self.listener.pages(self.shelf.topics, step)
        fits = [s for s, heavy in known.items() if heavy == weight(seen)]
        return {"html": text, "up": weight(seen)[0], "down": weight(seen)[1], "fits": [self.shelf.topics[s]["title"] for s in fits[:12]],
                "many": len(fits), "of": len(known)}


class Answer(BaseHTTPRequestHandler):
    site, protocol_version, server_version, sys_version = None, "HTTP/1.1", "Unopened", ""
    timeout = 70

    def log_message(self, *_):
        pass  # no visitors are written down

    def _send(self, body, kind="application/json; charset=utf-8", status=200, keep=False):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        for name, value in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "max-age=86400" if keep else "no-store",
                            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                                       "font-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
                            "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}.items():
            self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(body)

    def _guard(self, work):
        try:
            work()
        except Trouble as trouble:
            self._send({"trouble": str(trouble)}, status=400)
        except LookupError as missing:
            self._send({"trouble": str(missing.args[0]) if missing.args else "There is no such page."}, status=404)
        except MoneyError as error:
            self._send({"trouble": f"The practice money says: {error}"}, status=400)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    def do_GET(self):
        self._guard(self._get)

    def do_POST(self):
        self._guard(self._post)

    def _file(self, name, keep=False):
        path = WEB / name
        if not re.fullmatch(r"[\w-]+\.\w+", name) or not path.is_file():
            raise LookupError("There is no such page.")
        self._send(path.read_bytes(), KINDS.get(path.suffix, "application/octet-stream"), keep=keep)

    def _get(self):
        site, path = self.site, urlsplit(self.path).path
        if path in PAGES_OF_SITE or re.fullmatch(r"/yours/[\w-]{16}", path):
            return self._file(PAGES_OF_SITE.get(path, "yours") + ".html")
        if path.startswith("/web/"):
            return self._file(path[5:], keep=path.endswith(".woff2"))
        if path == "/api/notebook":
            return self._send({"step": STEP, "pages": site.cases.notebook()})
        if found := re.fullmatch(r"/api/evening/(\d{1,7})", path):
            return self._send({"letters": site.cases.evening(int(found[1]))["letters"]})
        if found := re.fullmatch(r"/api/talk/(\d)(/filled)?", path):
            return self._talk(int(found[1]), bool(found[2]))
        if path == "/api/ledger":
            return self._send({"money": site.money, "paid": site.paid})
        if found := re.fullmatch(r"/api/check/([\w-]{16})", path):
            check = dict(site.checks.find(found[1]))
            return self._send({**check, "ticket": bool(check["ticket"]), "practice": check["root"] == site.checks.practice})
        if path == "/api/till":
            return self._send({"money": site.money, "practice": site.checks.practice, "price": coins(PRICE), "pages": PAGES})
        if found := re.fullmatch(r"/api/qr/([1-9A-HJ-NP-Za-km-z]{90,110})\.svg", path):
            out = io.BytesIO()
            segno.make(f"monero:{found[1]}?tx_amount={coins(PRICE)}", error="m").save(out, kind="svg", scale=4, border=3, dark="#16265c", light="#ffffff")
            return self._send(out.getvalue(), KINDS[".svg"])
        raise LookupError("There is no such page.")

    def _talk(self, number, filled):
        if number >= len(self.site.talks["talks"]):
            raise LookupError("There is no such conversation.")
        _, seen = self.site.reader("the-machine-table").phone.get(f"/machine/{number}", 32 if filled else 0)
        talk, frame = self.site.talks["talks"][number], 23  # what TLS and the framing add to every piece
        self._send({"weights": seen["down"][1:-1], "sizes": [w - frame for w in seen["down"][1:-1]], "questions": talk["questions"],
                    "hint": talk["hint"], "phrases": self.site.talks["phrases"], "of": len(self.site.talks["talks"])})

    def _post(self):
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > BODY:
            self.close_connection = True
            raise Trouble("That is too much text.")
        body = self.rfile.read(int(size))
        origin = self.headers.get("Origin")
        if self.headers.get("Content-Type") != "application/json" or (origin and urlsplit(origin).netloc != self.headers.get("Host")):
            raise Trouble("Only the pages of this site can do that.")
        try:
            asked = json.loads(body)
        except ValueError:
            asked = None
        if not isinstance(asked, dict):
            raise Trouble("This could not be read. Load the page again.")
        self._send(self._do(urlsplit(self.path).path, asked))

    def _do(self, path, asked):
        site = self.site
        if path == "/api/type":
            if asked.get("step") not in STEPS:
                raise Trouble("Load the page again.")
            text = str(asked.get("text", ""))[:LONGEST]
            words = simple(text) + (" " if text.endswith(" ") and simple(text) else "")
            reader = site.reader(asked.get("who"))
            with reader.lock:
                return {**reader.type(words, asked["step"]), "typed": words}
        if path == "/api/open":
            return site.open_page(asked)
        if found := re.fullmatch(r"/api/evening/(\d{1,7})/open", path):
            walk = site.cases.evening(int(found[1]))["walk"]
            return {"walk": [[slug, site.shelf.topics[slug]["title"]] for slug in walk]}
        if (found := re.fullmatch(r"/api/talk/(\d)/open", path)) and int(found[1]) < len(site.talks["talks"]):
            talk = site.talks["talks"][int(found[1])]
            return {"answer": talk["answer"], "right": talk["right"]}
        if path == "/api/check":
            return {"id": site.checks.begin(asked.get("address", ""))}
        if found := re.fullmatch(r"/api/check/([\w-]{16})/(weigh|forget)", path):
            if found[2] == "forget":
                site.checks.forget(found[1])
            else:
                site.checks.weigh(found[1], str(asked.get("ticket", "")).strip())
            return {}
        if path == "/api/ticket":
            return {"code": site.tickets.issue()}
        code = str(asked.get("code", ""))
        if path == "/api/ticket/look":
            return {**site.tickets.look(code), "piconero": None}
        if path == "/api/ticket/return":
            to = str(asked.get("address", "")).strip()
            return {"sent": site.tickets.give_back(code, site.chain.home if asked.get("purse") and site.chain else to)}
        if path == "/api/ticket/practice":
            if site.money != "open":
                raise Trouble("The practice money is not ready yet. Try again in a moment.")
            site.pay(site.tickets.look(code)["address"], PRICE)
            return {}
        if path == "/api/ledger/pay":
            if site.money != "open":
                raise Trouble("The practice money is not ready yet. Try again in a moment.")
            amount = asked.get("amount")
            if not isinstance(amount, (int, float)) or not 0.001 <= amount <= 5:
                raise Trouble("Choose an amount between 0.001 and 5 practice coins.")
            site.pay(site.chain.home, round(amount * UNIT))
            return {"paid": site.paid}
        raise LookupError("There is no such page.")
