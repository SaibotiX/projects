"""The rules of the place: who may read, leave, ask and answer what, and when it is seen.

Two things must never be told by a page: which date a stranger's day 0 was, and which notes are by one
person. So a note carries only its day, opens after a wait nobody is told, and is tied to its writer only
inside the sealed ticket.
"""

import hashlib
import re
import secrets
import threading
import time
from datetime import datetime, timezone

from . import tickets
from .roads import ROADS

STRETCHES = [0, 7, 14, 30, 60, 90, 180, 365, 730, 1460]  # the first day of each stretch
LONGEST_DAY = 36500
TEXT = 700
PER_DAY = {"notes": 2, "asks": 1, "answers": 3}
KEPT = {"notes": 80, "asks": 40, "reported": 80}
QUEUE = 300  # unread texts on one road; beyond it the place says so and takes no more
FEW = 5      # below this many people a number is not shown
FREE_DAYS, GRACE_DAYS = 3, 60
UNPAID_DOORS = 200
CONTACT = re.compile(
    r"https?:|www\.|\.onion|\.[a-z]{2,}/|@|\b[\w-]+\.(?:com|net|org|io|info|me|ru|de|uk|eu|shop|xyz|onion)\b"
    r"|(?:\d[\s().-]*){6,}|\b(?=\w*\d)\w{20,}\b|\bt\.me\b|\b(?:telegram|whatsapp|wickr|signal me|session id)\b", re.I)
DANGER = re.compile(r"kill (?:my|him|her|them)self|killing myself|suicid|end (?:my|this) life|end it all|want to die"
                    r"|(?:don't|do not|dont) want to (?:live|be here|wake)|better off without me|hurt myself", re.I)


class Refused(Exception):
    """Something the person can put right; the text is shown to them."""


def stretch_of(day):
    return max(i for i, first in enumerate(STRETCHES) if first <= day)


def in_words(stretch):
    first = STRETCHES[stretch]
    if stretch + 1 == len(STRETCHES):
        return "after the fourth year"
    return f"days {first} to {STRETCHES[stretch + 1] - 1}"


def clean(text):
    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[^\S\n]+", " ", (text or "").replace("\r", ""))).strip()
    text = "".join(c for c in text if c == "\n" or c.isprintable())
    if len(text) < 10:
        raise Refused("That is very short. Write at least a few words.")
    if len(text) > TEXT:
        raise Refused(f"That is {len(text)} characters, and there is room for {TEXT}. Please shorten it.")
    if CONTACT.search(text.replace("’", "'")):
        raise Refused("Links, e-mail addresses, telephone numbers and names in other chats cannot be left here. "
                      "It keeps sellers and swindlers away from people on a hard day.")
    return text


def in_danger(text):
    return bool(DANGER.search((text or "").replace("’", "'")))


