"""The page of the flat: the plan, the chat, the rules and the address book, for everybody at home alike."""

import io
import ipaddress
import json
import secrets
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .book import NoBook
from .clock import day, oclock, weekday

WEB = Path(__file__).resolve().parent.parent / "web"
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"), "/help": ("help.html", "text/html; charset=utf-8"),
         "/help.js": ("help.js", "text/javascript; charset=utf-8")}
SAFE = {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}
KINDS = ("television", "speaker", "robot", "fridge", "camera", "lamp", "thing", "stranger")
ROOMS = ("Living room", "Bedroom", "Hall", "Kitchen", "Child’s room")


class Sorry(Exception):
    """The request cannot be done; the text says why, for the person."""


class Page:
    def __init__(self, address, house, talk, seller, flat=None, pay=None, home=None):
        """'flat' is the practice flat, 'pay' pays from the practice purse; both are None in a real home, which has 'home':
        what the page may say about how the door is set up. There, other computers must show the house code once."""
        self.house, self.talk, self.seller, self.flat, self.pay, self.home = house, talk, seller, flat, pay, home
        self.money = "none"
        self.hosts = {f"{h}:{address[1]}" for h in (address[0], "localhost", "127.0.0.1")}
        if home and "code" not in house.facts:
            house.facts["code"] = "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(8))
        self._tries = {}
        self.server = ThreadingHTTPServer(address, _handler(self))
        self.server.daemon_threads = True

    # What the page shows

    def state(self, after):
        house = self.house
        with house.lock:
            if self.flat and not self.flat.passing:
                self.flat.clock.run()  # time in the practice flat begins when somebody looks
            if not self.flat:
                self._welcome_back()
            house.changed.wait_for(lambda: house.version != after, timeout=20)
        time.sleep(0.12)  # several things often happen together
        with house.lock:
            now, clock = house.clock.now(), house.clock
            return {"version": house.version, "clock": oclock(clock, now), "day": weekday(clock, now), "hour": clock.parts(now).tm_hour,
                    "things": [self._thing(t, now) for t in house.things.values()],
                    "rules": [{k: r[k] for k in ("id", "thing", "party", "text", "tries")} for r in house.rules],
                    "lines": [self._line(n) for n in house.lines[-200:]], "hunt": self._hunt(now), "listening": now < house.facts.get("listen_until", 0),
                    "practice": self.flat and {"passing": self.flat.passing, "through_door": house.facts["through_door"], "off": self.flat.off},
                    "home": self.home, "book": {"whole": self.talk.book.whole, "made": self.talk.book.made, "size": self.talk.book.size}}

    def _welcome_back(self):
        """After six hours without anybody looking, one line sums up what nobody needs to know."""
        facts, now = self.house.facts, time.time()
        if self.house.lines and now - facts.get("looked", now) > 6 * 3600:
            self.talk.digest(facts.get("letters", 0), facts.get("refused", 0), self.house.count > facts.get("lines", 0))
        facts |= {"looked": now, "letters": self.house.letters, "refused": self.house.refused, "lines": self.house.count}

    def _line(self, line):
        clock, thing = self.house.clock, self.house.things.get(line["who"])
        return line | {"time": oclock(clock, line["at"]), "day": day(clock, line["at"]), "weekday": weekday(clock, line["at"]),
                       "name": line.get("stranger") or (thing["name"] if thing else None), "asks": [{k: a[k] for k in ("say", "open") if k in a} for a in line["asks"]]}

    def _thing(self, thing, now):
        contacts = []
        for c in sorted(self.house.of(thing["id"]), key=lambda c: -c["last"]):
            rule = next((r for r in self.house.rules if r["thing"] == thing["id"] and r["party"] in ("*", c["party"]["id"])), None)
            contacts.append({"party": c["party"]["id"], "name": c["party"]["name"], "kind": c["party"]["kind"], "n": c["n"], "refused": c["refused"],
                             "up": c["up"], "first": f"{weekday(self.house.clock, c['first'])} {oclock(self.house.clock, c['first'])}",
                             "last": f"{weekday(self.house.clock, c['last'])} {oclock(self.house.clock, c['last'])}", "rule": rule and rule["id"],
                             "busy": now - max(c["last"], c.get("tried", 0)) < 4, "alarm": c.get("unusual") == day(self.house.clock, now), "names": sorted(c["names"])})
        return {k: thing.get(k) for k in ("id", "name", "kind", "room", "person", "socket", "passes", "number")} | {"contacts": contacts}

    def _hunt(self, now):
        hunt = self.talk.hunt
        plug = hunt and hunt["plug"]
        return hunt and {"thing": hunt["thing"], "plug": plug and {"what": plug["what"], "silent": max(0, round(now - plug["at"])), "need": round(plug["need"])}}

    # What the page can do

    def act(self, path, asked):
        house, talk = self.house, self.talk
        if path == "/api/answer":
            if not talk.answer(asked["line"], asked["choice"]):
                raise Sorry("This has been answered already.")
        elif path == "/api/undo":
            talk.undo(asked["rule"])
        elif path == "/api/forbid":
            with house.lock:
                who = self._known(asked["thing"])
                if asked["party"] != "*" and f"{who} {asked['party']}" not in house.contacts:
                    raise Sorry("It does not write to them.")
                house.line("me", f"{house.things[who]['name']}: " + ("write to nobody any more." if asked["party"] == "*" else
                                                                    f"not to {house.contacts[who + ' ' + asked['party']]['party']['name']} any more."))
                talk.forbid(who, asked["party"])
        elif path == "/api/thing":
            self._change(asked)
        elif path == "/api/who":
            talk._do_whoareyou({"thing": self._known(asked["thing"])})
        elif path == "/api/pull":
            if self.flat:
                self.flat.pull(self._known(asked["thing"]))
            elif not str(asked["what"]).strip():
                raise Sorry("Write what you unplugged, for example: bedside lamp.")
            else:
                talk.pull(str(asked["what"]).strip()[:40])
        elif path == "/api/giveup":
            talk.give_up()
        elif path == "/api/practice" and self.flat:
            {"night": self.flat.pass_time, "week": self.flat.pass_time}.get(asked["do"], self.flat.try_out)(asked["do"])
        elif path == "/api/sees" and self.flat:
            self.flat.through_door(bool(asked["letters"]))
        elif path.startswith("/api/book/"):
            return self._book(path[10:], asked)
        else:
            raise Sorry("There is nothing here.")
        return {}

    def _known(self, who):
        if who not in self.house.things:
            raise Sorry("This thing is not in the flat any more.")
        return who

    def _change(self, asked):
        with self.house.lock:
            thing = self.house.things[self._known(asked["id"])]
            name = str(asked.get("name", thing["name"])).strip()[:40]
            if not name:
                raise Sorry("A thing needs a name.")
            thing |= {"name": name, "kind": asked["kind"] if asked.get("kind") in KINDS else thing["kind"],
                      "room": asked["room"] if asked.get("room") in ROOMS else thing["room"], "introduced": True}
            if asked.get("person") and not thing["person"]:
                self.talk.person(thing["id"])
            elif asked.get("person") is False and thing["person"]:
                thing |= {"person": False, "kind": "thing"}
            self.house.touch()

    def _book(self, what, asked):
        facts, code = self.house.facts, str(asked.get("code") or self.house.facts.get("ticket") or "")
        book = self.talk.book
        if what == "search":
            return {"found": book.search(str(asked["words"])), "whole": book.whole}
        if what == "offer":
            return self.seller.ask("/offer") | {"practice": bool(self.pay), "ticket": facts.get("ticket"), "whole": book.whole, "made": book.made,
                                               "size": book.size, "sources": book.sources(), "sent": self.seller.sent, "money": self.money}
        if what == "ticket":
            made = self.seller.ask("/ticket")
            facts["ticket"] = made["code"]
        elif what == "use":
            self.seller.ask("/look", code=code)
            facts["ticket"] = code
        elif what == "look":
            return self.seller.ask("/look", code=code) | {"code": code}
        elif what == "pay" and self.pay:
            self.pay(self.seller.ask("/look", code=code)["address"], int(asked["piconero"]))
        elif what == "fetch":
            self.seller.fetch(code, book)
            self.house.regroup()
        elif what == "return":
            return self.seller.ask("/return", code=code, address=str(asked["address"]).strip())
        else:
            raise Sorry("There is nothing here.")
        self.house.touch()
        self.house.save()
        return {}

    def may_enter(self, sender, cookie):
        return not self.home or ipaddress.ip_address(sender).is_loopback or secrets.compare_digest(cookie, self.house.facts["code"])

    def try_code(self, sender, code):
        """Five wrong codes from one address, then it waits an hour."""
        tries = [t for t in self._tries.get(sender, []) if time.time() - t < 3600]
        right = len(tries) < 5 and secrets.compare_digest(code.strip().upper().encode(), self.house.facts["code"].encode())
        self._tries[sender] = [] if right else tries + [time.time()]
        return right


