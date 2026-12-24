"""The house: its rooms, the keys on the rack, and the rule that decides at a door.

A key is one secret for all its doors, plus a word in the address of each door. The secret lets a guest find the door
(Tor checks that). The word tells the room whose key it is, because Tor does not say, and the room checks it and the
date at every request and during every download. So a key that ran out stops even if a list of Tor's were late.
"""

import hashlib
import threading
import time
from datetime import datetime, timedelta

from .doors import Doors, new_key
from .vault import Memory, Mistake, letters, private_folder

HALL = "hall"
OWNER = "owner"
GONE_KEPT = 30 * 86400  # how long you can still look through the eyes of somebody whose key is gone

# id: (name, place in the house, what "may also" means there or None, what the key opens without it)
PLAN = {
    "photos": ("Photos", "attic", "take the original files home", "look at the pictures"),
    "films": ("Films and music", "living room", None, "see the list and fetch"),
    "papers": ("Papers", "study", "bring files", "see the list and fetch"),
    "book": ("House book", "kitchen", "tick things and write", "read"),
    "heating": ("Heating", "cellar", "turn it", "see how warm it is"),
}

SPANS = {
    "sunday": "Until Sunday evening",
    "hour": "For one hour",
    "month": "For a month",
    "date": "Until the end of a day",
    "always": "Until I take it back",
}


def end_of(span, day, now):
    """When a key cut now runs out, in the time of the house. None: never."""
    here = datetime.fromtimestamp(now)
    if span == "always":
        return None
    if span in ("minute", "hour"):
        return now + (60 if span == "minute" else 3600)
    if span == "month":
        return (here + timedelta(days=30)).replace(hour=23, minute=59, second=59).timestamp()
    if span == "sunday":
        return (here + timedelta(days=6 - here.weekday())).replace(hour=23, minute=59, second=59).timestamp()
    if span == "date":
        try:
            end = datetime.strptime(day or "", "%Y-%m-%d").replace(hour=23, minute=59, second=59).timestamp()
        except (ValueError, OverflowError):
            raise Mistake("Until which day? Choose the day in the field beside it.") from None
        if end < now:
            raise Mistake("That day is over. Choose today or a later one.")
        return end
    raise Mistake("Choose how long the key should work.")


