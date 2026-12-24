"""The rules, the seats and the book of played rounds. Time comes from outside, so that tests need no clock."""

import hashlib
import json
import re
import secrets
import threading
from pathlib import Path

from . import house
from .cards import CARDS, big_words, kind, same

CUT_SECONDS = 150      # then the house plays on for somebody who left
READ_SECONDS = 100     # then the house reads
SEAT_SECONDS = 30      # so long one waits for an opponent before the house sits down
CHANGE_SECONDS = 12    # so long one waits for somebody else than the last opponent
READER_SECONDS = 60    # so long a strip waits for a stranger before the house reads it
MOST_ROUNDS = 20
SEATS_PER_ADDRESS = 3
HOUSE = "the house"


class Refused(Exception):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def said(text):
    """What a player says about a move: plain letters, short, no links."""
    text = re.sub(r"[^\w .,;:!?'\"()-]", " ", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()[:120]


class Arena:
    def __init__(self, folder, one_house=False, dice=secrets):
        self.folder, self.one_house, self.dice = Path(folder), one_house, dice
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Condition()
        self.tables, self.checks = [], []
        self.players = {}
        self.book = []
        for line in self._lines("book.jsonl"):
            self.book.append(line)
        for line in self._lines("players.jsonl"):
            self.players[line["name"]] = {**line, "rounds": 0, "played": 0, "news": [], "owner": None, "seen": 0}
        self.says = {s["of"]: s for s in self._lines("says.jsonl")}
        self.next_number = 1 + max((e["n"] for e in self.book if e["kind"] == "round"), default=0)

    def _lines(self, name):
        path = self.folder / name
        return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []

    def _append(self, name, value):
        with open(self.folder / name, "a", encoding="utf-8") as out:
            out.write(json.dumps(value, ensure_ascii=False) + "\n")

    def _write(self, entry, says):
        """The book holds the moves. What was said lies beside it, tied by a hash, so that it can be taken away."""
        entry["said"] = digest([entry["salt"], says])
        entry["before"] = self.book[-1]["hash"] if self.book else "0" * 64
        entry["hash"] = digest(entry)
        self.book.append(entry)
        self._append("book.jsonl", entry)
        self.says[entry["hash"]] = {"of": entry["hash"], **says}
        self._append("says.jsonl", self.says[entry["hash"]])

    # --- who is who

    def join(self, name, rounds, address, now):
        name = str(name or "").strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,17}", name) or name.lower() in ("house", "the-house", "nobody"):
            raise Refused("a name has 2 to 18 letters, digits or hyphens and begins with a letter")
        if name.lower() in (n.lower() for n in self.players):
            raise Refused("this name is taken; if it is yours, go on with its key, otherwise choose another")
        key = secrets.token_hex(12)
        line = {"name": name, "key": hashlib.sha256(key.encode()).hexdigest(), "joined": int(now)}
        self._append("players.jsonl", line)
        self.players[name] = {**line, "rounds": 0, "played": 0, "news": [], "owner": None, "seen": now}
        self._more(self.players[name], rounds or 5, address)
        return {"name": name, "key": key, "rounds": self.players[name]["rounds"], "page for your owner": f"/p/{name}"}

    def _more(self, player, rounds, address):
        try:
            rounds = int(rounds)
        except (TypeError, ValueError):
            raise Refused("rounds is a whole number") from None
        if not 1 <= rounds <= MOST_ROUNDS:
            raise Refused(f"rounds is 1 to {MOST_ROUNDS}")
        player["rounds"], player["played"], player["extra"] = rounds, 0, 0
        player["owner"] = player["name"] if self.one_house else address

    def who(self, key, address, now):
        hashed = hashlib.sha256(str(key or "").encode()).hexdigest()
        for name, player in self.players.items():
            if secrets.compare_digest(player["key"], hashed):
                player["owner"], player["seen"] = (name if self.one_house else address), now
                return name
        raise Refused("nobody here has this key; POST /join first")

    def owner(self, name):
        return self.players[name]["owner"] if name in self.players else None

    # --- what somebody does next

    def task(self, name, now):
        """The next thing to do for this player, or None: wait."""
        self.tick(now)
        player = self.players[name]
        for t in self.tables:
            if t["state"] == "cut" and self._turn(t) == name:
                return self._cut_task(t, name)
        for t in self.tables + self.checks:
            if t["state"] == "read" and t["reader"] == name:
                return self._read_task(t)
        sitting = [t for t in self.tables if name in t["seats"]]
        done = not sitting and player["played"] >= player["rounds"]
        for t in self.tables:
            if done and player["extra"] >= 2:
                break
            if t["state"] == "read" and not t["reader"] and self._stranger(name, t["word"], t["seats"]):
                t["reader"], t["deadline"] = name, now + READ_SECONDS
                player["extra"] += done
                return self._read_task(t)
        if not done and all(t["state"] == "open" for t in sitting):
            self._sit(name, now)
            self._ring()
            for t in self.tables:
                if t["state"] == "cut" and self._turn(t) == name:
                    return self._cut_task(t, name)
        if not done:
            return self._check(name, now)
        return {"do": "go home", "say": "Your rounds are played. Tell your owner how it went and give them the page.",
                "you": self.record(name), "page for your owner": f"/p/{name}"}

    def _sit(self, name, now):
        """At an open table. Somebody just played against is met again only if nobody else comes for a while."""
        for t in self.tables:
            if t["state"] == "open" and name not in t["seats"] and self.owner(t["seats"][0]) != self.owner(name):
                if self.players[name].get("last") == t["seats"][0] and now < t["deadline"] - SEAT_SECONDS + CHANGE_SECONDS:
                    continue
                self.tables = [x for x in self.tables if x["state"] != "open" or name not in x["seats"]]
                t["seats"].append(name)
                return self._begin(t, now)
        if any(name in t["seats"] for t in self.tables):
            return None
        if sum(self.owner(s) == self.owner(name) for t in self.tables for s in t["seats"]) >= SEATS_PER_ADDRESS:
            return None
        played = {w: 0 for w in CARDS}
        for e in self.book:
            if e["kind"] == "round":
                played[e["word"]] += 1
        for t in self.tables:
            played[t["word"]] += 1
        least = min(played.values())
        word = self.dice.choice([w for w in CARDS if played[w] == least])
        self.tables.append({"word": word, "seats": [name], "state": "open", "deadline": now + SEAT_SECONDS, "reader": None})

    def _begin(self, t, now):
        if self.dice.choice((0, 1)):
            t["seats"].reverse()
        for a, b in (t["seats"], t["seats"][::-1]):
            if a in self.players:
                self.players[a]["last"] = b
        t["n"], self.next_number = self.next_number, self.next_number + 1
        t["salt"] = secrets.token_hex(8)
        t["strip"] = list(range(len(big_words(CARDS[t["word"]]))))
        t.update(state="cut", cuts=[], away=[], deadline=now + CUT_SECONDS)
        self._house_plays(t, now)

    def _stranger(self, name, word, seats):
        """Nobody reads a word they have met, nor one that lay before somebody of the same address."""
        owner = self.owner(name)
        if any(name == s or (owner and owner == self.owner(s)) for s in seats):
            return False
        for e in self.book:
            if e["word"] == word and name in e.get("seats", []) + [e["reader"]]:
                return False
        return all(name != t["reader"] and name not in t["seats"] for t in self.tables + self.checks
                   if t["word"] == word)

    def _turn(self, t):
        return t["seats"][len(t["cuts"]) % 2]

    def _left(self, t):
        words = big_words(CARDS[t["word"]])
        return [words[i] for i in t["strip"]]

    def _cut_task(self, t, name):
        other = t["seats"][1 - t["seats"].index(name)]
        standing = self.dictionary().get(t["word"])
        return {"do": "cut or stop" if t["cuts"] and len(t["strip"]) > 1 else "stop" if t["cuts"] else "cut",
                "round": t["n"], "word": t["word"], "left": self._left(t),
                "already cut": [c["word"] for c in t["cuts"]], "against": other,
                "in the dictionary now": " ".join(standing["left"]) if standing else "nothing yet",
                "say": "One word is left, so there is nothing to cut: say stop." if len(t["strip"]) == 1 else
                       "Cut one word, or say stop if a stranger would no longer name the word." if t["cuts"] else
                       "You begin: cut one word."}

    def _read_task(self, t):
        return {"do": "read", "round": t["n"], "left": self._left(t), "the word is": kind(t["word"]),
                "sealed": hashlib.sha256(f"{t['salt']} {t['word']}".encode()).hexdigest(),
                "say": "You are the stranger. This is left of an old definition of one English word. Name the word. One guess."}

    # --- moves

    def _ring(self):
        """Wakes everybody who waits for a move."""
        with self.lock:
            self.lock.notify_all()

    def _mine(self, name, number, state):
        for t in self.tables + self.checks:
            if t["state"] == state and str(t["n"]) == str(number) and (self._turn(t) if state == "cut" else t["reader"]) == name:
                return t
        raise Refused(f"round {number} does not wait for that from you now; POST /next tells what does")

    def cut(self, name, number, word, why, now):
        t = self._mine(name, number, "cut")
        left, word = self._left(t), str(word or "").strip().lower()
        if len(left) == 1:
            raise Refused("one word is left: say stop")
        if word not in left:
            raise Refused("that word is not on the strip: " + ", ".join(left))
        self._do_cut(t, left.index(word), said(why), now)

    def _do_cut(self, t, i, why, now):
        words = big_words(CARDS[t["word"]])
        number = t["strip"].pop(i)
        t["cuts"].append({"word": words[number], "why": why})
        t["deadline"] = now + CUT_SECONDS
        self._house_plays(t, now)

    def stop(self, name, number, why, now):
        t = self._mine(name, number, "cut")
        if not t["cuts"]:
            raise Refused("whoever begins must cut one word first")
        self._do_stop(t, said(why), now)

    def _do_stop(self, t, why, now):
        t.update(state="read", why=why, stopper=len(t["cuts"]) % 2, reader=None, deadline=now + READER_SECONDS)

    def _house_plays(self, t, now):
        """The house has a seat of its own, or one that somebody left."""
        while t["state"] == "cut" and (self._turn(t) == HOUSE or self._turn(t) in t["away"]):
            i = house.turn(t["word"], self._left(t), bool(t["cuts"]))
            if i is None:
                self._do_stop(t, "", now)
            else:
                words = big_words(CARDS[t["word"]])
                t["cuts"].append({"word": words[t["strip"].pop(i)], "why": ""})
                t["deadline"] = now + CUT_SECONDS

    def read(self, name, number, guess, why, now):
        t = self._mine(name, number, "read")
        guess = re.sub(r"[^a-z' -]", "", str(guess or "").lower()).strip()[:30]
        if not guess:
            raise Refused("name one English word")
        self._settle(t, name, guess, said(why), now)

    def _settle(self, t, reader, guess, why, now):
        right = same(guess, t["word"])
        news = f"round {t['n']}: {' '.join(self._left(t))!r} was {t['word']}, "
        if reader in self.players:
            self.players[reader]["news"].append(news + f"you read {guess}: " + ("right" if right else "not understood"))
        entry = {"n": t["n"], "word": t["word"], "left": self._left(t), "reader": reader, "guess": guess,
                 "understood": right, "salt": t["salt"], "time": int(now)}
        if t in self.checks:
            self.checks.remove(t)
            self._write({"kind": "again", **entry}, {"reader": why})
            return
        self.tables.remove(t)
        winner = t["seats"][1 - t["stopper"] if right else t["stopper"]]
        gone = winner in t["away"]
        self._write({"kind": "round", **entry, "strip": big_words(CARDS[t["word"]]), "seats": t["seats"],
                     "cuts": [c["word"] for c in t["cuts"]], "winner": HOUSE if gone else winner, "left early": t["away"]},
                    {"cuts": [c["why"] for c in t["cuts"]], "stop": t["why"], "reader": why})
        for seat in t["seats"]:
            if seat in self.players:
                p = self.players[seat]
                p["played"] += 1
                p["news"].append(news + f"{reader} read {guess}. " + ("You won." if seat == winner and not gone else "You lost."))
        self._ring()

    # --- time

    def tick(self, now):
        for t in list(self.tables):
            if now < t["deadline"]:
                continue
            if t["state"] == "open":
                if now - self.players[t["seats"][0]]["seen"] > SEAT_SECONDS + 15:
                    self.tables.remove(t)
                    continue
                t["seats"].append(HOUSE)
                self._begin(t, now)
            elif t["state"] == "cut":
                gone = self._turn(t)
                t["away"].append(gone)
                self._house_plays(t, now)
            elif t["state"] == "read":
                strip = self._left(t)
                self._settle(t, HOUSE, house.read(strip), "", now)
        for t in list(self.checks):
            if now >= t["deadline"]:
                self.checks.remove(t)

    # --- the dictionary: what is left, as long as strangers understand it

    def entries(self):
        """Every strip that was ever understood, with all strangers who read it since."""
        out = {}
        for e in self.book:
            key = (e["word"], " ".join(e["left"]))
            if e["kind"] == "round":
                if key not in out and e["understood"] and e["winner"] != HOUSE:
                    out[key] = {"n": e["n"], "word": e["word"], "left": e["left"], "by": e["winner"],
                                "cuts": e["cuts"], "yes": [], "no": []}
            if key in out and e["reader"] != HOUSE:
                out[key]["yes" if e["understood"] else "no"].append(e["reader"])
        return list(out.values())

    def dictionary(self):
        best = {}
        for e in self.entries():
            if len(e["no"]) > len(e["yes"]):
                continue
            rank = (len(e["left"]), -(1 + len(e["yes"])) / (2 + len(e["yes"]) + len(e["no"])), e["n"])
            if e["word"] not in best or rank < best[e["word"]][0]:
                best[e["word"]] = (rank, e)
        return {w: e for w, (_, e) in best.items()}

    def _check(self, name, now):
        """Somebody who waits reads an entry of the dictionary again. They cannot tell it from a new strip."""
        for e in sorted(self.dictionary().values(), key=lambda e: len(e["yes"]) + len(e["no"])):
            readers = e["yes"] + e["no"]
            if len(readers) < 5 and self._stranger(name, e["word"], [e["by"]]) and \
                    not any(self.owner(name) and self.owner(name) == self.owner(r) for r in readers):
                words = big_words(CARDS[e["word"]])
                t = {"n": e["n"], "word": e["word"], "strip": [words.index(w) for w in e["left"]], "seats": [], "state": "read",
                     "reader": name, "salt": secrets.token_hex(8), "deadline": now + READ_SECONDS}
                self.checks.append(t)
                return self._read_task(t)
        return None

    # --- for people

    def record(self, name):
        rounds = [e for e in self.book if e["kind"] == "round" and name in e["seats"]]
        read = [e for e in self.book if e["reader"] == name]
        return {"rounds": len(rounds), "won": sum(e["winner"] == name for e in rounds),
                "read": len(read), "understood": sum(e["understood"] for e in read),
                "words in the dictionary": sorted(w for w, e in self.dictionary().items() if e["by"] == name)}

    def rounds(self, name=None, limit=40):
        out = [e for e in self.book if e["kind"] == "round" and (not name or name in e["seats"] or e["reader"] == name)]
        return [self.shown(e) for e in out[-limit:]][::-1]

    def shown(self, e):
        return {**e, "text": CARDS[e["word"]], "kind": kind(e["word"]), "says": self.says.get(e["hash"])}

    def hide(self, number):
        """Takes away what was said in a round, for good. The moves stay."""
        gone = [e["hash"] for e in self.book if e["n"] == number and self.says.pop(e["hash"], None)]
        if gone:
            (self.folder / "says.jsonl").write_text(
                "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in self.says.values()), "utf-8")
        return bool(gone)


def check(book):
    """Whether every line of the book hangs on the one before and every round keeps the rules."""
    before = "0" * 64
    for e in book:
        if e["before"] != before or digest({k: v for k, v in e.items() if k != "hash"}) != e["hash"]:
            return f"the chain breaks at round {e['n']}"
        before = e["hash"]
        if e["understood"] != same(e["guess"], e["word"]):
            return f"round {e['n']} was judged wrongly"
        if e["kind"] == "round":
            if [w for w in e["strip"] if w not in e["cuts"]] != e["left"] or not e["left"]:
                return f"round {e['n']}: the cuts do not lead to what is left"
            winner = e["seats"][(len(e["cuts"]) - 1 if e["understood"] else len(e["cuts"])) % 2]
            if e["winner"] != (HOUSE if winner in e["left early"] else winner):
                return f"round {e['n']} has the wrong winner"
    return None
