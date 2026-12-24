"""The rules: who is on hold, who asks for whom, and what the waits so far can tell."""

import hashlib
import random
import secrets
import sqlite3
import time

from .numbers import identify
from .words import Refused, clean

MINUTE, HOUR, DAY = 60, 3600, 86400
AWAY = 3 * MINUTE          # unseen for this long: looking away
LOST = 3 * HOUR            # unseen for this long: the wait ended when last seen
AFTERWARDS = 3 * HOUR      # how long a finished call may still read the room and answer
QUESTION_LIFE = 3 * DAY
ANSWER_LIFE = 30 * DAY
WAIT_LIFE = 28 * DAY
CHAT_LIFE = DAY
CARRY = 2
HIDE_AT = 2                # different people who must report a text before it disappears
MUTE_AT = 3                # hidden texts after which their writer is silent
ENOUGH = 5                 # fewer earlier calls than this say nothing

ADJECTIVES = ("Patient Quiet Early Brave Sleepy Polite Cheerful Stubborn Gentle Curious Hungry Merry "
              "Calm Tall Lucky Honest Dusty Swift Mild Bold").split()
ANIMALS = ("Heron Otter Badger Snail Walrus Magpie Tortoise Donkey Hedgehog Pelican Moose Owl Beaver "
           "Goose Lynx Puffin Camel Toad Sparrow Goat").split()

SCHEMA = """
CREATE TABLE IF NOT EXISTS line(
  id INTEGER PRIMARY KEY, number TEXT UNIQUE, created REAL, speed REAL, stage INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS wait(
  id INTEGER PRIMARY KEY, line INTEGER, token TEXT UNIQUE, name TEXT, company TEXT, company_hidden INT
  DEFAULT 0, bot INTEGER DEFAULT 0, started REAL, seen REAL, state TEXT, picked REAL, ended REAL,
  waited REAL, keys TEXT, hour INTEGER, settled_by INTEGER, muted INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS wait_line ON wait(line, state);
CREATE TABLE IF NOT EXISTS question(
  id INTEGER PRIMARY KEY, line INTEGER, wait INTEGER, text TEXT, at REAL, carrier INTEGER,
  hidden INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS question_line ON question(line);
CREATE TABLE IF NOT EXISTS wants(question INTEGER, wait INTEGER, PRIMARY KEY(question, wait));
CREATE TABLE IF NOT EXISTS answer(
  id INTEGER PRIMARY KEY, line INTEGER, question INTEGER, wait INTEGER, text TEXT, at REAL,
  hidden INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS answer_question ON answer(question);
CREATE TABLE IF NOT EXISTS heard(answer INTEGER, wait INTEGER, same INTEGER,
  PRIMARY KEY(answer, wait));
CREATE TABLE IF NOT EXISTS chat(
  id INTEGER PRIMARY KEY, line INTEGER, wait INTEGER, text TEXT, at REAL, hidden INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS chat_line ON chat(line);
CREATE TABLE IF NOT EXISTS report(kind TEXT, target INTEGER, wait INTEGER,
  PRIMARY KEY(kind, target, wait));
"""


def estimate(waits, waited):
    """What the waits so far say to somebody who has waited this long.

    waits: (seconds, answered). An unanswered one only proves that it took longer than that, so it
    stays in the count of those still waiting up to its end and then leaves it (Kaplan-Meier)."""
    longer = sorted(w for w in waits if w[0] > waited)
    reached = len(longer)
    result = {"reached": reached, "half": None, "most": None}
    if reached < ENOUGH:
        return result
    still, at_risk = 1.0, reached
    for seconds, answered in longer:
        if answered:
            still *= 1 - 1 / at_risk
            if result["half"] is None and still <= 0.5 + 1e-9:
                result["half"] = seconds - waited
            if result["most"] is None and still <= 0.2 + 1e-9:
                result["most"] = seconds - waited
        at_risk -= 1
    return result


def median(values):
    values = sorted(values)
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