class Place:
    def __init__(self, store, practice=False):
        self.store, self.practice = store, practice
        self._turn = threading.RLock()

    # -- time ---------------------------------------------------------------------------------------------------

    def now(self):
        return time.time() + (self.store.setting("ahead", 0) * 86400 if self.practice else 0)

    def today(self):
        return datetime.fromtimestamp(self.now(), timezone.utc).date().toordinal()

    def move_on(self, days):
        if self.practice:
            self.store.set("ahead", self.store.setting("ahead", 0) + days)

    # -- roads --------------------------------------------------------------------------------------------------

    def road(self, name):
        """An open road or a group's own: what the pages need to know about it, or None."""
        if name in ROADS:
            title, zero, said, voices, care, ending = ROADS[name]
            return {"id": name, "title": title, "zero": zero, "voices": voices, "care": care, "ending": ending,
                    "own": False, "open": True, "until": None}
        door = self.store.one("SELECT * FROM door WHERE id=?", name)
        if not door:
            return None
        return {"id": name, "title": door["title"], "zero": "the day it began", "care": None, "own": True,
                "voices": [v for v in door["voices"].split(",") if v], "ending": door["ending"],
                "until": door["until"], "open": door["until"] > self.now()}

    # -- tickets ------------------------------------------------------------------------------------------------

    def set_out(self, road, day):
        """A new ticket for somebody who is on this day today: (words, key)."""
        self._must_be_open(road)
        if not 0 <= day <= LONGEST_DAY:
            raise Refused("Which day are you on? Write a number, 0 for the day itself.")
        words = tickets.new_words()
        key = tickets.key_of(words)
        record = {"road": road, "start": self.today() - day, "last": day, "end": None, "met": None,
                  "notes": [], "asks": [], "reported": [], "done": {}}
        with self.store.together():
            self._save(key, record)
            self._count(road, "in", day, 1)
            self._count(road, "out", day, 1)
        return words, key

    def come_back(self, words):
        key = tickets.key_of(words)
        if not key or not self.record(key):
            raise Refused("These six words open nothing. Look for a slip of the pen: they are all plain English "
                          "words, in this order. A road of a group is opened at its own address.")
        return key

    def record(self, key):
        row = self.store.one("SELECT sealed FROM ticket WHERE name=?", tickets.name_of(key)) if key else None
        return tickets.unseal(key, row["sealed"]) if row else None

    def day(self, record):
        return record["end"] if record["end"] is not None else max(0, self.today() - record["start"])

    def arrive(self, key):
        """Called when a ticket holder opens a page. Moves the count of who came how far, and no more."""
        with self._turn, self.store.together():
            record = self.record(key)
            if not record:
                return None
            day = self.day(record)
            if day > record["last"]:
                self._count(record["road"], "out", record["last"], -1)
                self._count(record["road"], "out", day, 1)
                record["last"], record["done"] = day, {}
                self._save(key, record)
            return record

    def meet(self, key, notes):
        """The notes of today have been seen by somebody who is on this day. Counts once a day."""
        with self._turn, self.store.together():
            record = self.record(key)
            if not record or record["met"] == record["last"]:
                return
            for note in notes:
                if note["day"] == record["last"] and note["id"] not in record["notes"]:
                    self.store.run("UPDATE note SET met=met+1 WHERE id=?", note["id"])
            record["met"] = record["last"]
            self._save(key, record)

    def answer_came(self, key):
        with self._turn, self.store.together():
            record = self.record(key)
            if not record or record["end"] is not None:
                return
            day = self.day(record)
            self._count(record["road"], "out", record["last"], -1)
            self._count(record["road"], "end", day, 1)
            record["end"] = record["last"] = day
            self._save(key, record)

    def forget(self, key, notes_too):
        """Tears up a ticket. What it counted stays in the totals, which name nobody."""
        with self._turn, self.store.together():
            record = self.record(key)
            if not record:
                return
            if notes_too:
                for note in record["notes"]:
                    self.store.run("DELETE FROM note WHERE id=?", note)
                for ask in record["asks"]:
                    self._drop_question(ask)
            self.store.run("DELETE FROM ticket WHERE name=?", tickets.name_of(key))

    # -- notes, questions, answers --------------------------------------------------------------------------------

    def leave_note(self, key, text):
        text = clean(text)
        with self._turn, self.store.together():
            record, road = self._writer(key, "notes")
            wait = 0 if road["own"] else 2 + secrets.randbelow(15)
            note = secrets.token_hex(8)
            self.store.run("INSERT INTO note (id, road, day, text, opens, checked) VALUES (?,?,?,?,?,?)",
                           note, road["id"], self.day(record), text, self.today() + wait, road["own"])
            self._did(key, record, "notes", note)

    def ask(self, key, text):
        text = clean(text)
        with self._turn, self.store.together():
            record, road = self._writer(key, "asks")
            ask = secrets.token_hex(8)
            self.store.run("INSERT INTO question (id, road, stretch, text, checked) VALUES (?,?,?,?,?)",
                           ask, road["id"], stretch_of(self.day(record)), text, road["own"])
            self._did(key, record, "asks", ask)

    def answer(self, key, question, text):
        text = clean(text)
        with self._turn, self.store.together():
            record, road = self._writer(key, "answers")
            asked = self.store.one("SELECT * FROM question WHERE id=? AND road=? AND checked=1", question, road["id"])
            stretch = stretch_of(self.day(record))
            if not asked or stretch <= asked["stretch"] and record["end"] is None:
                raise Refused("This question has gone, or is not one for you yet.")
            self.store.run("INSERT INTO answer (id, road, question, stretch, text, checked) VALUES (?,?,?,?,?,?)",
                           secrets.token_hex(8), road["id"], question, stretch, text, road["own"])
            self._did(key, record, "answers", None)

    def notes_near(self, road, day):
        """What was left on this day, or close by: a day off in the first weeks, more in later months."""
        reach = 1 + day // 12
        return self.store.all("SELECT * FROM note WHERE road=? AND day BETWEEN ? AND ? AND checked=1 AND opens<=?"
                              " ORDER BY abs(day-?), id LIMIT 8", road, day - reach, day + reach, self.today(), day)

    def talk(self, road, stretch):
        """Questions of this stretch that have an answer, with their answers."""
        asked = self.store.all("SELECT * FROM question WHERE road=? AND stretch=? AND checked=1"
                               " AND id IN (SELECT question FROM answer WHERE checked=1) ORDER BY id LIMIT 6", road, stretch)
        return [(q, self.answers(q["id"])) for q in asked]

    def answers(self, question):
        return self.store.all("SELECT * FROM answer WHERE question=? AND checked=1 ORDER BY id LIMIT 6", question)

    def asked_behind(self, record):
        """Questions from people who are behind this one, those with the fewest answers first."""
        ahead = 99 if record["end"] is not None else stretch_of(self.day(record))
        return self.store.all("SELECT q.*, (SELECT count(*) FROM answer a WHERE a.question=q.id) AS had FROM question q"
                              " WHERE road=? AND stretch<? AND checked=1 AND had<6 ORDER BY had, id LIMIT 3",
                              record["road"], ahead)

    def mine(self, record):
        """What the holder of a ticket has left, and what became of it."""
        notes = [self.store.one("SELECT * FROM note WHERE id=?", n) for n in record["notes"]]
        asks = [self.store.one("SELECT * FROM question WHERE id=?", q) for q in record["asks"]]
        return ([n for n in notes if n], [(q, self.answers(q["id"])) for q in asks if q])

    def take_back(self, key, thing):
        with self._turn, self.store.together():
            record = self.record(key)
            if not record or thing not in record["notes"] + record["asks"]:
                raise Refused("That is not yours to take back, or it has gone already.")
            self.store.run("DELETE FROM note WHERE id=?", thing)
            self._drop_question(thing)
            record["notes"] = [n for n in record["notes"] if n != thing]
            record["asks"] = [q for q in record["asks"] if q != thing]
            self._save(key, record)

    def note_days(self, road):
        return {r["day"]: r["n"] for r in self.store.all(
            "SELECT day, count(*) AS n FROM note WHERE road=? AND checked=1 AND opens<=? GROUP BY day", road, self.today())}

    # -- how many, how far, how long -------------------------------------------------------------------------------

    def came_past(self, road, day):
        """How many ticket holders have been on this day, rounded down to fives, or None if too few to say."""
        n = self.store.one("SELECT coalesce(sum(CASE WHEN kind='in' AND day<=? THEN people WHEN kind<>'in' AND day<?"
                           " THEN -people ELSE 0 END),0) AS n FROM tally WHERE road=?", day, day, road)["n"]
        return n // FEW * FEW if n >= FEW else None

    def outlook(self, road, day):
        """How much longer, for somebody who has already waited this long: a survival estimate.

        People who are still waiting count for as long as they were seen waiting, and somebody who came here on
        day 40 says nothing about the 39 days before. Leaving either out makes waits look shorter than they are.
        """
        rows = self.store.all("SELECT kind, day, people FROM tally WHERE road=? AND people>0", road)
        came = {(r["kind"], r["day"]): r["people"] for r in rows}
        last = max((r["day"] for r in rows), default=0)

        def waiting(t):
            return (sum(n for (k, d), n in came.items() if k == "in" and d < t)
                    - sum(n for (k, d), n in came.items() if k != "in" and d < t))
        if waiting(day + 1) < 2 * FEW:
            return None
        left, half, chances, reach = 1.0, None, {}, day
        for t in range(day + 1, last + 1):
            if waiting(t) < FEW:
                break
            left *= 1 - came.get(("end", t), 0) / waiting(t)
            reach = t
            if half is None and left <= 0.5:
                half = t
            if t - day in (7, 30, 90):
                chances[t - day] = 1 - left
        return {"half": half, "chances": chances, "people": waiting(day + 1) // FEW * FEW, "reach": reach, "left": left}

    # -- watching over it ------------------------------------------------------------------------------------------

    def report(self, key, thing):
        """One ticket counts once. Three hide a text until the keeper has looked."""
        with self._turn, self.store.together():
            record = self.record(key)
            if not record:
                raise Refused("To report something, keep your place first: it stops one person from reporting everything.")
            if thing in record["reported"]:
                return
            for table in ("note", "question", "answer"):
                self.store.run(f"UPDATE {table} SET reports=reports+1 WHERE id=? AND road=?", thing, record["road"])
                self.store.run(f"UPDATE {table} SET checked=0 WHERE id=? AND reports=3", thing)
            record["reported"] = (record["reported"] + [thing])[-KEPT["reported"]:]
            self._save(key, record)

    def desk(self, road=None):
        """What waits for the keeper: unread texts first, then reported ones. Of a group's road, everything."""
        found = []
        for table in ("note", "question", "answer"):
            if road:
                rows = self.store.all(f"SELECT * FROM {table} WHERE road=? ORDER BY checked, reports DESC, id LIMIT 200", road)
            else:
                rows = self.store.all(f"SELECT * FROM {table} WHERE (checked=0 OR reports>0) AND road IN "
                                      f"({','.join('?' * len(ROADS))}) ORDER BY checked, id LIMIT 100", *ROADS)
            found += [(table, row) for row in rows]
        return found

    def judge(self, thing, keep, road=None):
        """The keeper's word on a text. After a yes, only new reports bring it back to the desk."""
        with self.store.together():
            for table in ("note", "question", "answer"):
                row = self.store.one(f"SELECT road FROM {table} WHERE id=?", thing)
                if not row or (row["road"] != road if road else row["road"] not in ROADS):
                    continue
                if keep:
                    self.store.run(f"UPDATE {table} SET checked=1, reports=0 WHERE id=?", thing)
                elif table == "question":
                    self._drop_question(thing)
                else:
                    self.store.run(f"DELETE FROM {table} WHERE id=?", thing)

    def keeper_mark(self, words, road=None):
        """The cookie of a keeper, or None. For the open roads the words are made at the first start."""
        said = " ".join((words or "").lower().split())
        mark = hashlib.sha256(f"keeper {road or ''} {said}".encode()).hexdigest()
        return mark if self.is_keeper(mark, road) else None

    def is_keeper(self, mark, road=None):
        if road:
            row = self.store.one("SELECT keeper FROM door WHERE id=?", road)
            known = row and row["keeper"]
        else:
            known = self.store.setting("keeper")
        return bool(mark and known and secrets.compare_digest(hashlib.sha256(mark.encode()).hexdigest(), known))

    def new_keeper(self):
        """Fresh words for the keeper of the open roads. The older ones stop working."""
        words = tickets.new_words()
        self.store.set("keeper", self._keeper_lock(words))
        return words

    @staticmethod
    def _keeper_lock(words, road=""):
        mark = hashlib.sha256(f"keeper {road} {words}".encode()).hexdigest()
        return hashlib.sha256(mark.encode()).hexdigest()

    # -- roads of one's own ------------------------------------------------------------------------------------------

    def open_door(self, title, voices, ending):
        title, ending = " ".join((title or "").split()), " ".join((ending or "").split())
        if not 3 <= len(title) <= 60 or len(ending) > 40:
            raise Refused("Give the road a name of 3 to 60 characters. What ends it may have up to 40.")
        if CONTACT.search(title + " " + ending):
            raise Refused("A name cannot hold a link, an address or a telephone number.")
        unpaid = self.store.one("SELECT count(*) AS n FROM door WHERE place IS NULL OR place NOT IN (SELECT place FROM payment)")["n"]
        if unpaid >= UNPAID_DOORS:
            raise Refused("Too many roads are being tried out just now. Please come back tomorrow.")
        name, words = secrets.token_hex(16), tickets.new_words()
        self.store.run("INSERT INTO door VALUES (?,?,?,?,?,?,NULL,NULL)", name, title, ",".join(voices), ending or None,
                       self._keeper_lock(words, name), self.now() + FREE_DAYS * 86400)
        return name, words

    def close_door(self, road):
        with self.store.together():
            for table in ("note", "question", "answer", "tally"):
                self.store.run(f"DELETE FROM {table} WHERE road=?", road)
            self.store.run("DELETE FROM door WHERE id=?", road)

    def sweep(self):
        """Takes away what nobody will come back to. Returns the roads that ended."""
        ended = [r["id"] for r in self.store.all("SELECT id FROM door WHERE until<?", self.now() - GRACE_DAYS * 86400)]
        for road in ended:
            self.close_door(road)
        self.store.run("DELETE FROM ticket WHERE month<?", self._month() - 36)
        return ended

    # -- inside --------------------------------------------------------------------------------------------------------

    def _month(self):
        day = datetime.fromtimestamp(self.now(), timezone.utc)
        return day.year * 12 + day.month

    def _must_be_open(self, road):
        found = self.road(road)
        if not found:
            raise Refused("There is no such road.")
        if not found["open"]:
            raise Refused("The time of this road has run out. It can be read, and written on again once somebody adds time.")
        return found

    def _writer(self, key, kind):
        record = self.record(key)
        if not record:
            raise Refused("Keep your place first. Then you can write.")
        road = self._must_be_open(record["road"])
        if self.day(record) > record["last"]:
            record["last"], record["done"] = self._move(record), {}
        if record["done"].get(kind, 0) >= PER_DAY[kind]:
            raise Refused("That is enough for one day. There is room again tomorrow.")
        waiting = sum(self.store.one(f"SELECT count(*) AS n FROM {table} WHERE road=? AND checked=0", road["id"])["n"]
                      for table in ("note", "question", "answer"))
        if waiting >= QUEUE:
            raise Refused("So much was written lately that the keeper is behind with reading. Please try again tomorrow.")
        return record, road

    def _move(self, record):
        day = self.day(record)
        self._count(record["road"], "out", record["last"], -1)
        self._count(record["road"], "out", day, 1)
        return day

    def _did(self, key, record, kind, thing):
        record["done"][kind] = record["done"].get(kind, 0) + 1
        if thing:
            record[kind] = (record[kind] + [thing])[-KEPT[kind]:]
        self._save(key, record)

    def _save(self, key, record):
        self.store.run("INSERT OR REPLACE INTO ticket VALUES (?,?,?)", tickets.name_of(key), tickets.seal(key, record),
                       self._month())

    def _count(self, road, kind, day, people):
        self.store.run("INSERT INTO tally VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET people=people+excluded.people",
                       road, kind, day, people)

    def _drop_question(self, question):
        self.store.run("DELETE FROM answer WHERE question=?", question)
        self.store.run("DELETE FROM question WHERE id=?", question)