class House:
    def __init__(self, home, network="", clock=time.time, doors=None):
        self.home = private_folder(home)
        self.clock = clock
        self.lock = threading.RLock()
        self.kept = Memory(self.home / "house.json", {"keys": {}, "gone": {}, "porter": None, "letters": []})
        self.doors = doors or Doors(self.home, network, [HALL, *PLAN])
        self.busy = threading.Lock()  # one change of the lists after the other
        if OWNER not in self.kept["keys"]:
            self.kept["keys"][OWNER] = self._key("You", {room: True for room in [HALL, *PLAN]}, None)
            self.kept.keep()

    def _key(self, name, rooms, until):
        secret, public = new_key()
        return {"name": name, "rooms": rooms, "until": until, "cut": self.clock(), "secret": secret, "public": public,
                "words": {room: letters() for room in rooms}, "used": {}, "letter": letters(26)}

    # -- the rack

    def keys(self):
        """{id: key} of every key that works now, yours first."""
        with self.lock:
            now = self.clock()
            return {i: k for i, k in self.kept["keys"].items() if k["until"] is None or k["until"] > now}

    def guest(self, who):
        return self.keys().get(who)

    def gone(self):
        with self.lock:
            return {i: k for i, k in self.kept["gone"].items() if k["ended"] > self.clock() - GONE_KEPT}

    def lists(self, rooms=None):
        with self.lock:
            return {room: {who: k["public"] for who, k in self.keys().items() if room in k["rooms"]}
                    for room in rooms or [HALL, *PLAN]}

    def open(self):
        self._sweep()
        self.doors.open(self.lists())

    def cut(self, name, rooms, span, day=None):
        """rooms: {room: may also use it}. Returns the id of the new key."""
        name = " ".join((name or "").split())[:14]
        if not name:
            raise Mistake("Write a name first, so that you know whose key it is.")
        rooms = {room: bool(use) for room, use in rooms.items() if room in PLAN}
        if not rooms:
            raise Mistake("Tick at least one room. A key for nothing opens nothing.")
        until = end_of(span, day, self.clock())
        with self.busy:
            with self.lock:
                if any(k["name"].casefold() == name.casefold() for k in self.keys().values()):
                    raise Mistake(f"{name} already has a key. Take it back first, or choose another name.")
                if len(self.keys()) > 60:
                    raise Mistake("Sixty keys are on the rack, and there is no hook left. Take one back first.")
                who = self.hang(name, rooms, until)
            self.doors.add(self.lists(rooms))
        return who

    def hang(self, name, rooms, until):
        """Puts a new key on the rack. The doors learn of it when they open or from the caller."""
        who = letters(8)
        self.kept["keys"][who] = self._key(name, rooms, until)
        self.kept.keep()
        return who

    def take_back(self, who):
        """From the first line on the rooms refuse this key; then the doors forget it."""
        with self.busy:
            with self.lock:
                if who == OWNER:
                    raise Mistake("This is your own key. Without it you could not come in yourself.")
                key = self.kept["keys"].pop(who, None)
                if not key:
                    raise Mistake("This key is not on the rack any more.")
                self._bury(who, key)
                self.kept.keep()
            self.doors.remove(self.lists(key["rooms"]))
        return key["name"]

    def _bury(self, who, key):
        now = self.clock()
        self.kept["gone"][who] = {**key, "ended": now, "doors": {room: self.address(who, room, key) for room in key["rooms"]}}
        self.kept["gone"] = {i: k for i, k in self.kept["gone"].items() if k["ended"] > now - GONE_KEPT}

    def change_lock(self, room):
        """The room gets a new address and everybody's word for it changes. Cards for this room must be handed out anew."""
        if room not in [HALL, *PLAN]:
            raise Mistake("There is no such room.")
        with self.busy:
            with self.lock:
                for key in self.keys().values():
                    if room in key["rooms"]:
                        key["words"][room] = letters()
                self.kept.keep()
            self.doors.remove(self.lists([room]), move=[room])

    def renew_owner(self):
        """Somebody may have your own key: a new secret for you, and new addresses for every room."""
        with self.busy:
            with self.lock:
                mine = self.kept["keys"][OWNER]
                mine["secret"], mine["public"] = new_key()
                for key in self.keys().values():
                    key["words"] = {room: letters() for room in key["rooms"]}
                self.kept.keep()
            self.doors.remove(self.lists(), move=[HALL, *PLAN])

    def _sweep(self):
        """Moves keys whose time is over off the rack. Returns their rooms."""
        rooms = set()
        with self.lock:
            now = self.clock()
            for who, key in list(self.kept["keys"].items()):
                if key["until"] is not None and key["until"] <= now:
                    self._bury(who, self.kept["keys"].pop(who))
                    rooms |= set(key["rooms"])
            if rooms:
                self.kept.keep()
        return rooms

    def tick(self):
        with self.busy:
            rooms = self._sweep()
            if rooms:
                self.doors.remove(self.lists(sorted(rooms)))

    # -- at the door

    def admit(self, room, word, count=True):
        """The id of the key this word belongs to, if it opens this room now. count: note that the key was used."""
        with self.lock:
            for who, key in self.keys().items():
                if room in key["rooms"] and key["words"][room] == word:
                    day = int(self.clock() // 60 * 60)
                    if count and key["used"].get(room) != day:
                        key["used"][room] = day
                        self.kept.keep()
                    return who
        return None

    def still(self, room, who, word):
        """Asked again and again during a long download."""
        key = self.guest(who)
        return bool(key and key["words"].get(room) == word)

    def address(self, who, room, key=None):
        """The whole address of a door as it stands on the card, or None until Tor has made it."""
        key = key or self.guest(who)
        onion = self.doors.address(room)
        return f"http://{onion}/{key['words'][room]}/" if onion and key else None

    def letter_from(self, proof):
        """Whose letter this is: the id of a key, or None if the key is not on the rack any more."""
        return next((who for who, k in self.keys().items() if k["letter"] == proof), None)

    def seen(self, mark):
        """True the second time a letter with this mark comes."""
        mark = hashlib.sha256(mark).hexdigest()
        with self.lock:
            marks = self.kept.setdefault("marks", [])
            if mark in marks:
                return True
            marks.append(mark)
            del marks[:-2000]
        return False