class Hotline:
    def __init__(self, path, clock=time.time):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.executescript(SCHEMA)
        self.clock = clock

    def rows(self, sql, *values):
        return self.db.execute(sql, values).fetchall()

    def row(self, sql, *values):
        return self.db.execute(sql, values).fetchone()

    def run(self, sql, *values):
        return self.db.execute(sql, values).lastrowid

    # ---- lines and callers

    def now(self, line):
        """The clock of a line; a practice line's runs faster."""
        return line["created"] + (self.clock() - line["created"]) * line["speed"]

    def open_line(self, number, speed=1):
        line = self.row("SELECT * FROM line WHERE number=?", number)
        if not line:
            self.run("INSERT INTO line(number, created, speed) VALUES(?,?,?)",
                     number, self.clock(), speed)
            line = self.row("SELECT * FROM line WHERE number=?", number)
        return line

    def join(self, country, typed, company="", already=0, hour=None):
        number = identify(country, typed)
        company = clean(company, 40, "The name of the company") if company.strip() else None
        line = self.open_line(number)
        return self.enter(line, company, already, hour)

    def enter(self, line, company=None, already=0, hour=None, name=None, bot=0):
        if not isinstance(already, (int, float)) or not 0 <= already <= 180:
            raise Refused("Say how many minutes you have waited so far: 0 to 180.")
        if hour is not None and (type(hour) is not int or not 0 <= hour <= 23):
            hour = None
        now, token = self.now(line), secrets.token_urlsafe(24)
        taken = {r["name"] for r in self.rows(
            "SELECT name FROM wait WHERE line=? AND seen>?", line["id"], now - DAY)}
        while name is None or name in taken:
            name = f"{random.choice(ADJECTIVES)} {random.choice(ANIMALS)}"
            if len(taken) > 300:
                break
        wait = self.run(
            "INSERT INTO wait(line, token, name, company, bot, started, seen, state, hour)"
            " VALUES(?,?,?,?,?,?,?,'waiting',?)", line["id"], self.digest(token), name, company, bot,
            now - already * MINUTE, now, hour)
        return {"wait": wait, "token": token, "line": line["id"]}

    @staticmethod
    def digest(token):
        return hashlib.sha256(str(token).encode()).hexdigest()

    def who(self, token):
        """The caller and their line, or a refusal once the call is long over."""
        me = self.row("SELECT * FROM wait WHERE token=?", self.digest(token))
        if not me:
            raise Refused("This call is no longer known here. Type the number again.")
        line = self.row("SELECT * FROM line WHERE id=?", me["line"])
        self.sweep(line)
        me = self.row("SELECT * FROM wait WHERE id=?", me["id"])
        if me["ended"] and self.now(line) - me["ended"] > AFTERWARDS * line["speed"]:
            raise Refused("This call is over. Type the number again when you call again.")
        return me, line

    def sweep(self, line):
        """Ends what has ended by itself."""
        now, at = self.now(line), line["id"]
        for lost in self.rows("SELECT * FROM wait WHERE line=? AND ended IS NULL AND bot=0 AND seen<?",
                              at, now - LOST * line["speed"]):
            state = "through" if lost["picked"] else "left"
            self.run("UPDATE wait SET state=?, ended=seen, waited=coalesce(waited, seen-started)"
                     " WHERE id=?", state, lost["id"])
            self.run("UPDATE question SET carrier=NULL WHERE carrier=?", lost["id"])
        self.run("DELETE FROM chat WHERE line=? AND at<?", at, now - CHAT_LIFE)
        self.run("DELETE FROM question WHERE line=? AND at<? AND id NOT IN"
                 " (SELECT question FROM answer WHERE line=?)", at, now - QUESTION_LIFE, at)
        for old in self.rows("SELECT id, question FROM answer WHERE line=? AND at<?",
                             at, now - ANSWER_LIFE):
            self.run("DELETE FROM heard WHERE answer=?", old["id"])
            self.run("DELETE FROM answer WHERE id=?", old["id"])
        self.run("DELETE FROM question WHERE line=? AND at<? AND id NOT IN"
                 " (SELECT question FROM answer WHERE line=?)", at, now - ANSWER_LIFE, at)
        self.run("DELETE FROM wait WHERE line=? AND ended<?", at, now - WAIT_LIFE - ANSWER_LIFE)
        self.run("DELETE FROM wants WHERE question NOT IN (SELECT id FROM question)")

    def tidy(self):
        """Keeps the promised lifetimes also on lines that nobody visits any more."""
        for line in self.rows("SELECT * FROM line WHERE speed=1"):
            self.sweep(line)
        self.run("DELETE FROM report WHERE wait NOT IN (SELECT id FROM wait)")
        self.run("DELETE FROM line WHERE created<? AND id NOT IN (SELECT line FROM wait)",
                 self.clock() - DAY)

    # ---- what a caller does

    def writing(self, token, states):
        me, line = self.who(token)
        if me["state"] not in states:
            raise Refused("That is only possible while you are waiting." if "waiting" in states
                          else "Only somebody who got through can do that.")
        if me["muted"]:
            raise Refused("Several of your messages were reported, so you can only read here now.")
        return me, line, self.now(line)

    def say(self, token, text):
        me, line, now = self.writing(token, ("waiting", "talking"))
        text = clean(text, 300, "The message")
        for count, span in ((6, MINUTE), (40, 15 * MINUTE)):
            sent = self.row("SELECT count(*) n FROM chat WHERE wait=? AND at>?",
                            me["id"], now - span * line["speed"])["n"]
            if sent >= count:
                raise Refused("That was a lot at once. Wait a minute, then write again.")
        self.run("INSERT INTO chat(line, wait, text, at) VALUES(?,?,?,?)",
                 line["id"], me["id"], text, now)

    def ask(self, token, text):
        me, line, now = self.writing(token, ("waiting",))
        text = clean(text, 140, "The question")
        mine = self.rows("SELECT id FROM question WHERE wait=?", me["id"])
        if len(mine) >= 2:
            raise Refused("Two questions a call, so that everybody gets a turn.")
        question = self.run("INSERT INTO question(line, wait, text, at) VALUES(?,?,?,?)",
                            line["id"], me["id"], text, now)
        self.run("INSERT INTO wants VALUES(?,?)", question, me["id"])
        return question

    def want(self, token, question):
        me, line, _ = self.writing(token, ("waiting",))
        self.the("question", question, line)
        self.run("INSERT OR IGNORE INTO wants VALUES(?,?)", question, me["id"])

    def the(self, table, key, line):
        found = self.row(f"SELECT * FROM {table} WHERE id=? AND line=? AND hidden=0", key, line["id"])
        if not found:
            raise Refused("That has just disappeared.")
        return found

    def pick_up(self, token):
        """Somebody answered this caller: hand them what others want to know."""
        me, line, now = self.writing(token, ("waiting",))
        self.run("UPDATE wait SET state='talking', picked=?, waited=?, seen=? WHERE id=?",
                 now, now - me["started"], now, me["id"])
        chosen = self.rows(
            """SELECT q.id FROM question q WHERE q.line=? AND q.hidden=0 AND q.carrier IS NULL
               AND q.wait<>? AND NOT EXISTS(SELECT 1 FROM answer a WHERE a.question=q.id AND a.hidden=0)
               ORDER BY EXISTS(SELECT 1 FROM wants v JOIN wait w ON w.id=v.wait
                               WHERE v.question=q.id AND w.state='waiting' AND w.seen>?) DESC,
                        (SELECT count(*) FROM wants v WHERE v.question=q.id) DESC, q.at
               LIMIT ?""", line["id"], me["id"], now - AWAY * line["speed"], CARRY)
        for question in chosen:
            self.run("UPDATE question SET carrier=? WHERE id=?", me["id"], question["id"])

    def back_to_waiting(self, token):
        """It was only a machine, or they were put on hold again."""
        me, _, _ = self.writing(token, ("talking",))
        self.run("UPDATE wait SET state='waiting', picked=NULL, waited=NULL WHERE id=?", me["id"])
        self.run("UPDATE question SET carrier=NULL WHERE carrier=?", me["id"])

    def answer(self, token, question, text):
        me, line, now = self.writing(token, ("talking", "through"))
        self.the("question", question, line)
        text = clean(text, 280, "What the voice said")
        if self.row("SELECT 1 FROM answer WHERE question=? AND wait=?", question, me["id"]):
            raise Refused("You have already answered this one.")
        self.run("INSERT INTO answer(line, question, wait, text, at) VALUES(?,?,?,?,?)",
                 line["id"], question, me["id"], text, now)
        self.run("UPDATE question SET carrier=NULL WHERE id=?", question)

    def heard(self, token, answer, same):
        me, line, _ = self.writing(token, ("talking", "through"))
        if self.the("answer", answer, line)["wait"] == me["id"]:
            raise Refused("That is your own answer.")
        self.run("INSERT OR REPLACE INTO heard VALUES(?,?,?)", answer, me["id"], int(bool(same)))

    def finish(self, token, settled_by=None, minutes=None, keys=""):
        """The call is over: talked to somebody, or hung up while waiting."""
        me, line = self.who(token)
        if me["ended"]:
            return
        now = self.now(line)
        waited = me["waited"] if me["picked"] else now - me["started"]
        if minutes is not None:
            if type(minutes) not in (int, float) or not 0 <= minutes * MINUTE <= waited + 3 * HOUR:
                raise Refused("That waiting time cannot be right.")
            waited = minutes * MINUTE
        if settled_by is not None:
            if type(settled_by) is not int:
                raise Refused("That has just disappeared.")
            self.the("answer", settled_by, line)
        keys = clean(keys, 20, "The keys") if keys.strip() else None
        if keys and not all(c in "0123456789*#- ," for c in keys):
            raise Refused("Keys are digits, star and hash, such as 2-1-4.")
        self.run("UPDATE wait SET state=?, ended=?, waited=?, keys=?, settled_by=? WHERE id=?",
                 "through" if me["picked"] else "left", now, waited, keys,
                 None if me["picked"] else settled_by, me["id"])
        self.run("UPDATE question SET carrier=NULL WHERE carrier=?", me["id"])

    def report(self, token, kind, target):
        me, line = self.who(token)
        if kind == "company":
            found = self.row("SELECT id FROM wait WHERE id=? AND line=?", target, line["id"])
            writer = target
        elif kind in ("chat", "question", "answer"):
            found = self.the(kind, target, line)
            writer = found["wait"]
        else:
            found = None
        if not found:
            raise Refused("That has just disappeared.")
        self.run("INSERT OR IGNORE INTO report VALUES(?,?,?)", kind, target, me["id"])
        count = self.row("SELECT count(*) n FROM report WHERE kind=? AND target=?", kind, target)["n"]
        if count >= HIDE_AT:
            self.hide(kind, target)
            hidden = sum(self.row(f"SELECT count(*) n FROM {t} WHERE wait=? AND hidden=1", writer)["n"]
                         for t in ("chat", "question", "answer"))
            if hidden >= MUTE_AT:
                self.run("UPDATE wait SET muted=1 WHERE id=?", writer)

    def hide(self, kind, target):
        if kind == "company":
            name = self.row("SELECT line, company FROM wait WHERE id=?", target)
            self.run("UPDATE wait SET company_hidden=1 WHERE line=? AND company=?",
                     name["line"], name["company"])
        else:
            self.run(f"UPDATE {kind} SET hidden=1 WHERE id=?", target)

    # ---- what a caller sees

    def room(self, token):
        me, line = self.who(token)
        now, at = self.now(line), line["id"]
        if not me["ended"]:
            self.run("UPDATE wait SET seen=? WHERE id=?", now, me["id"])
        company = self.row(
            "SELECT company, count(*) n, min(id) id FROM wait WHERE line=? AND company IS NOT NULL AND"
            " company_hidden=0 GROUP BY lower(company) ORDER BY n DESC, id LIMIT 1", at)
        here = self.rows(
            "SELECT id, name, bot, started, seen, state FROM wait WHERE line=? AND ended IS NULL"
            " ORDER BY started LIMIT 200", at)
        away = AWAY * line["speed"]
        past = self.rows("SELECT waited, picked, hour, keys FROM wait WHERE line=? AND waited NOT NULL"
                         " AND started>? ORDER BY id DESC LIMIT 2000", at, now - WAIT_LIFE)
        waits = [(p["waited"], p["picked"] is not None) for p in past]
        waits += [(now - h["started"], False) for h in here
                  if h["state"] == "waiting" and h["id"] != me["id"]]
        waited = me["waited"] if me["waited"] is not None else now - me["started"]
        keys = [p["keys"] for p in past if p["keys"] and p["picked"]][:5]
        return {
            "now": now, "speed": line["speed"], "number": line["number"],
            "company": dict(company) if company else None,
            "me": {"id": me["id"], "name": me["name"], "state": me["state"], "started": me["started"],
                   "waited": waited, "picked": me["picked"], "muted": bool(me["muted"])},
            "here": [{"id": h["id"], "name": h["name"], "bot": h["bot"], "started": h["started"],
                      "state": h["state"], "away": not h["bot"] and h["seen"] < now - away}
                     for h in here],
            "answered_after": [p["waited"] for p in past if p["picked"]][:80],
            "estimate": estimate(waits, waited),
            "hours": self.hours(past),
            "keys": max(keys, key=keys.count) if keys else None,
            "questions": self.questions(line, me),
            "chat": [dict(c) for c in reversed(self.rows(
                "SELECT c.id, c.wait, w.name, w.bot, c.text, c.at FROM chat c JOIN wait w ON w.id=c.wait"
                " WHERE c.line=? AND c.hidden=0 ORDER BY c.id DESC LIMIT 80", at))],
        }

    @staticmethod
    def hours(past):
        """The usual wait by part of the day, where enough calls got through to say so."""
        parts = {"before 10": range(0, 10), "10 to 12": range(10, 12), "12 to 14": range(12, 14),
                 "14 to 17": range(14, 17), "after 17": range(17, 24)}
        result = []
        for name, hours in parts.items():
            waits = [p["waited"] for p in past if p["picked"] and p["hour"] in hours]
            if len(waits) >= ENOUGH:
                result.append({"part": name, "median": median(waits), "calls": len(waits)})
        return result

    def questions(self, line, me):
        result = []
        for q in self.rows("SELECT q.*, w.name, w.bot FROM question q JOIN wait w ON w.id=q.wait"
                           " WHERE q.line=? AND q.hidden=0 ORDER BY q.id DESC LIMIT 60", line["id"]):
            wants = [w["wait"] for w in self.rows("SELECT wait FROM wants WHERE question=?", q["id"])]
            answers = []
            for a in self.rows("SELECT a.*, w.name, w.bot FROM answer a JOIN wait w ON w.id=a.wait"
                               " WHERE a.question=? AND a.hidden=0 ORDER BY a.id DESC", q["id"]):
                votes = {r["same"]: r["n"] for r in self.rows(
                    "SELECT same, count(*) n FROM heard WHERE answer=? GROUP BY same", a["id"])}
                my = self.row("SELECT same FROM heard WHERE answer=? AND wait=?", a["id"], me["id"])
                answers.append({"id": a["id"], "wait": a["wait"], "name": a["name"], "bot": a["bot"],
                                "text": a["text"], "at": a["at"], "same": votes.get(1, 0),
                                "otherwise": votes.get(0, 0), "my": my["same"] if my else None,
                                "settled": self.settled(a["id"])})
            result.append({"id": q["id"], "wait": q["wait"], "name": q["name"], "bot": q["bot"],
                           "text": q["text"], "at": q["at"], "wants": len(wants),
                           "mine": me["id"] in wants, "carrier": q["carrier"], "answers": answers})
        return result

    def settled(self, answer):
        return self.row("SELECT count(*) n FROM wait WHERE settled_by=?", answer)["n"]

    def later(self, tokens):
        """For the list of one's own calls: what came of their questions, whom their answers freed."""
        result = {}
        for token in tokens[:60]:
            me = self.row("SELECT * FROM wait WHERE token=?", self.digest(token))
            if not me:
                continue
            questions = self.rows("SELECT q.id, q.text FROM question q JOIN wants v ON v.question=q.id"
                                  " WHERE v.wait=? AND q.hidden=0 AND q.id NOT IN (SELECT question FROM"
                                  " answer WHERE wait=?)", me["id"], me["id"])
            result[token] = {
                "open": me["ended"] is None,
                "freed": self.row("SELECT count(*) n FROM wait w JOIN answer a ON a.id=w.settled_by"
                                  " WHERE a.wait=?", me["id"])["n"],
                "questions": [{"text": q["text"], "answers": [a["text"] for a in self.rows(
                    "SELECT text FROM answer WHERE question=? AND hidden=0 AND wait<>? ORDER BY id DESC",
                    q["id"], me["id"])]} for q in questions]}
        return result
