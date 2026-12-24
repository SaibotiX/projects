"""A table: who sits at it, what is read, how far they are. Everything a phone may know comes out of `view`."""

import json
import secrets
import sqlite3
import threading
import time
from collections import Counter
from datetime import date
from pathlib import Path

from . import casting, script
from .names import new_code
from .till import DAY, DAYS, PRICE, coins, seconds_for

FREE = DAY  # a table that nobody paid for is cleared after this many seconds
ASLEEP = 30 * DAY  # so long a table that was paid for waits, after its time, for somebody to pay again
SEATS, OWN = 12, 400_000
COMPUTERS = ("Ada", "Bruno", "Clara", "Dmitri", "Edith")


class Trouble(Exception):
    """Something the person can put right; the text says how."""


class Library:
    def __init__(self, folder):
        self.stories = {}
        for path in sorted(Path(folder).glob("*.txt")):
            story = script.parse(path.read_text("utf-8"))
            cut = casting.pieces(story)
            loads = Counter()
            for piece in cut:
                loads[piece["who"]] += casting.words(piece["text"])
            small = sum(any(casting.easy(s, casting.FIRST) for s in casting.sentences(p["text"])) for p in cut)
            self.stories[path.stem] = {**story, "id": path.stem, "cut": cut, "minutes": round(casting.seconds(cut) / 60),
                                       "talk": round(100 - 100 * loads[None] / sum(loads.values())), "small": small,
                                       "cast": [w for w, _ in loads.most_common() if w], "first": cut[0]["text"]}

    def shelf(self):
        return [{**{k: s[k] for k in ("id", "title", "author", "year", "language", "note", "source", "minutes", "talk", "small", "first")},
                 "parts": len(s["parts"]), "people": [s["people"][w]["name"] for w in s["cast"]]}
                for s in sorted(self.stories.values(), key=lambda s: s["minutes"])]


