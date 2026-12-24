"""The porch: the public website, made to be an onion service.

    python3 -m porchlight.porch --data DIR --tor 127.0.0.1:9050 [--node HOST:PORT]

--tor is a SOCKS port of Tor with the flag ExtendedErrors; without the flag dark houses look like fog.
--node is a Monero node. Without it people can leave letters but no coins.
"""

import argparse
import functools
import io
import json
import re
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import coins, keys, pages, tor
from .store import DAY, LETTERS_PER_HOUSE, NOTES_PER_HOUSE, Store

HERE = Path(__file__).resolve().parent
LONGEST_BODY = 60_000
STANDING, LONGEST_STAY = 300, 3 * 3600
BLOCKS_A_TURN = 30
HOME_SEALED_WATCH = 2 * DAY  # its giver keeps the code to themselves, so nobody will ask for a look
INDOORS = ("__init__.py", "curve.py", "keys.py", "tor.py", "words.txt", "indoors.py", "indoors.css")

# Links, addresses and long keys: what a swindler needs at a closed door.
_BAIT = re.compile(r"://|www\.|\bonion\b|(?=[a-z]*[0-9])[a-z0-9]{16,}|[a-z0-9]{40,}|\b[a-z0-9-]+\.(?:com|net|org|io|to|onion|me|cc|ru|xyz|info)\b", re.I)
_CLAIMS = re.compile(r"owner|admin|operator|porchlight|webmaster|moderator", re.I)