def _qr(text):
    import segno
    out = io.BytesIO()
    segno.make(text, error="m").save(out, kind="svg", scale=4, border=2)
    return out.getvalue()


def _handler(page):
    class Handler(BaseHTTPRequestHandler):
        protocol_version, timeout = "HTTP/1.1", 60

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            if not self._welcome():
                return
            if url.path == "/api/state":
                after = query.get("after", "")
                self._json(200, page.state(int(after) if after.isdigit() else -1))
            elif url.path == "/qr.svg":
                self._send(200, _qr(query.get("text", "")[:300]), "image/svg+xml")
            elif url.path in FILES:
                name, kind = FILES[url.path]
                self._send(200, (WEB / name).read_bytes(), kind)
            else:
                self._json(404, {"error": "There is nothing here."})

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(size) if 0 <= size < 20000 else b""
            if urllib.parse.urlsplit(self.path).path == "/enter" and page.home and self.headers.get("Host") in page.hosts:
                code = dict(urllib.parse.parse_qsl(body.decode("latin-1"))).get("code", "")
                if page.try_code(self.client_address[0], code):
                    self.send_response(303)
                    self.send_header("Location", "/")
                    self.send_header("Set-Cookie", f"home={page.house.facts['code']}; HttpOnly; SameSite=Strict; Max-Age=31536000; Path=/")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                return self._enter("This is not the house code. Look at the screen or the log of the small computer.")
            if not self._welcome():
                return
            if self.headers.get("X-Housemates") != "1":  # another website cannot send this, so it cannot answer for you
                return self._json(403, {"error": "This did not come from the page of the flat."})
            try:
                asked = json.loads(body or b"{}")
                self._json(200, page.act(self.path, asked))
            except (Sorry, NoBook) as sorry:
                self._json(400, {"error": str(sorry)})
            except (ValueError, KeyError, TypeError):
                self._json(400, {"error": "This request could not be read. Load the page again."})

        def _welcome(self):
            if self.headers.get("Host") not in page.hosts:
                self._json(421, {"error": "This address does not belong to the flat."})
                return False
            cookie = next((c.split("=", 1)[1] for c in self.headers.get("Cookie", "").split("; ") if c.startswith("home=")), "")
            if page.may_enter(self.client_address[0], cookie) or self.path == "/style.css":
                return True
            self._enter("")
            return False

        def _enter(self, wrong):
            self._send(401, (WEB / "enter.html").read_text("utf-8").replace("{wrong}", wrong).encode(), "text/html; charset=utf-8")

        def _json(self, code, answer):
            self._send(code, json.dumps(answer, ensure_ascii=False).encode(), "application/json")

        def _send(self, code, data, kind):
            try:
                self.send_response(code)
                for name, value in (SAFE | {"Content-Type": kind, "Content-Length": str(len(data))}).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                self.close_connection = True  # the browser left

        def log_message(self, *arguments):
            pass

    return Handler


def own_names(address):
    """How people may write the address of the page on the home network."""
    return {address, socket.gethostname().lower(), socket.gethostname().lower() + ".local"}


def serve(page):
    threading.Thread(target=page.server.serve_forever, daemon=True).start()