class Table:
    def __init__(self, tables, code, state, sheet, own):
        self._tables, self.code, self.state, self.sheet, self.own = tables, code, state, sheet, own
        self.turned = threading.Condition()

    # what is on the table

    @property
    def story(self):
        return self.own or self._tables.library.stories.get(self.state["story"])

    def _people(self):
        return [s for s in self.state["seats"] if s["here"]]

    def _seat(self, seat):
        found = next((s for s in self.state["seats"] if s["id"] == seat), None)
        if not found:
            raise Trouble("That person has left the table. Look at who is sitting here now.")
        return found

    def _changed(self, sheet=False):
        self.state["version"] += 1
        self._tables.keep(self, sheet)
        self.turned.notify_all()

    def act(self, phone, what, asked):
        """One thing somebody at the table does. Whoever sits here may do everything: it is their table."""
        action = getattr(self, "_do_" + what, None)
        if not action:
            raise Trouble("This table does not know that.")
        with self.turned:
            if what != "sit" and not any(s["phone"] == phone for s in self.state["seats"]):
                raise Trouble("Sit down first: type your name.")
            return action(phone, asked)

    # sitting down and getting up

    def _do_sit(self, phone, asked):
        name = " ".join(str(asked.get("name", "")).split())[:24]
        if not name:
            raise Trouble("Type a name, so that the others know who reads.")
        level = asked.get("level") if asked.get("level") in (casting.FIRST, casting.SOME, casting.ANY) else casting.ANY
        same = next((s for s in self.state["seats"] if s["name"].lower() == name.lower()), None)
        if same and same["computer"]:
            raise Trouble(f"A computer reader is called {same['name']}. Take another name.")
        if same and not asked.get("mine"):
            return {"taken": same["name"]}
        if not same and len(self._people()) >= SEATS:
            raise Trouble(f"All {SEATS} chairs are taken.")
        new = not same or not same["here"] or same["level"] != level
        if same:
            same.update(phone=phone, here=True, level=level, words=bool(asked.get("words")))
        else:
            self.state["seats"].append({"id": secrets.token_hex(4), "name": name, "level": level, "phone": phone,
                                        "words": bool(asked.get("words")), "computer": False, "here": True})
        if new:
            self._recast()
        self._changed(sheet=new)
        return {}

    def _do_computer(self, phone, asked):
        used = {s["name"] for s in self._people()}
        name = next((n for n in COMPUTERS if n not in used), None)
        if not name or len(self._people()) >= SEATS:
            raise Trouble("There is no room for another computer reader.")
        old = next((s for s in self.state["seats"] if s["name"] == name), None)
        if old:
            old["here"] = True
        else:
            self.state["seats"].append({"id": secrets.token_hex(4), "name": name, "level": casting.ANY, "phone": None,
                                        "words": False, "computer": True, "here": True})
        self._recast()
        self._changed(sheet=True)

    def _do_leave(self, phone, asked):
        seat = self._seat(asked.get("seat"))
        others = [s for s in self._people() if s is not seat]
        if self.state["phase"] == "read" and not any(s["level"] == casting.ANY for s in others):
            raise Trouble("Nobody else here can read the long pieces. Stop for tonight instead.")
        seat["here"] = False
        self.state["wishes"] = {w: s for w, s in self.state["wishes"].items() if s != seat["id"]}
        self._recast()
        self._changed(sheet=True)

    # choosing

    def _do_story(self, phone, asked):
        if asked.get("story") not in self._tables.library.stories:
            raise Trouble("That story is not on the shelf.")
        self.own, self.state["story"] = None, asked["story"]
        self._new_story()

    def _do_own(self, phone, asked):
        text = str(asked.get("text", "")).replace("\r", "").strip()
        if casting.words(text) < 30:
            raise Trouble("That is very short. Paste the whole text, at least a few sentences.")
        if len(text) > OWN:
            raise Trouble("That is more than this table can hold. Paste one part of the book, up to about 70,000 words.")
        text = script.MARK.sub("", script.reflow(script.straight_to_curly(text)))
        marked, people = script.mark_speakers(text)
        story = script.parse("title: " + (" ".join(str(asked.get("title", "")).split())[:80] or "Our own story") + "\n---\n" + marked)
        story["people"] = {who: {"name": name, "note": ""} for who, name in people.items()}
        if not story["parts"] or not any(p["paragraphs"] for p in story["parts"]):
            raise Trouble("There are only headings in this text. Paste the story itself.")
        self.own, self.state["story"] = story, "own"
        self._new_story()

    def _new_story(self):
        self.state.update(phase="gather", pos=0, stop=0, wishes={}, again=None, evenings=[], roles={})
        self.sheet = []
        self._recast()
        self._changed(sheet=True)

    def _do_wish(self, phone, asked):
        who, seat = asked.get("who"), asked.get("seat")
        if who not in self.story["people"]:
            raise Trouble("Nobody of that name is in this story.")
        self.state["wishes"].pop(who, None)
        if seat:
            self.state["wishes"][who] = self._seat(seat)["id"]
        self._recast()
        self._changed(sheet=True)

    def _recast(self):
        """Gives out all that has not been read yet. What was read stays with those who read it."""
        seats = self._people()
        if not self.story or not any(s["level"] == casting.ANY for s in seats):
            if self.state["phase"] == "gather":
                self.sheet = []
            return
        pos = self.state["pos"]
        read, rest = self.sheet[:pos], self.sheet[pos:]
        cut = [{k: p[k] for k in ("who", "text", "stop", "part")} for p in rest] if read else self._cut()
        here = {s["id"] for s in seats}
        wishes = dict(self.state["wishes"])
        if read:  # nobody loses a part in the middle of a book because somebody else came or went
            wishes = {**{w: s for w, s in self.state["roles"].items() if s in here}, **wishes}
        else:
            wishes = {w: s for w, s in wishes.items() if s in here}
        new, roles = casting.cast(cut, seats, wishes, seed=self.state["seed"])
        left = casting.seconds(self.sheet[pos:self.state["stop"]]) / 60 if self.state["phase"] == "read" else 0
        self.sheet, self.state["roles"] = read + new, {**self.state["roles"], **roles}
        if left:
            self.state["stop"] = casting.resting_place(self.sheet, pos, left)
        self.state["since"], self.state["again"] = time.time(), None

    def _cut(self):
        return casting.pieces(self.own) if self.own else self.story["cut"]

    # reading

    def _do_start(self, phone, asked):
        if self.state["phase"] == "read":
            return
        if not self.sheet:
            raise Trouble("Choose a story, and let at least one person sit down who can read anything.")
        minutes = asked.get("minutes")
        if self.state["phase"] == "end":
            raise Trouble("This story is over. Choose another one.")
        self.state["stop"] = casting.resting_place(self.sheet, self.state["pos"], minutes if minutes in (5, 10, 20, 40) else 0)
        today = date.today().isoformat()
        if not self.state["evenings"] or self.state["evenings"][-1]["day"] != today:
            self.state["evenings"].append({"day": today, "from": self.state["pos"]})
        self.state.update(phase="read", since=time.time(), again=None)
        self._changed()

    def _do_done(self, phone, asked):
        """Only for the piece that is being read, so that two taps, or two phones, never skip one."""
        if self.state["phase"] != "read" or asked.get("pos") != self.state["pos"]:
            return
        self._on()

    def _on(self):
        self.state["pos"] += 1
        self.state.update(since=time.time(), again=None)
        if self.state["pos"] >= self.state["stop"]:
            self.state["phase"] = "end" if self.state["pos"] >= len(self.sheet) else "rest"
        self._changed()

    def _do_back(self, phone, asked):
        first = self.state["evenings"][-1]["from"] if self.state["evenings"] else 0
        if self.state["pos"] > first and self.state["phase"] in ("read", "rest", "end"):
            self.state["pos"] -= 1
            self.state.update(phase="read", since=time.time(), again=None)
            self.state["stop"] = max(self.state["stop"], self.state["pos"] + 1)
            self._changed()

    def _do_again(self, phone, asked):
        """Nobody can look it up, so one asks. A listener asks who reads now, and that reader who read before."""
        if self.state["phase"] != "read":
            return
        me, pos = self._seat(asked.get("seat")), self.state["pos"]
        now = self.sheet[pos]["seat"] == me["id"]
        if now and pos == 0:
            raise Trouble("You are the first: nobody has read before you.")
        self.state["again"] = {"by": me["name"], "pos": pos - 1 if now else pos, "n": secrets.token_hex(2)}
        self.state["since"] = time.time()
        self._changed()

    def _do_rest(self, phone, asked):
        if self.state["phase"] == "read":
            self.state["phase"] = "rest" if self.state["pos"] else "gather"
            self._changed()

    def _do_words(self, phone, asked):
        self._seat(asked.get("seat"))["words"] = bool(asked.get("words"))
        self._changed()

    def _do_speak(self, phone, asked):
        """This phone lends its voice to the computer readers."""
        self.state["speaker"] = phone if asked.get("on") else None
        self._changed()

    def tick(self, now):
        """A computer reader is done after the time that reading takes."""
        with self.turned:
            if self.state["phase"] != "read":
                return
            piece = self.sheet[self.state["pos"]]
            if self._seat(piece["seat"])["computer"]:
                slow = 2 if self.state["speaker"] else 1  # the phone that speaks says itself when it is done
                if now > self.state["since"] + slow * casting.seconds([piece]):
                    self._on()

    # what is told

    def view(self, phone):
        """All that this phone may know. The text of a piece goes only to the phone that reads it aloud, to a
        seat that asked for the words, and to everybody when a computer reads it."""
        state, seats = self.state, {s["id"]: s for s in self.state["seats"]}
        mine = [s for s in state["seats"] if s["phone"] == phone and s["here"]]
        here = self._people()
        out = {"code": self.code, "version": state["version"], "phase": state["phase"], "me": [s["id"] for s in mine],
               "seats": [{k: s[k] for k in ("id", "name", "level", "computer", "words")} | {"mine": s in mine} for s in here],
               "story": None, "until": state["until"], "paid": bool(state["paid"]), "speaker": state["speaker"] == phone,
               "speaking": bool(state["speaker"])}
        story = self.story
        if story:
            out["story"] = {"title": story["title"], "author": story.get("author", ""), "language": story.get("language", "en"),
                            "own": state["story"] == "own", "id": state["story"], "parts": len(story["parts"]), "note": story.get("note", "")}
        if not mine or not self.sheet:
            return out
        pos, stop = state["pos"], state["stop"]
        if state["phase"] == "gather":
            loads = Counter()
            for p in self.sheet:
                if p["who"]:
                    loads[p["who"]] += casting.words(p["text"])
            out["people"] = [{"id": w, **story["people"][w], "seat": state["roles"].get(w), "wished": w in state["wishes"]}
                             for w, _ in loads.most_common()]
            out["minutes"] = round(casting.seconds(self.sheet) / 60)
        out["left"] = {"tonight": round(casting.seconds(self.sheet[pos:stop]) / 60), "story": round(casting.seconds(self.sheet[pos:]) / 60)}
        if state["phase"] == "read":
            out["now"] = self._piece(pos, phone, mine, seats)
            following = self.sheet[pos + 1] if pos + 1 < stop else None
            if following and seats[following["seat"]] in mine:
                out["next"] = {"seat": following["seat"], "cue": casting.cue(self.sheet[pos]["text"])}
            again = state["again"]
            if again:
                out["again"] = {"by": again["by"], "n": again["n"]}
                if again["pos"] != pos and (once := self._piece(again["pos"], phone, mine, seats)).get("text"):
                    out["again"]["piece"] = once
        elif state["phase"] == "rest" and pos:
            out["last"] = {"seat": self.sheet[pos - 1]["seat"], "part": pos == len(self.sheet) or self.sheet[pos]["part"] != self.sheet[pos - 1]["part"]}
        if state["phase"] in ("rest", "end"):
            out["bill"] = self._bill(seats)
        return out

    def _piece(self, pos, phone, mine, seats):
        piece, story = self.sheet[pos], self.story
        reader = seats[piece["seat"]]
        out = {"pos": pos, "seat": piece["seat"], "part": story["parts"][piece["part"]]["title"], "computer": reader["computer"],
               "first": pos == 0 or self.sheet[pos - 1]["part"] != piece["part"]}
        if reader in mine or reader["computer"] or any(s["words"] for s in mine):
            out["text"] = piece["text"]
            if piece["who"]:
                out["who"] = story["people"][piece["who"]]
        if pos and reader in mine and seats[self.sheet[pos - 1]["seat"]] not in mine:
            out["heard"] = casting.cue(self.sheet[pos - 1]["text"], 7)
        return out

    def _bill(self, seats):
        """The playbill: who was whom, so far."""
        rows = {}
        for piece in self.sheet[:self.state["pos"]]:
            row = rows.setdefault(piece["seat"], {"name": seats[piece["seat"]]["name"], "computer": seats[piece["seat"]]["computer"],
                                                  "words": 0, "turns": 0, "parts": []})
            row["words"] += casting.words(piece["text"])
            row["turns"] += 1
            if piece["who"] and self.state["roles"].get(piece["who"]) == piece["seat"]:
                name = self.story["people"][piece["who"]]["name"]
                if name not in row["parts"]:
                    row["parts"].append(name)
        return {"rows": sorted(rows.values(), key=lambda r: -r["words"]), "days": [e["day"] for e in self.state["evenings"]],
                "minutes": round(casting.seconds(self.sheet[:self.state["pos"]]) / 60)}

    def book(self, phone):
        """When the story is over the book is opened: all of it, with the name of the reader beside every piece."""
        with self.turned:
            if self.state["phase"] != "end" or not any(s["phone"] == phone for s in self.state["seats"]):
                raise Trouble("The book opens when the story has been read to its end.")
            seats = {s["id"]: s["name"] for s in self.state["seats"]}
            return {"title": self.story["title"], "author": self.story.get("author", ""), "source": self.story.get("source", ""),
                    "parts": [p["title"] for p in self.story["parts"]],
                    "pieces": [[seats[p["seat"]], p["text"], p["part"], p["stop"]] for p in self.sheet]}


