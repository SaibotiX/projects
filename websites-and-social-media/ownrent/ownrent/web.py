"""What a host answers over HTTP: the page for visitors, facts as JSON, questions of other hosts, and its own desk."""

import hmac
import json
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import page as pages
from .book import date
from .keys import signed
from .monero import MoneyError
from .page import NotAPage
from .purse import Refused

FILES = Path(__file__).parent / "web"
STRICT = ("default-src 'none'; img-src data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
          "connect-src http: https:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def door(facts, script=""):
    """The visitor's page: one file that holds all it needs, so it can be saved and used without any one host."""
    parts = {name: (FILES / name).read_text() for name in ("door.html", "door.css", "door.js")}
    known = json.dumps(facts).replace("<", "\\x3c")
    return (parts["door.html"].replace("/*STYLE*/", parts["door.css"]).replace("/*FACTS*/", f"const FACTS = {known};")
            .replace("/*SCRIPT*/", parts["door.js"] + script))


class View:
    """What a host tells anybody who asks."""

    def __init__(self, host):
        self.host, self.store = host, host.store

    def hosts(self):
        return [{k: c[k] for k in ("host", "name", "url", "promise", "contact", "rent")}
                for c in sorted(self.host.cards().values(), key=lambda c: c["name"])]

    def now(self):
        h = self.host
        return {"host": h.key.id, "name": h.set["name"], "day": h.today(), "date": date(h.today()).isoformat(),
                "done": h.done}

    def _state(self, row, book):
        if row["dropped"]:
            return "dropped"
        if row["forgot"]:
            return "forgotten"
        if not self.host.shown(row["id"]):
            return "unread"
        if not book.purse:
            return "waiting"
        if not self.host.sees(row["id"]):
            return "standby"
        if book.free() >= book.rent:
            return "awake"
        return "asleep" if book.gifts else "unborn"

    def list(self):
        out = []
        for row in self.store.all("select * from page order by day, id"):
            shown, book = self.host.shown(row["id"]), self.host.book(row["id"])
            state = self._state(row, book)
            if shown and state in ("awake", "asleep"):
                says = json.loads(self.host.body(row["id"], shown["hash"])["body"])
                out.append({"page": row["id"], "title": says["title"], "state": state, "days": book.days_left(),
                            "gifts": len(book.gifts), "since": row["asleep"] and date(row["asleep"]).isoformat()})
        return out

    def page(self, page):
        h, row = self.host, self.host.terms(page)
        if not row:
            raise LookupError("This host does not know that page.")
        book, terms, cards = h.book(page), row["terms"], h.cards()
        state, shown = self._state(row, book), h.shown(page)
        out = {"page": page, "state": state, "days": book.days_left(), "terms": row["terms_text"], **self.now(),
               "since": row["asleep"] and date(row["asleep"]).isoformat(), "reason": row["reason"],
               "coming": h.coming.get(page, 0), "share": book.share, "rent": book.rent,
               "totals": book.totals() if state != "standby" else None}
        if shown and state not in ("dropped", "forgotten"):
            # The text of a sleeping page is not handed out, except to a pen: see _to_a_pen.
            out["version"] = {"n": shown["n"], "hash": shown["hash"], "day": date(shown["day"]).isoformat()}
            out["unread"] = sum(v["n"] > shown["n"] and v["verdict"] == "wait" for v in h.versions(page))
            found = h.body(page, shown["hash"])
            if state == "awake":
                out["text"] = {k: found[k] for k in ("body", "pen", "sig")}
            else:
                out["title"] = json.loads(found["body"])["title"]
        if book.purse:
            says = book.purse.says
            out["purse"] = {**book.purse.wire(), "n": says["n"], "address": says["address"], "view": says["view"],
                            "keepers": says["keepers"]}
        left, takers = h.left(page), h.takers(page)
        haves = {}
        for have in self.store.notes(page, "have", since=h.today() - 14):
            haves.setdefault(have.says["host"], set()).add(have.says["day"])
        earned = {}
        for slip in book.slips:
            if slip.says["what"] == "rent":
                for t in slip.says["to"]:
                    earned[t["who"]] = earned.get(t["who"], 0) + t["amount"]
        out["hosts"] = [{"host": who, "name": cards[who]["name"], "url": cards[who]["url"], "contact": cards[who]["contact"],
                         "promise": cards[who]["promise"], "keeper": bool(book.purse) and who in book.purse.says["keepers"],
                         "read": who in takers, "left": left[who]["reason"] if who in left else None,
                         "proofs": [d in haves.get(who, ()) for d in range(h.today() - 13, h.today() + 1)],
                         "missing": book.missing(who) if book.purse and who in book.purse.says["keepers"] else 0, "earned": earned.get(who, 0)}
                        for who in terms["hosts"] if who in cards]
        out["book"] = self._lines(page, book, cards) if state != "standby" else []
        return out

    def _lines(self, page, book, cards):
        words = {n.says["pid"]: n.says["text"] for n in self.store.notes(page, "word")}
        hidden = {r["pid"] for r in self.store.all("select pid from reported where page=? and state='hidden'", page)}
        lines = [{"day": date(g["day"]).isoformat(), "what": "gift", "amount": g["amount"], "txid": g["txid"], "pid": g["pid"],
                  "word": "" if g["pid"] in hidden else words.get(g["pid"], ""), "order": 0} for g in book.gifts]
        for slip in book.slips:
            s = slip.says
            lines.append({"day": date(s["day"]).isoformat(), "what": s["what"], "txid": s["txid"], "fee": s["fee"],
                          "amount": sum(t["amount"] for t in s["to"]), "through": date(s["through"]).isoformat(), "order": 1,
                          "to": [{"name": cards[t["who"]]["name"] if t["who"] in cards else "", "amount": t["amount"],
                                  "days": t["days"]} for t in s["to"]]})
        return sorted(lines, key=lambda n: (n["day"], n.pop("order"), n["txid"]), reverse=True)

    def desk(self):
        h, out, words = self.host, [], {}
        for row in self.store.all("select * from page order by day desc, id"):
            page, book, shown = row["id"], h.book(row["id"]), h.shown(row["id"])
            wait = [v for v in h.versions(page) if v["verdict"] == "wait" and (not shown or v["n"] > shown["n"])]
            text = shown or (wait or [None])[0]
            earned = sum(t["amount"] for s in book.slips if s.says["what"] == "rent" for t in s.says["to"]
                         if t["who"] == h.key.id)
            words.update({(page, n.says["pid"]): n.says["text"] for n in self.store.notes(page, "word")})
            out.append({"page": page, "state": self._state(row, book), "days": book.days_left(), "earned": earned,
                        "title": json.loads(h.body(page, text["hash"])["body"])["title"] if text else None,
                        "keeper": bool(book.purse) and h.key.id in book.purse.says["keepers"], "reason": row["reason"],
                        "left": book.totals()["left"], "keys": len(h.purses.mine(page)),
                        "wait": [{"n": v["n"], "hash": v["hash"], "body": h.body(page, v["hash"])["body"]} for v in wait]})
        return {**self.now(), "pages": out, "card": h.cards()[h.key.id],
                "complaints": self.store.all("select * from complaint order by answer is not null, day desc"),
                "reported": [{**r, "text": words.get((r["page"], r["pid"]), "")}
                             for r in self.store.all("select * from reported order by state='open' desc")],
                "trouble": self.store.all("select * from trouble order by day desc limit 20")}


class Web(BaseHTTPRequestHandler):
    host = view = None
    protocol_version = "HTTP/1.1"
    timeout = 60

    def version_string(self):
        return "host"

    def log_message(self, *_):
        pass  # nobody writes down who visits

    def _send(self, status, data, kind="application/json"):
        data = data.encode() if isinstance(data, str) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if kind == "text/html":
            self.send_header("Content-Security-Policy", STRICT)
        elif not self.path.startswith("/desk/"):
            # A visitor's page asks every host it knows, so any page may read what is public here anyway.
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self._send(200, {})

    def do_GET(self):
        self._answer(self._get)

    def do_POST(self):
        self._answer(self._post)

    def _answer(self, do):
        try:
            do()
        except (NotAPage, Refused) as error:
            self._send(400, {"error": str(error)})
        except LookupError as error:
            self._send(404, {"error": str(error) if type(error) is LookupError else "The question is not complete."})
        except (TypeError, ValueError, AttributeError):
            self._send(400, {"error": "The question is not in the right form."})
        except (BrokenPipeError, ConnectionResetError):
            pass  # the visitor went away
        except (MoneyError, OSError) as error:
            self.host.store.trouble(self.host.today(), f"{self.path[:40]}: {error}")
            self._send(503, {"error": "This host cannot do that at the moment. Try again in a minute."})

    def _get(self):
        path = urlsplit(self.path).path.split("/")[1:]
        if path in ([""], ["p", path[-1]]):
            self._send(200, door({"hosts": [h["url"] for h in self.view.hosts()], "practice": None}), "text/html")
        elif path == ["desk"]:
            self._send(200, (FILES / "desk.html").read_text(), "text/html")
        elif path == ["api", "now"]:
            self._send(200, self.view.now())
        elif path == ["api", "card"]:
            self._send(200, next(n for n in self.host.store.notes("", "card") if self.host.key.id in n.by()).wire())
        elif path == ["api", "hosts"]:
            self._send(200, self.view.hosts())
        elif path == ["api", "pages"]:
            self._send(200, self.view.list())
        elif path[:2] == ["api", "page"] and len(path) == 3:
            self._send(200, self.view.page(path[2]))
        elif path[:2] == ["api", "complaint"] and len(path) == 3:
            found = self.host.store.one("select day, answer from complaint where ticket=?", path[2])
            if not found:
                raise LookupError("This host has no such complaint.")
            self._send(200, found)
        elif path[0] == "read" and len(path) == 2:
            self._read(path[1])
        else:
            raise LookupError("There is nothing here.")

    def _read(self, page):
        """The page without any script, for old browsers and for printing."""
        facts = self.view.page(page)
        if facts["state"] == "awake":
            days = facts["days"]
            inside = (pages.plain(json.loads(facts["text"]["body"])) + "<hr><p>This page belongs to nobody and pays its own "
                      f"rent. It has {days} {'day' if days == 1 else 'days'} of light left.</p>")
        else:
            inside = "<h1>This page is not shown here now</h1><p>It sleeps, or this host has given it up.</p>"
        self._send(200, "<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                   "<title>A page that pays its own rent</title><style>body{font:18px/1.5 sans-serif;max-width:44rem;margin:2rem "
                   "auto;padding:0 1rem}th{text-align:left;vertical-align:top;white-space:nowrap;padding-right:1rem}"
                   f"img{{max-width:100%}}</style>{inside}", "text/html")

    def _post(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size < 9_000_000:
            self.close_connection = True
            raise NotAPage("That is too large.")
        body, host = json.loads(self.rfile.read(size)), self.host
        if self.path == "/peer":
            self._send(200, host.peer(body["by"], body["text"], body["sig"]))
        elif self.path == "/api/page":
            self._send(200, {"page": host.receive(body["body"], body["pen"], body["sig"], body.get("terms"))})
        elif self.path == "/api/pen":
            self._send(200, self._to_a_pen(body))
        elif self.path == "/api/word":
            self._send(200, self._word(body))
        elif self.path == "/api/report":
            if not any(n.says["pid"] == body["pid"] for n in host.store.notes(str(body["page"]), "word")):
                raise LookupError("There is no such word.")
            host.store.run("insert or ignore into reported values(?,?,'open')", body["page"], body["pid"])
            self._send(200, {})
        elif self.path == "/api/complaint":
            text = str(body["text"]).strip()
            if not host.terms(str(body["page"])) or not 10 <= len(text) <= 2000:
                raise NotAPage("Say in 10 to 2,000 letters what is wrong with the page.")
            if host.store.one("select count(*) c from complaint where answer is null")["c"] >= 500:
                raise NotAPage("This host has too many complaints to read. Write to it directly.")
            ticket = secrets.token_hex(10)
            host.store.run("insert into complaint values(?,?,?,?,null)", ticket, body["page"], text, host.today())
            self._send(200, {"ticket": ticket})
        elif self.path in ("/desk/see", "/desk/do"):
            if not hmac.compare_digest(str(body.get("word", "")).encode(), host.word.encode()):
                self._send(403, {"error": "That is not this host's word. It lies in the file “word” in the host's folder."})
            elif self.path == "/desk/see":
                self._send(200, self.view.desk())
            else:
                self._send(200, self._do(body))
        else:
            raise LookupError("There is nothing here.")

    def _to_a_pen(self, body):
        """A pen may see the newest version also while the page sleeps or before this host has read it."""
        page = str(body["page"])
        row = self.host.terms(page)
        text = f"let me change {page} at {body['at']}"
        if (not row or body["pen"] not in row["terms"]["pens"] or not signed(body["pen"], text, body["sig"])
                or abs(int(body["at"]) - time.time()) > 600):
            raise NotAPage("That is not one of this page's pens.")
        newest = (self.host.versions(page) or [None])[0]
        if not newest:
            raise NotAPage("This host does not keep that page any more.")
        found = self.host.body(page, newest["hash"])
        return {k: found[k] for k in ("n", "hash", "body")}

    def _word(self, body):
        host, page = self.host, str(body["page"])
        text = pages.word(body.get("text", ""))
        book = host.book(page) if host.terms(page) else None
        if not book or not book.purse or host.terms(page)["forgot"] or host.all_gave_up(page):
            raise NotAPage("This page has no purse here at the moment.")
        address = book.purse.says["address"]
        if not text:
            return {"address": address}
        if len(host.store.notes(page, "word", since=host.today())) >= 200:
            raise NotAPage("Too many words today. Give without one, or come back tomorrow.")
        with host.wallets.any() as wallet:
            made = wallet("make_integrated_address", standard_address=address, payment_id=secrets.token_hex(8))
        host._say(kind="word", page=page, day=host.today(), pid=made["payment_id"], text=text)
        return {"address": made["integrated_address"]}

    def _do(self, body):
        host, what, page = self.host, body["what"], str(body.get("page", ""))
        if what == "judge":
            host.judge(page, body["hash"], body["take"], body.get("reason", ""))
        elif what == "drop":
            if not host.terms(page) or host.terms(page)["dropped"]:
                raise LookupError("This host does not keep that page.")
            host.drop(page, body.get("reason") or "without a reason given")
        elif what == "answer":
            host.store.run("update complaint set answer=? where ticket=?", str(body["text"])[:2000], body["ticket"])
        elif what == "word":
            host.store.run("update reported set state=? where page=? and pid=?", "hidden" if body["hide"] else "kept",
                           page, body["pid"])
        else:
            raise LookupError("There is nothing here.")
        return {}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a visitor who goes away is no fault
            super().handle_error(request, address)


def serve(host):
    handler = type("Handler", (Web,), {"host": host, "view": View(host)})
    server = Server(("127.0.0.1", host.set["port"]), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
