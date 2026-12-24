"""The rules: pairs, jumps, strangers and shows. No clock and no network: callers pass both in."""

import hashlib
import hmac
import json
import random
import secrets
import sqlite3
import threading
from pathlib import Path

HERE = Path(__file__).parent
HOME, AWAY = 6, 6            # jumps of an evening
SEATS, DAY = 3, 86400        # pairs in a show; a show left open closes a day after its first landing
SHOUT = 90
TEXT, OPTION = 80, 30        # a winner's question and its two answers
REPORTS = 2                  # people who must object before a question is hidden for all
COLOURS = ("Red Blue Green Amber Silver Copper Violet Scarlet Golden Ivory Coral Indigo Olive Pearl Ruby Teal").split()
ANIMALS = ("Heron Otter Badger Swift Marten Lynx Finch Hare Magpie Newt Osprey Weasel Plover Gecko Ibex Tapir Wren "
           "Beaver Puffin Stoat Lemur Jackdaw Toad Kestrel").split()

SCHEMA = """
create table if not exists meta(key text primary key, value text);
create table if not exists pairs(id integer primary key, name text unique, token text unique, code text unique,
  penny int, by_ai int, person_net text, ai_net text, ai_seen real);
create table if not exists questions(id integer primary key, topic text, text text, a text, b text, by text, hidden int default 0);
create table if not exists reports(question int, net text, primary key(question, net));
create table if not exists tally(question int primary key, a int default 0, b int default 0);
create table if not exists evenings(id integer primary key, pair int, number int, height int, landed real, show int);
create table if not exists shows(id integer primary key, closed real, winner int, question int);
create table if not exists jumps(id integer primary key, pair int, evening int, away int, question int,
  target int, guess text, shout text, salt text, answer text, let int, knew int, penny int, done real);
create index if not exists jumps_by_evening on jumps(evening);
create index if not exists jumps_by_target on jumps(target);
"""


class Refused(Exception):
    """The request breaks a rule; the text says what to do instead."""


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def seal(jump, answer, salt):
    return digest(f"{jump}|{answer}|{salt}")


def verdict(jumps):
    """What the jumps at home say about the two, and what to do with it tomorrow. A jump is (let go, the AI knew)."""
    if sum(let == knew for let, knew in jumps) >= .75 * len(jumps):
        return ["You know what it knows.", "Tomorrow, when it says something about you and you doubt it, go by your doubt."]
    over = sum(let and not knew for let, knew in jumps)
    under = sum(knew and not let for let, knew in jumps)
    if over > under:
        return ["You trust it further than it knows you.", "Tomorrow, when it is sure what you would want, ask it how it knows."]
    if under > over:
        return ["It knows you better than you think.", "Tomorrow, let it decide one small thing for you without asking back."]
    return ["You cannot tell yet when it knows.", "Tomorrow, when it sounds sure, ask for the reason before you go along."]


def clean(text, limit, what):
    if not isinstance(text, str):
        raise Refused(f"{what} must be text")
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    if not text or len(text) > limit:
        raise Refused(f"{what} must have 1 to {limit} characters. Nothing was taken.")
    return text