class Tables:
    """All tables, in one SQLite file."""

    def __init__(self, folder, library):
        Path(folder).mkdir(parents=True, exist_ok=True)
        self.library, self._open, self._lock = library, {}, threading.RLock()
        self._file = sqlite3.connect(Path(folder) / "allears.sqlite", check_same_thread=False, isolation_level=None)
        self._file.executescript("""
            PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS tables (code TEXT PRIMARY KEY, state TEXT, sheet TEXT, own TEXT, until REAL,
                place INTEGER UNIQUE, address TEXT, wants INTEGER DEFAULT 0, coming INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS payment (tx TEXT, place INTEGER, amount INTEGER, at REAL, PRIMARY KEY (tx, place));""")

    def open(self, story=None):
        with self._lock:
            code = new_code()
            while self._row(code):
                code = new_code()
            table = Table(self, code, self._blank(story if story in self.library.stories else None), [], None)
            self._file.execute("INSERT INTO tables (code, until) VALUES (?,?)", (code, table.state["until"]))
            self._open[code] = table
            self.keep(table, True)
        return code

    @staticmethod
    def _blank(story=None):
        return {"version": 1, "phase": "gather", "story": story, "seats": [], "wishes": {}, "roles": {}, "pos": 0, "stop": 0,
                "since": 0, "again": None, "evenings": [], "speaker": None, "seed": secrets.randbelow(10**6),
                "until": time.time() + FREE, "paid": 0}

    def _row(self, code):
        return self._file.execute("SELECT state, sheet, own, until, place, address, coming FROM tables WHERE code=?", (code,)).fetchone()

    def find(self, code):
        with self._lock:
            if code not in self._open:
                row = self._row(code)
                if not row or not row[0]:
                    return None
                self._open[code] = Table(self, code, json.loads(row[0]), json.loads(row[1] or "[]"), json.loads(row[2]) if row[2] else None)
            return self._open[code]

    def keep(self, table, sheet=False):
        with self._lock:
            self._file.execute("UPDATE tables SET state=?, until=? WHERE code=?", (json.dumps(table.state), table.state["until"], table.code))
            if sheet:
                self._file.execute("UPDATE tables SET sheet=?, own=? WHERE code=?",
                                   (json.dumps(table.sheet), json.dumps(table.own) if table.own else None, table.code))

    def tick(self):
        """Moves the computer readers on and clears tables whose time is over."""
        now = time.time()
        with self._lock:
            around = list(self._open.values())
            over = self._file.execute("SELECT code, state FROM tables WHERE state IS NOT NULL AND until < ?", (now,)).fetchall()
        for table in around:
            table.tick(now)
        for code, state in over:
            if now > json.loads(state)["until"] + (ASLEEP if json.loads(state)["paid"] else 0):
                self._clear(code)

    def _clear(self, code):
        """Forgets names, texts and places. An address that was given out is kept, for a payment that comes late."""
        with self._lock:
            table = self._open.pop(code, None)
            self._file.execute("UPDATE tables SET state=NULL, sheet=NULL, own=NULL WHERE code=?", (code,))
            self._file.execute("DELETE FROM tables WHERE code=? AND place IS NULL", (code,))
        if table:
            with table.turned:
                table.turned.notify_all()

    # money

    def want_address(self, code):
        with self._lock:
            self._file.execute("UPDATE tables SET wants=1 WHERE code=?", (code,))

    def without_address(self):
        with self._lock:
            return [r[0] for r in self._file.execute("SELECT code FROM tables WHERE wants=1 AND address IS NULL").fetchall()]

    def give_address(self, code, place, address):
        with self._lock:
            self._file.execute("UPDATE tables SET place=?, address=? WHERE code=?", (place, address, code))
        self._tell(place)

    def on_its_way(self, place, amount):
        with self._lock:
            self._file.execute("UPDATE tables SET coming=? WHERE place=?", (amount, place))
        self._tell(place)

    def _tell(self, place):
        with self._lock:
            code = self._file.execute("SELECT code FROM tables WHERE place=?", (place,)).fetchone()
        table = self.find(code[0]) if code else None
        if table:
            with table.turned:
                table._changed()

    def credit(self, tx, place, amount):
        """Counts one payment, once, for the table that has this address, also when that table was cleared long ago."""
        with self._lock:
            row = self._file.execute("SELECT code, state FROM tables WHERE place=?", (place,)).fetchone()
            if not row or self._file.execute("SELECT 1 FROM payment WHERE tx=? AND place=?", (tx, place)).fetchone():
                return False
            if not row[1]:
                self._file.execute("UPDATE tables SET state=?, sheet='[]' WHERE code=?", (json.dumps(self._blank()), row[0]))
        table = self.find(row[0])
        with table.turned, self._lock:
            until = max(table.state["until"], time.time()) + seconds_for(amount)
            self._file.execute("BEGIN")
            self._file.execute("INSERT INTO payment VALUES (?,?,?,?)", (tx, place, amount, time.time()))
            table.state.update(until=until, paid=table.state["paid"] + amount)
            table._changed()
            self._file.execute("COMMIT")
        return True

    def account(self, code):
        with self._lock:
            row = self._row(code)
            paid = self._file.execute("SELECT amount FROM payment WHERE place=? ORDER BY at", (row[4],)).fetchall() if row[4] is not None else []
        return {"address": row[5], "price": coins(PRICE), "days": DAYS, "until": row[3], "coming": coins(row[6]) if row[6] else None,
                "paid": [{"amount": coins(a), "days": round(seconds_for(a) / DAY, 1)} for (a,) in paid]}

    def close(self):
        with self._lock:
            self._file.close()
