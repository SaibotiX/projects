#!/usr/bin/env python3
"""The porter: takes in sealed letters for houses whose computer sleeps, and keeps them until the house fetches them.

A program of its own, for somebody who offers this as a service. It knows a letterbox by two random words: one for
putting letters in, one, of which it keeps only a hash, for taking them out. It cannot read a letter, and it never
learns a name, a place, or the address of a house. With a wallet, a letterbox is paid with Monero, for the time the
money is worth. Without one the porter is free, for somebody who runs him for friends.
"""

import argparse
import base64
import binascii
import hashlib
import json
import os
import signal
import sys
import threading
import time
from html import escape
from pathlib import Path

from . import pages
from .money import UNIT, MoneyError, Wallet, coins
from .seal import SIZES, looks_sealed
from .tor import Tor, TorError, private_network
from .vault import Memory, Mistake, letters, private_folder, write_private
from .web import Answer, serve

DAY = 86400
MONTH = 30 * DAY
PRICE = UNIT // 100  # for thirty days: 0.01 XMR, an example price
FREE = 3 * DAY       # every new letterbox is open this long, to try it
KEPT = 30 * DAY      # a letter waits this long, and so does what lies in a box that nobody paid on
MOST, MOST_BYTES = 200, 64 * 2**20  # in one box
NEW_AN_HOUR = 200    # boxes, over the whole porter


