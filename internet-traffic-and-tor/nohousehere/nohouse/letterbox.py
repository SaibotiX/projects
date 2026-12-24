"""The house's side of the porter: hire one, ask for letters, open them here."""

import hashlib
import json
import re
import threading
import time
from urllib.parse import urlencode

from .seal import NotSealed, new_box, unseal
from .vault import Mistake, letters, private_folder, tame_name, write_private


class Letterbox:
    def __init__(self, house, visitor):
        self._house, self._visitor = house, visitor
        self._folder = private_folder(house.home / "letters")
        self._turn = threading.Lock()
        self.state, self.trouble = None, None

    def _call(self, porter, what, **form):
        try:
            status, _, body = self._visitor.fetch(porter["address"], f"/house/{what}", "POST", urlencode(form).encode(), {
                "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        except OSError as error:
            raise Mistake("The porter does not answer. Is the address right, and is he open?") from error
        if what == "letter" and status == 200:
            return body
        try:
            told = json.loads(body)
        except ValueError:
            raise Mistake("Somebody answers at that address, but not a porter.") from None
        if status != 200:
            raise Mistake(str(told.get("mistake", "The porter refused."))[:300])
        return told

    def hire(self, address):
        found = re.search(r"([a-z2-7]{56}\.onion)", (address or "").lower())
        if not found:
            raise Mistake("That is no porter's address. It has 56 letters and digits and ends in .onion.")
        secret, public = new_box()
        porter = {"address": found[1], "drop": letters(26), "collect": letters(40), "secret": secret, "box": public}
        self._call(porter, "open", drop=porter["drop"], lock=hashlib.sha256(porter["collect"].encode()).hexdigest())
        with self._house.lock:
            self._house.kept["porter"] = porter
            self._house.kept.keep()
        self.look()

    def dismiss(self):
        with self._house.lock:
            self._house.kept["porter"] = self.state = None
            self._house.kept.keep()

    def look(self):
        """Asks the porter for news and brings the letters in. Trouble is kept for the page, not raised."""
        porter = self._house.kept["porter"]
        if not porter:
            return
        with self._turn:
            try:
                state = self._call(porter, "state", collect=porter["collect"])
                for letter in state["letters"][:50]:
                    self._bring_in(porter, letter)
                self.state, self.trouble = state, None
                if state["address"] and state["address"] != porter.get("pay"):
                    porter["pay"] = state["address"]
                    self._house.kept.keep()
            except Mistake as mistake:
                self.trouble = str(mistake)

    def _bring_in(self, porter, letter):
        blob = self._call(porter, "letter", collect=porter["collect"], id=letter["id"])
        entry = {"id": letters(12), "at": time.time(), "from": None, "text": "", "file": None}
        try:
            head, data = unseal(porter["secret"], blob)
            entry["from"] = self._house.letter_from(str(head.get("proof")))
            entry["text"], name = str(head.get("text", ""))[:20000], str(head.get("name", ""))
        except NotSealed:
            head = None
        # Without a key that is on the rack today it is a letter from nobody: not shown, only counted.
        if head and entry["from"] and not self._house.seen(blob[8:73]):
            entry["name"] = self._house.guest(entry["from"])["name"]
            if name:
                entry["file"], entry["size"] = tame_name(name), len(data)
                write_private(self._folder / entry["id"], data)
        elif not head or not entry["from"]:
            self._house.kept["refused"] = self._house.kept.get("refused", 0) + 1
            entry = None
        else:
            entry = None
        with self._house.lock:
            if entry:
                self._house.kept["letters"].append(entry)
            self._house.kept.keep()
        self._call(porter, "burn", collect=porter["collect"], ids=letter["id"])

    def file(self, name):
        entry = next((x for x in self._house.kept["letters"] if x["id"] == name and x["file"]), None)
        return (self._folder / name, entry["file"]) if entry else (None, None)

    def burn(self, name):
        with self._house.lock:
            self._house.kept["letters"] = [x for x in self._house.kept["letters"] if x["id"] != name]
            self._house.kept.keep()
        if name.isalnum():
            (self._folder / name).unlink(missing_ok=True)