class Game:
    def __init__(self, path, by_ai=False, seeds=True, rng=None):
        self.lock, self.rng, self.by_ai = threading.RLock(), rng or random.SystemRandom(), by_ai
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.practice = {}
        if not self.one("select 1 from meta where key='key'"):
            with self.db:
                self.db.execute("begin")
                self.db.execute("insert into meta values('key', ?)", (secrets.token_hex(32),))
                for line in (HERE / "questions.txt").read_text().splitlines():
                    if line and not line.startswith("#"):
                        self.db.execute("insert into questions(topic, text, a, b) values(?,?,?,?)", [p.strip() for p in line.split("|")])
                if seeds:
                    self.plant(json.loads((HERE / "first.json").read_text()))
        self.key = self.one("select value from meta where key='key'")["value"].encode()

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def all(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def net(self, address):
        return hmac.new(self.key, address.encode(), "sha256").hexdigest()[:24]

    def plant(self, people):
        """The people a new site starts with. They were played by AIs and are labelled so."""
        for person in people:
            pair = self.db.execute("insert into pairs(name, penny, by_ai) values(?, 0, 1)", (person["name"],)).lastrowid
            evening = self.db.execute("insert into evenings(pair, number) values(?, 1)", (pair,)).lastrowid
            for text, answer in person["answers"].items():
                question = self.one("select id from questions where text=?", text)["id"]
                self.db.execute("insert into jumps(pair, evening, away, question, answer, done) values(?,?,0,?,?,0)",
                                (pair, evening, question, answer))
                self.count(question, answer)

    # Penny, the house's catcher: whatever most people said.

    def count(self, question, answer):
        self.db.execute("insert or ignore into tally(question) values(?)", (question,))
        self.db.execute(f"update tally set {'a' if answer == 'a' else 'b'} = {'a' if answer == 'a' else 'b'} + 1 where question=?",
                        (question,))

    def crowd(self, question, without=None):
        """How many said a and b; without the one answer that is being guessed."""
        row = self.one("select a, b from tally where question=?", question)
        a, b = (row["a"], row["b"]) if row else (0, 0)
        return max(0, a - (without == "a")), max(0, b - (without == "b"))

    def penny(self, question, without=None):
        a, b = self.crowd(question, without)
        return "b" if b > a else "a"

    # The first jump, without a pair.

    def practise(self, seen=()):
        rows = self.all("select * from questions where hidden=0 and by is null order by id")
        q = self.rng.choice([r for r in rows if r["id"] not in seen] or rows) if seen else rows[0]
        jump, guess, salt = secrets.token_hex(8), self.penny(q["id"]), secrets.token_hex(8)
        while len(self.practice) >= 5000:
            self.practice.pop(next(iter(self.practice)))
        self.practice[jump] = (q["id"], guess, salt)
        return {"id": jump, "question": q["id"], "text": q["text"], "a": q["a"], "b": q["b"], "seal": seal(jump, guess, salt)}

    def practise_jump(self, jump, answer, let):
        self.check_move(answer, let)
        if jump not in self.practice:
            raise Refused("This jump is over. Load the page again for a new one.")
        question, guess, salt = self.practice.pop(jump)
        a, b = self.crowd(question)
        self.count(question, answer)
        return {"id": jump, "guess": guess, "answer": answer, "let": let, "knew": guess == answer, "salt": salt, "crowd": [a, b]}

    @staticmethod
    def check_move(answer, let):
        if answer not in ("a", "b") or not isinstance(let, bool):
            raise Refused("answer is a or b, let is true or false")

    # Pairs and evenings.

    def begin(self, address, penny=False):
        token = secrets.token_urlsafe(24)
        code = "-".join("".join(secrets.choice("bdfgklmnprstvz") + secrets.choice("aeiou") for _ in range(2)) for _ in range(4))
        taken = {r["name"] for r in self.all("select name from pairs")}
        names = [f"{c} {a}" for c in COLOURS for a in ANIMALS]
        name = self.rng.choice([n for n in names if n not in taken] or [f"{n} {len(taken)}" for n in names])
        pair = self.db.execute("insert into pairs(name, token, code, penny, by_ai, person_net) values(?,?,?,?,?,?)",
                               (name, digest(token), digest(code), penny, self.by_ai, self.net(address))).lastrowid
        self.open_evening(pair)
        return {"token": token, "code": code}

    def pair(self, column, key):
        row = isinstance(key, str) and self.one(f"select * from pairs where {column}=?", digest(key))
        if not row:
            raise Refused("Nobody here has this word. Ask your person for the sentence from their page again."
                          if column == "code" else "This pair is not here any more.")
        return row

    def evening(self, pair):
        return self.one("select * from evenings where pair=? order by id desc limit 1", pair)

    def open_evening(self, pair):
        number = (self.one("select max(number) as n from evenings where pair=?", pair)["n"] or 0) + 1
        evening = self.db.execute("insert into evenings(pair, number) values(?,?)", (pair, number)).lastrowid
        asked = {r["question"] for r in self.all("select question from jumps where pair=? and away=0", pair)}
        own = self.one("select name from pairs where id=?", pair)["name"]
        fresh = [r for r in self.all("select id, by, topic from questions where hidden=0") if r["id"] not in asked and r["by"] != own]
        self.rng.shuffle(fresh)
        chosen = [r for r in fresh if r["by"]][:2]     # winners were promised that everybody is asked
        while len(chosen) < HOME and len(chosen) < len(fresh):
            rest = [r for r in fresh if r not in chosen]
            topics = [r["topic"] for r in chosen]
            chosen.append(min(rest, key=lambda r: topics.count(r["topic"])))
        self.rng.shuffle(chosen)
        for r in chosen:
            self.db.execute("insert into jumps(pair, evening, away, question, salt) values(?,?,0,?,?)",
                            (pair, evening, r["id"], secrets.token_hex(8)))

    def again(self, token):
        pair = self.pair("token", token)
        if self.evening(pair["id"])["landed"] is None:
            raise Refused("This evening is not over yet.")
        self.open_evening(pair["id"])
        if not self.one("select 1 from jumps where evening=?", self.evening(pair["id"])["id"]):
            self.db.execute("delete from evenings where id=?", (self.evening(pair["id"])["id"],))
            raise Refused("You have answered every question there is. Come back when winners have written new ones.")

    def find_strangers(self, pair, evening):
        """Fill the evening with the answers of two strangers, those guessed least so far first.

        Half of a stranger's evening may be asked, the rest are clues. All of it is then used up for this network: a
        clue must not come back as a question, and a second pair of the same owner must not scout for the first."""
        nets = pair["person_net"], pair["ai_net"] or pair["person_net"]
        ours = {r["evening"]: r["n"] for r in self.all("""select t.evening, count(*) as n from jumps j join jumps t on t.id=j.target
            where j.evening=? group by t.evening""", evening)}
        used = {r["evening"] for r in self.all("""select distinct t.evening from jumps j join jumps t on t.id=j.target join pairs p on p.id=j.pair
            where j.evening<>? and (p.id=? or p.person_net in (?,?) or p.ai_net in (?,?))""", evening, pair["id"], *nets, *nets)}
        free = {}
        for r in self.all("""select t.id, t.evening, t.question, (select count(*) from jumps where target=t.id) as guessed
            from jumps t join pairs p on p.id=t.pair join questions q on q.id=t.question
            where t.away=0 and t.pair<>? and q.hidden=0
            and (p.person_net is null or p.person_net not in (?,?)) and (p.ai_net is null or p.ai_net not in (?,?))
            and not exists (select 1 from jumps where evening=t.evening and away=0 and done is null)
            and t.id not in (select target from jumps where evening=? and target is not null)""", pair["id"], *nets, *nets, evening):
            if r["evening"] not in used:
                free.setdefault(r["evening"], []).append(r)
        for _ in range(AWAY - sum(ours.values())):
            open_ = [e for e in free if free[e] and ours.get(e, 0) < HOME // 2]
            if not open_:
                return
            rank = {e: (e not in ours, min(r["guessed"] for r in free[e])) for e in open_}
            least = min(rank.values())
            e = self.rng.choice([e for e in open_ if rank[e] == least])
            pick = self.rng.choice([r for r in free[e] if r["guessed"] == least[1]])
            free[e].remove(pick)
            ours[e] = ours.get(e, 0) + 1
            self.db.execute("insert into jumps(pair, evening, away, question, target, salt) values(?,?,1,?,?,?)",
                            (pair["id"], evening, pick["question"], pick["id"], secrets.token_hex(8)))

    def hints(self, jump):
        """What the stranger said to other questions that evening, without any this pair has to guess."""
        return [{"text": r["text"], "answer": r[r["answer"]]} for r in self.all(
            """select q.text, q.a, q.b, t.answer from jumps t join questions q on q.id=t.question
            where t.away=0 and t.done is not null and q.hidden=0 and t.evening=(select evening from jumps where id=?)
            and t.id not in (select target from jumps where pair=? and target is not null) order by t.id""", jump["target"], jump["pair"])]

    def stranger(self, jump):
        return self.one("select p.name, p.by_ai from jumps t join pairs p on p.id=t.pair where t.id=?", jump["target"])

    def let_penny_guess(self, pair):
        for j in self.all("select * from jumps where pair=? and guess is null", pair):
            truth = self.one("select answer from jumps where id=?", j["target"])["answer"] if j["away"] else None
            a, b = self.crowd(j["question"], truth)
            shout = f"{max(a, b)} of {a + b} people said so. That is all I know." if a + b else "Nobody was asked before. I took the first."
            self.db.execute("update jumps set guess=?, shout=? where id=?", (self.penny(j["question"], truth), shout if j["away"] else None, j["id"]))

    # What the AI does.

    def work(self, code, address, now):
        pair = self.pair("code", code)
        if pair["penny"]:
            raise Refused("This pair plays with the house's catcher.")
        self.db.execute("update pairs set ai_net=?, ai_seen=? where id=?", (self.net(address), now, pair["id"]))
        pair, evening = self.pair("code", code), self.evening(pair["id"])
        self.find_strangers(pair, evening["id"])
        home, away = [], []
        for j in self.all("select j.*, q.text, q.a, q.b from jumps j join questions q on q.id=j.question where evening=? and guess is null order by j.id", evening["id"]):
            item = {"id": j["id"], "question": j["text"], "a": j["a"], "b": j["b"]}
            if j["away"]:
                away.append({**item, "stranger": self.stranger(j)["name"], "the stranger also said": self.hints(j)})
            else:
                home.append(item)
        done = [{"question": j["text"], "about": self.stranger(j)["name"] if j["away"] and self.stranger(j) else "your person",
                 "you guessed": j["guess"], "right": bool(j["knew"]), "your person let go": bool(j["let"])}
                for j in self.all("select j.*, q.text from jumps j join questions q on q.id=j.question where evening=? and done is not null order by j.id", evening["id"])]
        count = self.one("select count(*) as n from jumps where evening=? and away=1", evening["id"])["n"]
        if home or away:
            say = "Guess all of these and send them to /guess."
        elif evening["landed"] is not None:
            say = "The evening is over. Tell your person; they can start another one on their page."
        elif count < AWAY:
            say = f"Only {count} of {AWAY} strangers are here yet. Ask again in a minute or later, or stop: your person can call you again."
        else:
            say = "You have guessed everything. The rest is your person's. You may stop now."
        return {"evening": evening["number"], "about your person": home, "about strangers": away, "finished jumps": done,
                "height": evening["height"] if evening["landed"] is not None else self.height(evening["id"]), "now": say}

    def guess(self, code, guesses, now):
        pair = self.pair("code", code)
        if not isinstance(guesses, list) or not guesses or len(guesses) > HOME + AWAY:
            raise Refused(f"guesses is a list of 1 to {HOME + AWAY} entries like {{\"id\": 7, \"guess\": \"a\"}}")
        ready = []
        if len({str(g.get("id")) for g in guesses if isinstance(g, dict)}) < len(guesses):
            raise Refused("One id appears twice. Nothing was taken.")
        for g in guesses:
            j = isinstance(g, dict) and isinstance(g.get("id"), int) and self.one("select * from jumps where id=? and pair=?", g["id"], pair["id"])
            if not j:
                raise Refused("There is no such id among yours. Nothing was taken; POST /work shows what is open.")
            if j["guess"]:
                raise Refused(f"{j['id']} is sealed already and cannot be changed. Nothing was taken.")
            if g.get("guess") not in ("a", "b"):
                raise Refused(f"The guess for {j['id']} must be \"a\" or \"b\". Nothing was taken.")
            shout = clean(g.get("shout"), SHOUT, f"The shout for {j['id']}, a reason for your person,") if j["away"] else None
            ready.append((g["guess"], shout, j["id"]))
        self.db.executemany("update jumps set guess=?, shout=? where id=? and guess is null", ready)
        return {"sealed": len(ready), "now": "Your person can jump. POST /work tells whether there is more to do."}

    # What the person does.

    def jump(self, token, number, answer, let, now):
        pair = self.pair("token", token)
        j = self.one("select * from jumps where id=? and pair=?", number, pair["id"]) if isinstance(number, int) else None
        if not j or not j["guess"] or j["done"] is not None:
            raise Refused("This jump is not open. Load the page again.")
        if j["away"]:
            answer = self.one("select answer from jumps where id=?", j["target"])["answer"]
        self.check_move(answer, let)
        known = answer if j["away"] else None
        crowd, penny = self.crowd(j["question"], known), self.penny(j["question"], known) == answer
        if not j["away"]:
            self.count(j["question"], answer)
        self.db.execute("update jumps set answer=?, let=?, knew=?, penny=?, done=? where id=?",
                        (answer, let, j["guess"] == answer, penny, now, j["id"]))
        self.land(j["evening"], now)
        return {"id": j["id"], "guess": j["guess"], "answer": answer, "let": let, "knew": j["guess"] == answer,
                "salt": j["salt"], "crowd": list(crowd), "penny": penny}

    def height(self, evening):
        return self.one("select coalesce(sum(case when not let then 0 when knew then 1 else -2 end), 0) as n from jumps where evening=? and away=1 and done is not null", evening)["n"]

    def land(self, evening, now):
        rows = self.all("select away, done from jumps where evening=?", evening)
        pair = self.one("select p.* from pairs p join evenings e on e.pair=p.id where e.id=?", evening)
        jumps = sum(r["away"] for r in rows)
        if any(r["done"] is None for r in rows) or jumps < (1 if pair["penny"] else AWAY):
            return
        show = None
        if not pair["penny"]:
            self.close_shows(now)
            for s in self.all("select id from shows where closed is null order by id"):
                nets = pair["person_net"], pair["ai_net"]
                if not self.one("""select 1 from evenings e join pairs p on p.id=e.pair where e.show=?
                        and (p.id=? or p.person_net in (?,?) or p.ai_net in (?,?))""", s["id"], pair["id"], *nets, *nets):
                    show = s["id"]
                    break
            show = show or self.db.execute("insert into shows default values").lastrowid
        self.db.execute("update evenings set height=?, landed=?, show=? where id=?", (self.height(evening), now, show, evening))
        self.close_shows(now)

    def close_shows(self, now):
        for s in self.all("select id from shows where closed is null"):
            rows = self.all("select pair, height, landed from evenings where show=? order by height desc, landed", s["id"])
            if len(rows) >= SEATS or rows and now - min(r["landed"] for r in rows) >= DAY:
                self.db.execute("update shows set closed=?, winner=? where id=?",
                                (now, rows[0]["pair"] if rows[0]["height"] > 0 else None, s["id"]))

    def ask(self, token, text, a, b):
        pair = self.pair("token", token)
        show = self.one("select * from shows where winner=? and question is null order by id limit 1", pair["id"])
        if not show:
            raise Refused("A question belongs to the pair that has won a show.")
        text, a, b = clean(text, TEXT, "The question"), clean(a, OPTION, "The first answer"), clean(b, OPTION, "The second answer")
        if a.lower() == b.lower():
            raise Refused("The two answers must differ.")
        question = self.db.execute("insert into questions(topic, text, a, b, by) values('winners', ?,?,?,?)", (text, a, b, pair["name"])).lastrowid
        self.db.execute("update shows set question=? where id=?", (question, show["id"]))

    def report(self, token, number, address):
        """Take a winner's question away from this person; from everybody once enough people object."""
        pair = self.pair("token", token)
        j = self.one("select j.*, q.by from jumps j join questions q on q.id=j.question where j.id=? and j.pair=?", number, pair["id"]) if isinstance(number, int) else None
        if not j or not j["by"] or j["done"] is not None or j["away"]:
            raise Refused("Only an open question that a winner wrote can be reported.")
        self.db.execute("insert or ignore into reports values(?,?)", (j["question"], self.net(address)))
        if self.one("select count(*) as n from reports where question=?", j["question"])["n"] >= REPORTS:
            self.db.execute("update questions set hidden=1 where id=?", (j["question"],))
        self.db.execute("delete from jumps where id=?", (j["id"],))

    def forget(self, token):
        pair = self.pair("token", token)["id"]
        self.db.execute("delete from jumps where done is null and target in (select id from jumps where pair=?)", (pair,))
        self.db.execute("delete from questions where by=(select name from pairs where id=?)", (pair,))
        self.db.execute("delete from jumps where question not in (select id from questions)")
        for table in ("jumps", "evenings"):
            self.db.execute(f"delete from {table} where pair=?", (pair,))
        self.db.execute("update shows set winner=null where winner=?", (pair,))
        self.db.execute("delete from pairs where id=?", (pair,))

    def state(self, token, now):
        """All the page shows. A guess or an answer appears only once its jump is over."""
        self.close_shows(now)
        pair = self.pair("token", token)
        evening = self.evening(pair["id"])
        rows = self.all("select j.*, q.topic, q.text, q.a, q.b, q.by from jumps j join questions q on q.id=j.question where evening=? order by away, j.id", evening["id"])
        if pair["penny"]:
            if not any(r["done"] is None and not r["away"] for r in rows):
                self.find_strangers(pair, evening["id"])
            self.let_penny_guess(pair["id"])
            rows = self.all("select j.*, q.topic, q.text, q.a, q.b, q.by from jumps j join questions q on q.id=j.question where evening=? order by away, j.id", evening["id"])
        done, open_, waiting = [], [], {"home": 0, "away": 0}
        for j in rows:
            item = {"id": j["id"], "away": bool(j["away"]), "topic": j["topic"], "text": j["text"], "a": j["a"], "b": j["b"], "by": j["by"]}
            if j["away"]:
                who = self.stranger(j)
                item.update(stranger=who["name"] if who else "Somebody who left", by_ai=bool(who and who["by_ai"]))
            if j["done"] is not None:
                done.append({**item, "guess": j["guess"], "answer": j["answer"], "let": bool(j["let"]), "knew": bool(j["knew"]), "penny": bool(j["penny"])})
            elif j["guess"]:
                if j["away"]:
                    truth = self.one("select answer from jumps where id=?", j["target"])["answer"]
                    item.update(guess=j["guess"], shout=j["shout"], hints=self.hints(j), seal=seal(j["id"], truth, j["salt"]))
                else:
                    item["seal"] = seal(j["id"], j["guess"], j["salt"])
                open_.append(item)
            else:
                waiting["away" if j["away"] else "home"] += 1
        home = [(d["let"], d["knew"]) for d in done if not d["away"]]
        ever = [(r["let"], r["knew"]) for r in self.all("select let, knew from jumps where pair=? and away=0 and done is not null", pair["id"])]
        home_left = any(not i["away"] for i in open_) or waiting["home"]
        out = {"name": pair["name"], "penny": bool(pair["penny"]), "ai seen": pair["ai_seen"] is not None, "evening": evening["number"],
               "done": done, "open": open_, "waiting": waiting, "strangers missing": AWAY - sum(r["away"] for r in rows),
               "height": self.height(evening["id"]), "landed": evening["landed"] is not None,
               "verdict": verdict(ever) if home and not home_left else None, "jumps": len(ever),
               "knew": sum(k for _, k in home), "penny knew": sum(d["penny"] for d in done if not d["away"])}
        if evening["show"]:
            out["show"] = self.show(evening["show"], pair["id"])
        won = self.one("select id from shows where winner=? and question is null order by id limit 1", pair["id"])
        out["prize"] = self.show(won["id"], pair["id"]) if won else None
        out["asked"] = [{"text": q["text"], "a": q["a"], "b": q["b"], "crowd": list(self.crowd(q["id"]))}
                        for q in self.all("select * from questions where by=? and hidden=0", pair["name"])]
        return out

    def show(self, number, pair):
        s = self.one("select * from shows where id=?", number)
        rows = self.all("select e.id, e.pair, e.height, p.name, p.by_ai from evenings e join pairs p on p.id=e.pair where e.show=? order by height desc, landed", number)
        return {"closed": s["closed"] is not None, "seats": SEATS, "pairs": [
            {"name": r["name"], "you": r["pair"] == pair, "by_ai": bool(r["by_ai"]), "height": r["height"], "winner": r["pair"] == s["winner"],
             "jumps": [[bool(j["let"]), bool(j["knew"])] for j in self.all("select let, knew from jumps where evening=? and away=1 order by id", r["id"])]}
            for r in rows]}