class Porch:
    """What happens on porches, apart from HTTP."""

    def __init__(self, store, socks, purses=None, every=60, look_every=120):
        self.store, self.purses = store, purses
        self._socks, self._every, self._look_every = socks, every, look_every
        self._standing, self._looking, self._lock = {}, set(), threading.Lock()
        self._lookers = ThreadPoolExecutor(4)
        self._sealing = threading.Semaphore(4)
        self.stopped = threading.Event()

    def start(self):
        for task in (self._look_around, self._count_coins):
            threading.Thread(target=task, daemon=True).start()

    # Looking at houses

    def _look_around(self):
        while not self.stopped.wait(2):
            now = time.time()
            for row in self.store.rows("SELECT * FROM house WHERE visited > ?", now - 14 * DAY):
                since = now - (row["looked"] or 0)
                if row["state"] == "unsure":
                    due = since > 20
                else:
                    due = since > (self._look_every if now - row["visited"] < 300 else 3600)
                with self._lock:
                    if not due or row["onion"] in self._looking or len(self._looking) >= 40:
                        continue
                    self._looking.add(row["onion"])
                self._lookers.submit(self._look, row["onion"])

    def _look(self, onion):
        try:
            self.store.saw(onion, tor.look(self._socks, onion))
        finally:
            with self._lock:
                self._looking.discard(onion)

    # Standing on a porch

    def arrive(self, onion):
        with self._lock:
            if sum(self._standing.values()) >= STANDING:
                return False
            self._standing[onion] = self._standing.get(onion, 0) + 1
        with self.store.changed:
            self.store.changed.notify_all()
        return True

    def leave(self, onion):
        with self._lock:
            self._standing[onion] -= 1
            if not self._standing[onion]:
                del self._standing[onion]
        with self.store.changed:
            self.store.changed.notify_all()

    def standing(self, onion):
        return self._standing.get(onion, 0)

    def say(self, onion, text, name):
        text, name = text.strip(), " ".join(name.split())
        if self.store.visit(onion)["closed"]:
            raise keys.Mistake("The owner has closed this porch. You can still leave a letter.")
        if not text or len(text) > pages.NOTE_LENGTH or len(name) > pages.NAME_LENGTH:
            raise keys.Mistake(f"A note has 1 to {pages.NOTE_LENGTH} letters. Shorten it and say it again.")
        if _BAIT.search(text) or _BAIT.search(name):
            raise keys.Mistake("This looks like a link or an address. Only the owner can post those here. Take it"
                               " out and say it again.")
        if _CLAIMS.search(name):
            raise keys.Mistake("Choose another name: nobody may look like the owner here. If you are the owner, use"
                               " “This is my site”.")
        last = self.store.row("SELECT max(time) AS time, count(*) AS count FROM note WHERE onion = ?", onion)
        if last["time"] and time.time() - last["time"] < 2:
            raise keys.Mistake("Someone spoke this very second. Press the button again.")
        if last["count"] >= NOTES_PER_HOUSE:
            self.store.write("DELETE FROM note WHERE id = (SELECT min(id) FROM note WHERE onion = ?)", onion)
        self.store.write("INSERT INTO note (onion, time, name, text) VALUES (?, ?, ?, ?)", onion, time.time(), name, text)

    # Envelopes

    def leave_letter(self, onion, text):
        """Seal a letter here, for people whose browser cannot. Returns its code."""
        text = text.strip()
        if not text or len(text) > pages.LETTER_LENGTH:
            raise keys.Mistake(f"A letter has 1 to {pages.LETTER_LENGTH} letters. Shorten it and try again.")
        with self._sealing:
            code = keys.new_code()
            sealed = keys.envelope_of(code, onion)
            self._keep(onion, sealed.mark, sealed.seal("letter", text), sealed.view.to_bytes(32, "little"),
                       sealed.spend_public, vouched=1)
        return code

    def take_sealed(self, onion, mark, letter, view, spend):
        """An envelope sealed on the giver's own computer. The porch cannot tell whether the owner can
        open its purse, so it says so."""
        if (len(mark), len(view), len(spend)) != (32, 32, 32) or not 48 < len(letter) < 20_000:
            raise keys.Mistake("This envelope is not whole.")
        self._keep(onion, mark, letter, view, spend, vouched=0)

    def _keep(self, onion, mark, letter, view, spend, vouched):
        if self.store.row("SELECT count(*) AS n FROM envelope WHERE onion = ?", onion)["n"] >= LETTERS_PER_HOUSE:
            raise keys.Mistake("The letterbox of this house is full. Try again when the owner has been here.")
        since = max(self.purses.height() - 5, 0) if self.purses else 0
        self.store.visit(onion)
        if not self.store.write("INSERT OR IGNORE INTO envelope (mark, onion, time, letter, view, spend, since, vouched,"
                                " watch) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", mark, onion, time.time(), letter, view,
                                spend, since, vouched, 0 if vouched else time.time() + HOME_SEALED_WATCH):
            raise keys.Mistake("This envelope is already here.")

    def envelope(self, code, do="open"):
        """(row, letter, reply, purse) for the page of a giver who shows their code."""
        with self._sealing:
            mark = keys.mark_of(code)
            row = self.store.row("SELECT * FROM envelope WHERE mark = ?", mark)
            if not row:
                raise keys.Mistake("No envelope has this code. Check each letter; envelopes also vanish after a year.")
            mine = keys.envelope_of(code, row["onion"])
            if do == "watch":
                self.store.write("UPDATE envelope SET watch = ? WHERE mark = ?", time.time() + DAY, mark)
            kept = self.store.rows("SELECT * FROM coin WHERE mark = ?", mark)
            for coin in kept:
                if not coin["image"] and mine.spend_public == row["spend"]:
                    image = mine.key_image(int.from_bytes(coin["offset"], "little"), coin["key"])
                    self.store.write("UPDATE coin SET image = ? WHERE key = ?", image, coin["key"])
        if do == "withdraw":
            if any(not coin["gone"] for coin in kept):
                raise keys.Mistake("There are still coins in this envelope. Take those back first; the letter shows"
                                   " the owner where they are.")
            self.store.write("DELETE FROM coin WHERE mark = ?", mark)
            self.store.write("DELETE FROM envelope WHERE mark = ?", mark)
        row = self.store.row("SELECT * FROM envelope WHERE mark = ?", mark) or row
        purse = self.purses and {
            "address": mine.address(self.purses.network), "words": mine.words(), "since": row["since"], "coins": kept,
            "height": self.purses.height(), "watching": row["watch"] > time.time()}
        return row, mine.unseal("letter", row["letter"]), row["reply"] and mine.unseal("reply", row["reply"]), purse

    def _count_coins(self):
        while self.purses and not self.stopped.wait(self._every):
            try:
                self._count_once()
            except coins.MoneyError as error:
                print(f"The Monero side does not answer; trying again. {error}", flush=True)

    def _count_once(self):
        """Read the new blocks for the purses that are being watched, a few at a time so that all get a turn."""
        tip, block = self.purses.height(), functools.lru_cache(2 * BLOCKS_A_TURN)(self.purses.block)
        for row in self.store.rows("SELECT * FROM envelope WHERE watch > ?", time.time()):
            view, start = int.from_bytes(row["view"], "little"), row["scanned"] or row["since"]
            end = min(tip, start + BLOCKS_A_TURN)
            for height in range(start, end):
                for coin in self.purses.find(block(height), height, view, row["spend"]):
                    self.store.write("INSERT OR IGNORE INTO coin (key, mark, amount, height, offset)"
                                     " VALUES (?, ?, ?, ?, ?)", coin["key"], row["mark"], coin["amount"],
                                     height, coin["offset"].to_bytes(32, "little"))
            self.store.rows("UPDATE envelope SET scanned = ? WHERE mark = ?", end, row["mark"])
        seen = self.store.rows("SELECT key, image FROM coin WHERE image IS NOT NULL AND gone = 0")
        for coin, gone in zip(seen, self.purses.spent([coin["image"] for coin in seen])):
            if gone:
                self.store.write("UPDATE coin SET gone = 1 WHERE key = ?", coin["key"])

    # The owner

    def bundle(self, onion):
        """All an owner's program needs. Letters are sealed, so anyone may ask for it."""
        house = self.store.visit(onion)
        letters = []
        for row in self.store.rows("SELECT * FROM envelope WHERE onion = ? ORDER BY time DESC", onion):
            held = self.store.rows("SELECT amount, height, gone FROM coin WHERE mark = ?", row["mark"])
            letters.append({"mark": row["mark"].hex(), "time": row["time"], "letter": row["letter"].hex(),
                            "reply": (row["reply"] or b"").hex(), "since": row["since"],
                            "spend": row["spend"].hex(), "coins": [dict(coin) for coin in held]})
        return {"state": house["state"], "closed": house["closed"], "letters": letters,
                "height": self.purses.height() if self.purses else 0,
                "network": self.purses.network if self.purses else None,
                "words": [dict(row) for row in self.store.rows("SELECT id, time, text FROM word WHERE onion = ?"
                                                               " ORDER BY time DESC", onion)],
                "notes": [dict(row) for row in self.store.rows("SELECT id, time, name, text FROM note WHERE onion = ?"
                                                               " ORDER BY id DESC", onion)]}

    def obey(self, onion, kind, moment, body, signature):
        """Carry out what an owner signed. Each signature counts once: its time must be the newest."""
        if not keys.verify(keys.public_of(onion), keys.statement(onion, kind, moment, body), signature):
            raise keys.Mistake("This was not signed with the key of this address.")
        self.store.visit(onion)
        if moment > (time.time() + 600) * 1000 or not self.store.write(
                "UPDATE house SET heard = ? WHERE onion = ? AND heard < ?", moment, onion, moment):
            raise keys.Mistake("This was already said, or the clock of your computer is wrong.")
        if kind == "word" and 0 < len(body) <= 2000:
            self.store.write("INSERT INTO word (onion, time, text, signature) VALUES (?, ?, ?, ?)",
                             onion, moment, body, signature)
            self.store.write("DELETE FROM word WHERE onion = ? AND id NOT IN (SELECT id FROM word WHERE onion = ?"
                             " ORDER BY time DESC LIMIT 10)", onion, onion)
        elif kind == "unsay":
            self.store.write("DELETE FROM word WHERE onion = ? AND id = ?", onion, int(body))
        elif kind == "sweep":
            self.store.write("DELETE FROM note WHERE onion = ? AND id = ?", onion, int(body))
        elif kind == "close":
            self.store.write("UPDATE house SET closed = ? WHERE onion = ?", int(body == "yes"), onion)
        elif kind == "reply":
            mark, sealed = body.split()
            self.store.write("UPDATE envelope SET reply = ? WHERE onion = ? AND mark = ?",
                             bytes.fromhex(sealed), onion, bytes.fromhex(mark))
        else:
            raise keys.Mistake("This porch does not understand that.")


