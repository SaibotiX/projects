"""HTTP: turns requests into calls on the place, and tells nobody anything. Nothing is logged."""

import socket
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import pages, tickets
from .place import LONGEST_DAY, Refused, in_danger
from .roads import ROADS, WHO
from .till import MoneyError

HEADERS = {
    "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
    "img-src data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}
NEW_PLACES = 600  # in an hour, over the whole site


class Site:
    """What the handler shares: the place, the diaries, the till, and the onion addresses if there are any."""

    def __init__(self, place, diaries, till, onions=None):
        self.place, self.diaries, self.till, self.onions = place, diaries, till, onions
        self._made, self._lock = [], threading.Lock()

    def one_more_place(self):
        with self._lock:
            now = time.monotonic()
            self._made = [t for t in self._made if t > now - 3600]
            if len(self._made) >= NEW_PLACES:
                raise Refused("Very many people are coming in just now. Please try again in an hour; reading works all the same.")
            self._made.append(now)

    def close(self, road):
        self.place.close_door(road)
        if self.onions:
            self.onions.drop(road)


class Handler(BaseHTTPRequestHandler):
    site = None
    timeout = 30

    def log_message(self, *_):
        pass

    def do_GET(self):
        self._serve({})

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 <= size <= 16384:
            return self._send(400, "Too much at once.")
        self._serve(parse_qs(self.rfile.read(size).decode("utf-8", "replace"), keep_blank_values=True))

    # -- finding the way ------------------------------------------------------------------------------------------

    def _serve(self, form):
        self.form = {k: v[0] for k, v in form.items()}
        self.many = form
        self.cookies, self.base, self.here = [], "", None
        url = urlsplit(self.path)
        self.query = {k: v[0] for k, v in parse_qs(url.query).items()}
        parts = [p for p in url.path.split("/") if p]
        try:
            parts = self._enter(parts)
            if parts is None:
                return
            self._person()
            (self._post if self.command == "POST" else self._get)(parts)
        except Refused as error:
            here = self.here or pages.Here(self.site.place, self.base)
            self._send(400, pages.trouble(here, str(error), self.form.get("text", "")))
        except (BrokenPipeError, ConnectionError, socket.timeout):
            pass
        except Exception:  # the visitor must not see a trace, and the keeper gets no visitor's data
            self._send(500, "Something broke on our side. Nothing you wrote was kept. Please try again.")
            raise

    def _enter(self, parts):
        """Which door did they come by? A group's address shows its road alone, and the main one never admits to it."""
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        road = parts[1] if len(parts) > 1 and parts[0] == "door" else None
        if host.endswith(".onion"):
            onions = self.site.onions
            door = onions.door(host) if onions else None
            if door and not parts:
                return self._go(f"/door/{door}")
            if (door != road) or (not door and (not onions or host != onions.main)):
                return self._lost()
        elif host not in ("127.0.0.1", "localhost"):
            return self._lost()
        if parts[:1] == ["door"]:
            if not road or road in ROADS or not self.site.place.road(road):
                return self._lost()
            self.base = f"/door/{road}"
            return parts[2:]
        return parts

    def _person(self):
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            jar = {}
        end = "_g" if self.base else ""
        key = record = None
        try:
            key = bytes.fromhex(jar["place" + end].value) if "place" + end in jar else None
        except ValueError:
            pass
        if key:
            record = self.site.place.arrive(key)
        if record and (record["road"] != self.base.removeprefix("/door/") if self.base else record["road"] not in ROADS):
            record = None
        self.key = key if record else None
        self.keeper = jar["keeper" + end].value if "keeper" + end in jar else None
        self.here = pages.Here(self.site.place, self.base, self.key, record, self.query.get("said"), self.site.till,
                               bool(self.site.onions))

    def _cookie(self, name, value):
        end = "_g" if self.base else ""
        old = "" if value else "; Max-Age=0"
        self.cookies.append(f"{name}{end}={value}; Path={self.base or '/'}; HttpOnly; SameSite=Strict{old}")

    # -- reading -----------------------------------------------------------------------------------------------------

    def _get(self, parts):
        here, place, diaries = self.here, self.site.place, self.site.diaries
        own = place.road(self.base.removeprefix("/door/")) if self.base else None
        match parts:
            case [] if own:
                self._send(200, pages.road_page(here, own, diaries))
            case []:
                self._send(200, pages.home(here, diaries))
            case ["go"]:
                self._find_day(own)
            case ["r", name] if not own and name in ROADS:
                self._send(200, pages.road_page(here, place.road(name), diaries))
            case ["r", name, day] if not own and name in ROADS and self._is_day(day):
                self._send(200, pages.day_page(here, place.road(name), int(day), diaries))
            case [day] if own and self._is_day(day):
                self._send(200, pages.day_page(here, own, int(day), diaries))
            case ["mine"]:
                self._send(200, pages.back_page(here))
            case ["about"]:
                self._send(200, pages.about_page(here))
            case ["own"] if not own:
                self._send(200, pages.own_page(here, self.site.till.price))
            case ["pay"] if own:
                self._send(200, pages.pay_page(here, own, self.site.till.bill(own["id"])))
            case ["desk"]:
                road = own["id"] if own else None
                if place.is_keeper(self.keeper, road):
                    self._send(200, pages.desk_page(here, own, place.desk(road)))
                else:
                    self._send(200, pages.desk_door(here))
            case _:
                self._lost()

    @staticmethod
    def _is_day(text):
        return text.isascii() and text.isdigit() and len(text) < 6 and int(text) <= LONGEST_DAY

    def _find_day(self, own):
        ago, unit = self.query.get("ago", "").strip().replace(",", "."), self.query.get("unit", "days")
        road = own["id"] if own else self.query.get("road")
        try:
            day = round(float(ago) * pages.UNITS[unit])
        except (ValueError, KeyError, OverflowError):
            raise Refused("How long ago was it? Write a number, such as 12, and choose days, weeks, months or years.") from None
        if not 0 <= day <= LONGEST_DAY or not (own or road in ROADS):
            raise Refused("That day is off the map. Choose a road and a number from 0 up.")
        self._go(self.here.to(road, day))

    # -- doing ----------------------------------------------------------------------------------------------------------

    def _post(self, parts):
        here, place, form = self.here, self.site.place, self.form
        own = self.base.removeprefix("/door/") or None
        if self.key and parts != ["practice"] and form.get("mark") != here.mark:
            raise Refused("This page was open for too long. Go back, load it again, and send it once more.")
        said = "-own" if own else ""
        today = here.to(here.record["road"], place.day(here.record)) if here.record else None
        match parts:
            case ["keep"]:
                road = own or form.get("road", "")
                if not self._is_day(form.get("day", "").strip()) or not (own or road in ROADS):
                    raise Refused("Which day are you on today? Write a number, 0 for the day itself.")
                self.site.one_more_place()
                day = int(form["day"])
                words, key = place.set_out(road, day)
                self._cookie("place", key.hex())
                self._send(200, pages.words_page(here, place.road(road), day, words))
            case ["back"]:
                key = place.come_back(form.get("words", ""))
                road = place.record(key)["road"]
                if (road != own) if own else (road not in ROADS):
                    raise Refused("These words belong to another road. A road of a group is opened at its own address.")
                self._cookie("place", key.hex())
                self._go(f"{self.base}/mine")
            case ["note"]:
                place.leave_note(self.key, form.get("text"))
                self._after(today, "note" + said)
            case ["ask"]:
                place.ask(self.key, form.get("text"))
                self._after(today, "ask" + said)
            case ["answer"]:
                place.answer(self.key, form.get("thing", ""), form.get("text"))
                self._after(today, "answer" + said)
            case ["report"]:
                place.report(self.key, form.get("thing", ""))
                self._go(f"{today or '/'}?said=report")
            case ["takeback"]:
                place.take_back(self.key, form.get("thing", ""))
                self._go(f"{self.base}/mine?said=back")
            case ["came"]:
                if here.record and place.road(here.record["road"])["ending"]:
                    place.answer_came(self.key)
                self._go(f"{self.base}/mine?said=came")
            case ["away"]:
                self._cookie("place", "")
                self._go(f"{self.base or '/'}?said=away")
            case ["forget"]:
                place.forget(self.key, "notes" in form)
                self._cookie("place", "")
                self._go(f"{self.base or '/'}?said=torn")
            case ["own"] if not own:
                voices = [v for v in dict.fromkeys(self.many.get("voice", [])) if v in WHO]
                road, words = place.open_door(form.get("title"), voices, form.get("ending"))
                if self.site.onions:
                    address = f"http://{self.site.onions.add(road)}/"
                else:
                    address = f"http://{self.headers.get('Host')}/door/{road}"
                self._send(200, pages.opened_page(here, place.road(road), address, words))
            case ["enter"]:
                time.sleep(0.5)
                mark = place.keeper_mark(form.get("words"), own)
                if not mark:
                    raise Refused("These are not the keeper's words.")
                self._cookie("keeper", mark)
                self._go(f"{self.base}/desk")
            case ["judge"] if place.is_keeper(self.keeper, own):
                place.judge(form.get("thing", ""), form.get("word") == "keep", own)
                self._go(f"{self.base}/desk?said=judged")
            case ["close"] if own and place.is_keeper(self.keeper, own):
                self.site.close(own)
                self._send(200, "This road and everything on it is erased.")
            case ["purse"] if own and place.practice:
                try:
                    if not self.site.till.bill(own):
                        raise Refused(self.site.till.trouble)
                    self.site.till.from_purse(own, 0.1 if form.get("part") == "0.1" else 1)
                except MoneyError as error:
                    raise Refused(f"The practice purse could not pay: {error}. Try again in a few seconds.") from None
                self._go(f"{self.base}/pay?said=paid")
            case ["practice"] if place.practice:
                self._practice(form.get("do"))
            case _:
                self._lost()

    def _after(self, today, said):
        if in_danger(self.form.get("text")):
            self._send(200, pages.danger(self.here, self.here.record["road"], self.site.place.day(self.here.record)))
        else:
            self._go(f"{today}?said={said}")

    def _practice(self, what):
        if what == "desk" and not self.base:
            words = self.site.place.new_keeper()
            self._cookie("keeper", self.site.place.keeper_mark(words))
            return self._go("/desk")
        self.site.place.move_on(7 if what == "7" else 1)
        self._go(f"{self.base}/mine" if self.here.record else self.base or "/")

    # -- answering ------------------------------------------------------------------------------------------------------------

    def _lost(self):
        self._send(404, pages.trouble(pages.Here(self.site.place, self.base), "There is no such page here."))

    def _go(self, where):
        self._send(303, "", {"Location": where})

    def _send(self, status, text, more=()):
        body = text.encode()
        self.send_response_only(status)
        for name, value in {**HEADERS, "Content-Length": len(body), **dict(more)}.items():
            self.send_header(name, str(value))
        for cookie in getattr(self, "cookies", []):
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64
    _room = threading.BoundedSemaphore(120)

    def process_request(self, request, address):
        if self._room.acquire(timeout=5):
            super().process_request(request, address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self._room.release()


def serve(site, port):
    return Server(("127.0.0.1", port), type("SiteHandler", (Handler,), {"site": site}))