class Porter:
    def __init__(self, folder, wallet=None, clock=time.time):
        self.folder = private_folder(folder)
        self._letters = private_folder(self.folder / "letters")
        self._kept = Memory(self.folder / "porter.json", {"boxes": {}, "paid": {}})
        self._wallet, self._clock, self._lock = wallet, clock, threading.RLock()
        self._coming, self._made = {}, []

    def _box(self, drop):
        return self._kept["boxes"].get(drop)

    def _mine(self, collect):
        """The box this secret opens. Its hash is the way in, so a wrong one tells nothing by how long it takes."""
        found = hashlib.sha256(str(collect).encode()).hexdigest()
        for drop, box in self._kept["boxes"].items():
            if box["collect"] == found:
                return drop, box
        raise Mistake("There is no such letterbox.")

    def new_box(self, drop, collect):
        """collect: SHA-256 of the secret that takes letters out."""
        ok = isinstance(drop, str) and isinstance(collect, str) and len(drop) == 26 and drop.isalnum() and len(collect) == 64
        if not ok or not all(c in "0123456789abcdef" for c in collect):
            raise Mistake("That is not a letterbox.")
        with self._lock:
            now = self._clock()
            self._made = [t for t in self._made if t > now - 3600]
            if len(self._made) >= NEW_AN_HOUR:
                raise Mistake("Very many new letterboxes were opened just now. Please try again in an hour.")
            if self._box(drop):
                raise Mistake("This letterbox exists already.")
            self._made.append(now)
            self._kept["boxes"][drop] = {"collect": collect, "until": now + FREE if self._wallet else None, "place": None, "address": None, "letters": []}
            self._kept.keep()

    def state(self, collect):
        with self._lock:
            drop, box = self._mine(collect)
            trouble = None
            if self._wallet and not box["address"]:
                try:
                    made = self._wallet("create_address", account_index=0)
                    box["place"], box["address"] = made["address_index"], made["address"]
                    self._kept.keep()
                except MoneyError:
                    trouble = "The till is stuck just now. Please look again in a minute."
            paid = [p["amount"] for p in self._kept["paid"].values() if p["place"] == box["place"] and box["place"] is not None]
            return {"until": box["until"], "price": coins(PRICE), "address": box["address"], "trouble": trouble,
                    "coming": coins(self._coming[box["place"]]) if self._coming.get(box["place"]) else None,
                    "paid": [coins(a) for a in paid],
                    "letters": [{"id": x["id"], "size": x["size"]} for x in box["letters"]]}

    def put(self, drop, blob):
        if not looks_sealed(blob):
            raise Mistake("This is not a sealed letter, so the porter did not take it: he must never hold anything he could read. "
                          "Seal it first, with the file “sealed letter.html” that belongs to your key.")
        with self._lock:
            box = self._box(drop)
            if not box or box["until"] is not None and box["until"] < self._clock():
                raise Mistake("This letterbox takes nothing in at the moment. Please reach the owner another way.")
            if len(box["letters"]) >= MOST or sum(x["size"] for x in box["letters"]) + len(blob) > MOST_BYTES:
                raise Mistake("This letterbox is full until the house has emptied it.")
            name = letters(20)
            write_private(self._letters / name, blob)
            box["letters"].append({"id": name, "size": len(blob), "came": self._clock() // DAY * DAY})  # the day is enough to clear up
            self._kept.keep()

    def hand_out(self, collect, name):
        with self._lock:
            _, box = self._mine(collect)
            if not any(x["id"] == name for x in box["letters"]):
                raise Mistake("There is no such letter.")
            return (self._letters / name).read_bytes()

    def burn(self, collect, names):
        with self._lock:
            _, box = self._mine(collect)
            self._drop(box, lambda x: x["id"] in names)
            self._kept.keep()

    def _drop(self, box, which):
        for x in [x for x in box["letters"] if which(x)]:
            (self._letters / x["id"]).unlink(missing_ok=True)
            box["letters"].remove(x)

    def credit(self, tx, place, amount):
        """Any amount buys the time it is worth, whenever it comes: nothing is too small, too large or too late."""
        with self._lock:
            name = f"{tx}:{place}"
            box = next((b for b in self._kept["boxes"].values() if b["place"] == place), None)
            if not box or name in self._kept["paid"]:
                return
            self._kept["paid"][name] = {"place": place, "amount": amount}
            box["until"] = max(box["until"] or 0, self._clock()) + amount * MONTH / PRICE
            self._kept.keep()

    def turn(self):
        """Looks into the wallet and throws away what has waited too long."""
        if self._wallet:
            moves = self._wallet("get_transfers", **{"in": True, "pool": True, "account_index": 0})
            coming = {}
            for move in moves.get("pool", []):
                place = move["subaddr_index"]["minor"]
                coming[place] = coming.get(place, 0) + move["amount"]
            self._coming = coming
            for move in moves.get("in", []):
                if not move["unlock_time"]:  # coins that their sender locked for later buy nothing yet
                    self.credit(move["txid"], move["subaddr_index"]["minor"], move["amount"])
        with self._lock:
            now, before = self._clock(), sum(len(b["letters"]) for b in self._kept["boxes"].values())
            for box in self._kept["boxes"].values():
                self._drop(box, lambda x: x["came"] < now - KEPT - DAY or (box["until"] or now) < now - KEPT)
            if sum(len(b["letters"]) for b in self._kept["boxes"].values()) != before:
                self._kept.keep()

    # -- pages and calls

    def respond(self, request, parts):
        try:
            answer = self._respond(request, parts)
        except Mistake as mistake:
            if request.head.get("Accept") == "application/json":
                answer = Answer(json.dumps({"mistake": str(mistake)}), "application/json", 400)
            else:
                answer = Answer(pages.frame("The porter", f'<h1>The porter</h1><p class="err" role="alert">{escape(str(mistake))}</p>', False), status=400)
        return answer, lambda: True

    def _respond(self, request, parts):
        if parts == [""]:
            return Answer(front(self._wallet))
        if len(parts) == 2 and parts[0] == "b":
            if request.method != "POST":
                return Answer(box_page())  # the same for every word, so nobody can find out which boxes exist
            request.take(SIZES[-1] + 2**20, self._letters, text_limit=2 * 2**20)
            blob = Path(request.uploads[0][1]).read_bytes() if request.uploads else _unpacked(request.form.get("sealed", ""))
            if not blob:
                raise Mistake("Choose the sealed letter, or paste it.")
            self.put(parts[1], blob)
            return Answer(pages.frame("The porter", "<h1>The porter has your letter.</h1><p>It is sealed. He will hand it to the house when its computer "
                                      "wakes up. You can close this page.</p>", False))
        if len(parts) == 2 and parts[0] == "house" and request.method == "POST":
            form = request.take().form
            mine = form.get("collect", "")
            if parts[1] == "open":
                self.new_box(form.get("drop"), form.get("lock"))
                return Answer("{}", "application/json")
            if parts[1] == "state":
                return Answer(json.dumps(self.state(mine)), "application/json")
            if parts[1] == "letter":
                return Answer(self.hand_out(mine, form.get("id")), "application/octet-stream")
            if parts[1] == "burn":
                self.burn(mine, form.get("ids", "").split(","))
                return Answer("{}", "application/json")
        return Answer(pages.frame("The porter", '<h1>There is nothing here.</h1><p><a href="/">To the porter</a></p>', False), status=404)


def _unpacked(text):
    try:
        return base64.b64decode("".join(text.split()), validate=True)
    except (binascii.Error, ValueError):
        return b"?"


def front(paid):
    price = (f"{coins(PRICE)} XMR for thirty days, and the first three days are free. You pay in Monero, a kind of digital cash, because then the porter never "
             "learns who you are. There is no account. Whatever amount arrives buys the time it is worth, early or late.") if paid else "Nothing. Somebody runs this porter for people they know."
    return pages.frame("The porter", f"""<h1>The porter takes in letters while a house sleeps.</h1>
<p class="lead">Somebody runs a house on a small computer at home, reachable only for people with a key. At night, or on holiday, that computer may be off.
Letters and files that arrive then wait here. They are sealed before they come, so the porter cannot read them.</p>
<div class="more"><section><h2>What it costs</h2><p>{price}</p></section>
<section><h2>What he knows</h2><p>That a letterbox exists, on which day a letter came, roughly how large it is, and when the house asks for its letters. Not who writes,
not who receives, not where the house is, not what is inside.</p></section>
<section><h2>What he cannot promise</h2><p>He could lose a letter or throw it away. A letter waits thirty days. For anything that must arrive, use a second way.</p></section></div>
<p class="gap">To get a letterbox, open the hall of your own house and choose “The porter”, then enter this address there.</p>""")


def box_page():
    return pages.frame("Leave a sealed letter", """<h1>Leave a sealed letter</h1><p class="lead">The porter takes only what is already sealed. The file
“sealed letter.html”, which came with your key, does that on your own device.</p><form method="post" enctype="multipart/form-data" class="paper">
<label>The sealed letter as a file<br><input type="file" name="file"></label><label>or pasted here<textarea name="sealed"></textarea></label>
<button class="do">Leave it with the porter</button></form>""", False)


def main():
    options = argparse.ArgumentParser(prog="python3 -m nohouse.porter", description="Runs a porter: a letterbox service for sleeping houses.")
    options.add_argument("--folder", required=True, help="a private folder for letters, letterboxes and the address")
    options.add_argument("--network", help="folder of a private Tor network (private_net.py), for practice")
    options.add_argument("--live", action="store_true", help="on the real Tor network: this offers the service to the world")
    options.add_argument("--wallet", type=int, help="port of monero-wallet-rpc on this computer, with the porter's wallet open; without it the porter is free")
    options.add_argument("--wallet-login", help="file with user:password of that program")
    chosen = options.parse_args()
    if bool(chosen.network) == chosen.live:
        sys.exit("Say where: --network FOLDER for practice, or --live for the real Tor network. Read README.md before --live: taking money is a business.")
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    tor = None
    try:
        wallet = None
        if chosen.wallet:
            wallet = Wallet(chosen.wallet, Path(chosen.wallet_login).read_text().strip().split(":", 1))
        porter = Porter(chosen.folder, wallet)
        door, gate = private_folder(porter.folder / "door"), porter.folder / "gate"
        serve(gate, porter.respond)
        tor = Tor(porter.folder / "tor", private_network(chosen.network) if chosen.network else "",
                  f"SocksPort 0\nHiddenServiceDir {door}\nHiddenServicePort 80 unix:{gate}\n")
        tor.wait_until_ready()
        print(f"The porter is at http://{(door / 'hostname').read_text().strip()}/", flush=True)
        while True:
            try:
                porter.turn()
            except MoneyError as error:
                print(f"The till is stuck: {error}", flush=True)
            time.sleep(2 if chosen.network else 30)
    except KeyboardInterrupt:
        pass
    except (Mistake, TorError) as error:
        sys.exit(str(error))
    finally:
        if tor:
            tor.stop()


if __name__ == "__main__":
    main()