@functools.cache
def indoors_program():
    """The owner's program as one file that Python runs."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in INDOORS:
            bundle.writestr(zipfile.ZipInfo("porchlight/" + name), (HERE / name).read_bytes())
        bundle.writestr(zipfile.ZipInfo("__main__.py"), "from porchlight.indoors import main\n\nmain()\n")
    return data.getvalue()


class Handler(BaseHTTPRequestHandler):
    porch = None
    timeout = 60  # for a visitor who connects and says nothing

    def log_message(self, *_):
        """Visits are not logged."""

    def _head(self, status, kind="text/html; charset=utf-8", **more):
        self.send_response_only(status)
        for name, value in {
            "Content-Type": kind, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "SAMEORIGIN", "Connection": "close",
            "Content-Security-Policy": "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:;"
                                       " frame-src 'self'; form-action 'self'; base-uri 'none'", **more}.items():
            self.send_header(name, value)
        self.end_headers()

    def _send(self, body, status=200, kind="text/html; charset=utf-8", **more):
        self._head(status, kind, **more)
        if self.command != "HEAD":
            self.wfile.write(body.encode() if isinstance(body, str) else body)

    def _json(self, value, status=200):
        self._send(json.dumps(value), status, "application/json")

    def _here(self):
        host = self.headers.get("Host", "")
        return "http://" + (host if re.fullmatch(r"[a-z0-9.:-]{1,80}", host) else "this-porch.onion")

    def send_error(self, code, message=None, explain=None):
        self._send(pages.trouble("That did not work", "The porch did not understand your browser."), code)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self._guard(self._get)

    def do_POST(self):
        self._guard(self._post)

    def _guard(self, act):
        try:
            act()
        except (ConnectionError, TimeoutError):
            pass
        except keys.Mistake as error:
            self._send(pages.trouble("That did not work", str(error)), 400)
        except coins.MoneyError as error:
            print(f"Monero: {error}", flush=True)
            self._send(pages.trouble("The purses cannot be reached", "The Monero side of this porch does not answer."
                                     " Nothing is lost. Try again in a few minutes."), 503)

    def _get(self):
        path = self.path.split("?")[0]
        if path == "/":
            return self._send(pages.front())
        if path == "/porch.css":
            return self._send((HERE / "porch.css").read_bytes(), kind="text/css", **{"Cache-Control": "max-age=3600"})
        if path == "/help":
            return self._send(pages.help_page(self._here()))
        if path == "/indoors.pyz":
            return self._send(indoors_program(), kind="application/zip",
                              **{"Content-Disposition": 'attachment; filename="indoors.pyz"'})
        parts = path.strip("/").split("/")
        if parts[0] == "envelope" and len(parts) == 2 and re.fullmatch(r"[0-9a-f]{64}", parts[1]):
            row = self.porch.store.row("SELECT onion, letter, reply FROM envelope WHERE mark = ?", bytes.fromhex(parts[1]))
            return self._json(row and {"onion": row["onion"], "letter": row["letter"].hex(),
                                       "reply": (row["reply"] or b"").hex()}, 200 if row else 404)
        if parts[0] == "porch" and 2 <= len(parts) <= 3:
            onion, room = keys.read_onion(parts[1]), parts[2] if len(parts) == 3 else ""
            if room == "":
                return self._porch(onion)
            if room == "say":
                return self._send(pages.say_form(onion))
            if room == "letter":
                return self._send(pages.letter_form(onion, money=bool(self.porch.purses)))
            if room == "owner":
                return self._send(pages.owner_page(onion, self._here()))
            if room == "bundle":
                return self._json(self.porch.bundle(onion))
        self._send(pages.trouble("There is nothing here", "This page does not exist."), 404)

    def _post(self):
        length = self.headers.get("Content-Length", "0")
        if not length.isdigit() or int(length) > LONGEST_BODY:
            return self._send(pages.trouble("Too long", "That was more than fits through the door."), 413)
        body = self.rfile.read(int(length))
        parts = self.path.strip("/").split("/")
        if self.headers.get("Content-Type", "").startswith("application/json"):
            return self._from_program(parts, body)
        form = {name: values[0].replace("\r\n", "\n") for name, values in parse_qs(body.decode(errors="replace")).items()}
        if parts == ["go"]:
            try:
                onion = keys.read_onion(form.get("onion", ""))
            except keys.Mistake as error:
                return self._send(pages.front(str(error), form.get("onion", "")[:200]), 400)
            return self._send("", 303, Location=f"/porch/{onion}")
        if parts == ["envelope"]:
            return self._envelope(form.get("code", ""), form.get("do", "open"))
        if parts[0] == "porch" and len(parts) == 3:
            onion = keys.read_onion(parts[1])
            if parts[2] == "say":
                text, name = form.get("text", ""), form.get("name", "")
                try:
                    self.porch.say(onion, text, name)
                except keys.Mistake as error:
                    return self._send(pages.say_form(onion, text, name, str(error)), 400)
                return self._send(pages.say_form(onion, name=name, done=True))
            if parts[2] == "letter":
                text = form.get("letter", "")
                try:
                    code = self.porch.leave_letter(onion, text)
                except keys.Mistake as error:
                    return self._send(pages.letter_form(onion, str(error), text, bool(self.porch.purses)), 400)
                return self._send(pages.envelope(code, *self.porch.envelope(code), new=True))
        self._send(pages.trouble("There is nothing here", "This page does not exist."), 404)

    def _envelope(self, code, do):
        try:
            found = self.porch.envelope(code, do)
        except keys.Mistake as error:
            if do != "withdraw":
                return self._send(pages.front(code_error=str(error)), 400)
            return self._send(pages.envelope(code, *self.porch.envelope(code), error=str(error)), 400)
        if do == "withdraw":
            return self._send(pages.withdrawn(found[0]["onion"]))
        notice = "The porch now watches for your coins. They show up here once they have arrived." if do == "watch" else ""
        self._send(pages.envelope(code, *found, notice=notice))

    def _from_program(self, parts, body):
        try:
            said = json.loads(body)
            if parts == ["envelope"]:
                self.porch.take_sealed(keys.read_onion(said["onion"]), *(bytes.fromhex(said[name]) for name in
                                                                         ("mark", "letter", "view", "spend")))
            elif parts[0] == "porch" and len(parts) == 3 and parts[2] == "owner":
                self.porch.obey(keys.read_onion(parts[1]), str(said["kind"]), int(said["time"]), str(said["body"]),
                                bytes.fromhex(said["signature"]))
            else:
                return self._json({"error": "There is nothing here."}, 404)
        except keys.Mistake as error:
            return self._json({"error": str(error)}, 400)
        except (KeyError, TypeError, ValueError):
            return self._json({"error": "This porch does not understand that."}, 400)
        self._json({})

    def _porch(self, onion):
        """The one page that never ends: it is sent as things happen, so it lives without a script.
        A later line can add a note to the list or, as a style, turn on the lantern."""
        store = self.porch.store
        house = store.visit(onion)
        state = house["state"] or pages.LOOKING
        words = store.rows("SELECT * FROM word WHERE onion = ? ORDER BY time", onion)
        notes = store.rows("SELECT * FROM note WHERE onion = ? ORDER BY id", onion)
        letters = store.row("SELECT count(*) AS n FROM envelope WHERE onion = ?", onion)["n"]
        people = self.porch.standing(onion) + 1
        said = [(row["time"], pages.note(row)) for row in notes] + [(row["time"] / 1000, pages.owner_note(row)) for row in words]
        self._head(200)
        if self.command == "HEAD":
            return
        self._write(pages.porch(house, store.days(onion), store.purses(onion), letters, words[-1] if words else None)
                    + pages.state_css(state) + pages.count_css(people) + "".join(text for _, text in sorted(said)))
        if self.path.endswith("?still") or not self.porch.arrive(onion):
            return
        shown, last_note = {row["id"] for row in notes}, notes[-1]["id"] if notes else 0
        last_word, leave_at = words[-1]["time"] if words else 0, time.time() + LONGEST_STAY
        beat = time.time()
        try:
            while time.time() < leave_at and not self.porch.stopped.is_set():
                with store.changed:
                    store.changed.wait(15)
                news = ""
                house = store.house(onion)
                if (house["state"] or pages.LOOKING) != state:
                    news += pages.state_css(house["state"])
                    if state != pages.LOOKING:
                        news += pages.event(pages.STATES[house["state"]][0] + ".")
                    state = house["state"]
                if self.porch.standing(onion) != people:
                    people = self.porch.standing(onion)
                    news += pages.count_css(people)
                now = store.rows("SELECT * FROM note WHERE onion = ? ORDER BY id", onion)
                for gone in shown - {row["id"] for row in now}:
                    news += pages.hide_css(gone)
                news += "".join(pages.note(row) for row in now if row["id"] > last_note)
                shown = {row["id"] for row in now}
                last_note = max(shown | {last_note})
                for row in store.rows("SELECT * FROM word WHERE onion = ? AND time > ? ORDER BY time", onion, last_word):
                    news += pages.owner_note(row)
                    last_word = row["time"]
                if time.time() - beat > 14:
                    # Shows whether the visitor has left, and keeps the house being looked at.
                    beat, news = time.time(), news + "<!-- still here -->"
                    store.still_here(onion)
                if news:
                    self._write(news)
        finally:
            self.porch.leave(onion)

    def _write(self, text):
        self.wfile.write(text.encode())
        self.wfile.flush()


def serve(porch, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), type("PorchHandler", (Handler,), {"porch": porch}))
    server.daemon_threads = True
    return server


def _place(text):
    host, port = text.rsplit(":", 1)
    return host, int(port)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--port", type=int, default=28750)
    parser.add_argument("--tor", type=_place, required=True)
    parser.add_argument("--node", type=_place)
    a = parser.parse_args()
    a.data.mkdir(parents=True, exist_ok=True)
    store = Store(a.data / "porch.db")
    porch = Porch(store, a.tor, coins.Purses(a.node) if a.node else None)
    porch.start()
    threading.Thread(target=lambda: [store.tidy() for _ in iter(lambda: porch.stopped.wait(3600), True)],
                     daemon=True).start()
    try:
        serve(porch, a.port).serve_forever()
    except KeyboardInterrupt:
        porch.stopped.set()


if __name__ == "__main__":
    main()
