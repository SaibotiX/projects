"""One site: keeps the ledger, pairs up strangers, and passes lines between them."""

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

from . import ed25519
from . import tongue as tg
from .ledger import (LISTENERS, Ledger, Refused, Seeds, body_hash, canonical, digest, heard_text, rules, say_text,
                     signed, thread)
from .lexicon import LANGUAGES, ORDER, TOWNS
from .town import SLOTS

SPEAK_LEASE, LISTEN_LEASE = 300, 240      # seconds until a silent agent's place goes to another
MAX_WAIT = 25
OWN_TALKS = 2                              # talks one miner may have running
TRIES = 3                                  # wrong answers of one side until a talk is lost
FIRST_TOWNS, TALKS_PER_TOWN = 2, 20        # towns that are open at the start, talks until the next opens
HOUSE_TALKS = 4                            # talks all miners of one network address may have running
FAULTS, FAULT_MEMORY = 5, 3600             # faults of one address until it has to pause, seconds until one is forgotten
STALE = {"talk": 3600, "listen": 86400}    # seconds without a step until a talk is dropped and its residents are free
STRIKES, MAX_MISHEARD = 3, 5               # listeners who may fail before a talk is lost
BAD_EAR = 3                                # a miner so many wrong answers in the red listens no more
chance = secrets.SystemRandom()


class Site:
    def __init__(self, folder, one_house=False):
        self.folder, self.one_house = Path(folder), one_house      # one_house: everybody may sit behind one address
        self.folder.mkdir(parents=True, exist_ok=True)
        key = self.folder / "site.key"
        if not key.exists():
            with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(secrets.token_hex(32) + "\n" + secrets.token_hex(32))
        self.key, master = (bytes.fromhex(x) for x in key.read_text().split())
        self.seeds = Seeds(master.hex())
        self.lock = threading.Condition(threading.RLock())
        path = self.folder / "ledger.jsonl"
        if not path.exists():
            first = {"height": 0, "kind": "overheard", "prev": "0" * 64, "time": int(time.time()), "rules": rules(),
                     "seeds": self.seeds.root, "site": ed25519.public(self.key).hex()}
            self._write(self._sealed(first))
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        self.ledger = Ledger(rows[0])
        for row in rows[1:]:
            self.ledger.add(row)
        # Talks under way, bound keys, ears: what is not in the ledger yet but must survive a restart.
        state = self.folder / "waiting.json"
        kept = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
        self.next, self.keys = kept.get("next", 0), kept.get("keys", {})
        self.ears, self.lost = kept.get("ears", {}), kept.get("lost", 0)
        self.faults = {}               # by house; forgotten at a restart
        self.talks = {}
        for t in kept.get("talks", []):
            if t["n"] not in self.ledger.used:
                try:
                    self._dress(t)
                except Refused:
                    self.lost += 1

    # -- storage ----------------------------------------------------------------------------------

    def _sealed(self, block):
        block["hash"] = body_hash(block)
        block["sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
        return block

    def _write(self, block):
        with open(self.folder / "ledger.jsonl", "a", encoding="utf-8") as f:
            f.write(canonical(block) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def _keep(self):
        bare = [{k: v for k, v in t.items() if not k.startswith("_")} for t in self.talks.values()]
        temporary = self.folder / "waiting.new"
        temporary.write_text(canonical({"next": self.next, "keys": self.keys, "ears": self.ears, "lost": self.lost,
                                        "talks": bare}), encoding="utf-8")
        temporary.replace(self.folder / "waiting.json")
        self.lock.notify_all()

    def _dress(self, t):
        """Adds to a stored talk what follows from it."""
        t["_town"], t["_s"] = self.ledger.situation(t["lang"], t["opened"], self.seeds.seed(t["n"]), t["busy"])
        t["_options"] = t["_town"].options(t["_s"])
        t["_free"] = t["_town"].free_words(t["_s"], t["_options"])
        t["_right"] = digest(canonical(t["_s"]["truth"]))
        self.talks[t["n"]] = t

    # -- who is there -----------------------------------------------------------------------------

    def miner(self, d):
        secret = d.get("secret")
        if not isinstance(secret, str) or not 16 <= len(secret) <= 200:
            raise Refused('add "secret": a random text of 16 to 200 characters that you make up and keep')
        name = "site-" + hmac.new(self.key, secret.encode(), hashlib.sha256).hexdigest()[:32]
        return self.keys.get(name, name)

    def house(self, address):
        """A mark for the network address of a miner. Secrets are free, addresses less so: whoever comes
        from one address counts as one owner. Only the mark is kept, and only while a talk is under way."""
        return hmac.new(self.key, b"house " + address.encode(), hashlib.sha256).hexdigest()[:16]

    def _fault(self, house):
        """Remembers what ruined a talk or left it: a wrong guess is human, a row of them is not."""
        self.faults[house] = [*self._recent(house), time.time()]

    def _recent(self, house):
        return [x for x in self.faults.get(house, []) if time.time() - x < FAULT_MEMORY]

    def _neighbour(self, t, me, house):
        """Whether somebody else from the same house has a part in this talk."""
        return not self.one_house and any(h == house for m, h in t["houses"].items() if m != me)

    def bind(self, d, address=""):
        """Ties a secret to an Ed25519 key, so that blocks no longer rest on the word of the site."""
        with self.lock:
            name = self.miner(d)
            key, text = d.get("miner"), f"overheard key\n{self.ledger.genesis}\n{digest(d['secret'])}"
            if not isinstance(key, str) or len(key) != 64 or key != key.lower() or not signed(key, text, d.get("sig")):
                raise Refused(f"the signature does not fit; sign these lines with your Ed25519 key: {text!r}")
            if not name.startswith("site-") or any(name in (t["miner"] for t in talk["turns"]) for talk in self.talks.values()):
                raise Refused("this secret has a key or is in a talk already; make up a new secret for this key")
            self.keys[name] = key
            self._keep()
            return {"miner": key, "genesis": self.ledger.genesis}

    # -- pieces of work ---------------------------------------------------------------------------

    def _misunderstood(self, t):
        """A failure counts fully only from listeners who understood another talk, be it later.
        All secrets of one house together fail once: _choose() gives a house one ear in a talk."""
        return sum(self.ears[m][0] > 0 for m in t["misheard"]) >= STRIKES or len(t["misheard"]) >= MAX_MISHEARD

    def _tidy(self):
        now, changed = time.time(), False
        for t in list(self.talks.values()):
            if self._misunderstood(t):
                self._lose(t, "strangers did not understand it")
            elif now - t["since"] > STALE[t["stage"]]:
                self._lose(t, "nobody went on with it")
            elif t["stage"] == "talk":
                role = "ab"[len(t["turns"]) % 2]
                if t[role] and now - t["since"] > SPEAK_LEASE:
                    self._fault(t["houses"][t[role]])
                    t[role], changed = None, True
            else:
                gone = [m for m, until in t["listening"].items() if until < now]
                for m in gone:
                    del t["listening"][m]
                changed |= bool(gone)
        if changed:
            self._keep()

    @staticmethod
    def _voices(t, role=None):
        return {x["miner"] for x in t["turns"] if role in (None, x["role"])} | {t[r] for r in (role or "ab") if t[r]}

    def open_towns(self):
        return ORDER[:FIRST_TOWNS + (len(self.ledger.blocks) - 1) // TALKS_PER_TOWN]

    def _choose(self, me, house, lang, last=False):
        turn = lambda t: "ab"[len(t["turns"]) % 2]
        talks = [t for t in self.talks.values() if not lang or t["lang"] == lang]
        mine = [t for t in self.talks.values() if t["stage"] == "talk" and me in (t["a"], t["b"])]
        for t in mine:
            if t[turn(t)] == me:
                return t
        for t in self.talks.values():
            if me in t.get("listening", {}):
                return t
        if not self.one_house and len(self._recent(house)) >= FAULTS:
            return None
        ear = self.ears.get(me, [0, 0])
        if ear[1] - ear[0] < BAD_EAR:
            listen = [t for t in talks if t["stage"] == "listen" and not self._neighbour(t, me, house) and me not in self._voices(t)
                      and me not in t["misheard"] and me not in (h["miner"] for h in t["heard"])
                      and len(t["listening"]) + len(t["heard"]) < LISTENERS]
            if listen:
                t = chance.choice(listen)
                t["listening"][me], t["houses"][me] = time.time() + LISTEN_LEASE, house
                self._keep()
                return t
        family = [t for t in self.talks.values() if t["stage"] == "talk" and house in t["houses"].values()]
        if last or len(mine) >= OWN_TALKS or not self.one_house and len(family) >= HOUSE_TALKS:
            return None
        join = [t for t in talks if t["stage"] == "talk" and not t[turn(t)] and not self._neighbour(t, me, house) and me not in t.get("left", [])
                and me not in self._voices(t, "ba"[len(t["turns"]) % 2])]
        if join:
            t = chance.choice(join)
            t[turn(t)], t["since"], t["houses"][me] = me, time.time(), house
            self._keep()
            return t
        return self._open(me, house, [lang] if lang else self.open_towns())

    def _open(self, me, house, langs):
        running = {x: [t for t in self.talks.values() if t["lang"] == x] for x in langs}
        for lang in sorted(langs, key=lambda x: (len(running[x]), chance.random())):
            busy = sorted({p for t in running[lang] for p in [t["_s"]["a"], t["_s"]["b"]]
                           + [t["_s"][k] for k in ("thing", "thing2") if k in t["_s"]]})
            t = {"n": self.next, "lang": lang, "opened": self.ledger.towns[lang].talks, "busy": busy, "stage": "talk",
                 "a": me, "b": None, "since": time.time(), "turns": [], "wrong": {"a": 0, "b": 0}, "found": [],
                 "heard": [], "listening": {}, "misheard": [], "houses": {me: house}}
            try:
                self._dress(t)
            except Refused:
                continue
            self.next += 1
            self._keep()
            return t
        return None

    def work(self, d, address=""):
        """The next piece for this miner: a line to say, a talk to listen to, or a short wait."""
        lang = d.get("lang")
        if lang is not None and lang not in self.open_towns():
            raise Refused(f"open towns are: {', '.join(self.open_towns())}")
        until = time.time() + self._patience(d)
        with self.lock:
            me = self.miner(d)
            while True:
                self._tidy()
                t = self._choose(me, self.house(address), lang, bool(d.get("wind down")))
                if t or time.time() >= until:
                    break
                self.lock.wait(max(0.05, min(5, until - time.time())))
            if not t:
                return {"piece": "wait", "why": "your partners are thinking, or nobody from another network address is here, or too many talks failed "
                        "or were left by your address within an hour; ask again", **self._score(me)}
            return self._piece(t, me)

    @staticmethod
    def _patience(d):
        wait = d.get("wait", MAX_WAIT)
        return min(MAX_WAIT, max(0, wait)) if isinstance(wait, (int, float)) else MAX_WAIT

    def _score(self, me):
        mine = [t for t in self.talks.values() if me in (t["a"], t["b"])]
        return {"you": {"shares": self.ledger.shares[me], "talks you spoke in that became blocks": self.ledger.spoken[me],
                        "moved in because of you": [f"{p['name']} {p['family']}, {p['job']}, in {TOWNS[town.lang]}"
                                                    for town in self.ledger.towns.values() for p in town.people.values() if p["miner"] == me],
                        "finished, wait for listeners": [t["n"] for t in mine if t["stage"] == "listen"],
                        "still running": [t["n"] for t in mine if t["stage"] == "talk"]}}

    def _piece(self, t, me):
        s, town = t["_s"], t["_town"]
        lines = [f"{town.name(s[x['role']])}: {x['line']}" for x in t["turns"]]
        common = {"talk": t["n"], "language": LANGUAGES[t["lang"]], "town": t["lang"], "lines so far": lines,
                  "link": thread(self.ledger.genesis, t["n"], t["turns"])[-1]}
        possible = {k: v for k, v in t["_options"].items() if not k.endswith("2")}      # who2 is chosen like who
        if t["stage"] == "listen":
            where, strange = self.ledger.slipped(self.seeds.seed(t["n"]), me, t["turns"], t["lang"], t["opened"])
            common["lines so far"] = [f"{i}. {x}{' ' + strange if i == where else ''}" for i, x in enumerate(lines, 1)]
            return {"piece": "listen", **common, "question": town.question(s),
                    "slip": "one sentence from elsewhere was put at the end of one line: which line, by its number? "
                            "0 if many lines hold sentences that have nothing to do with each other",
                    "answer needs": [*SLOTS[s["kind"]], "slip"],
                    "possible answers": possible, **self._score(me)}
        role = "ab"[len(t["turns"]) % 2]
        return {"piece": "say", **common, "sheet": town.sheet(s, role), "level": s["level"],
                "level means": f"use the {tg.LEVELS[s['level']]} commonest word forms, at most {tg.MAX_STRANGE} others in a line",
                "answer needs": list(SLOTS[s["kind"]]), "possible answers": possible,
                "you have answered right": role in t["found"], "the other has answered right": "ba"["ab".index(role)] in t["found"],
                "lines left": tg.MAX_TURNS - len(t["turns"]), "a talk needs": f"{tg.MIN_TURNS} lines and {tg.MIN_TALK} words at least", **self._score(me)}

    # -- talking ----------------------------------------------------------------------------------

    def _talk(self, d):
        n = d.get("talk")
        t = self.talks.get(n) if isinstance(n, int) else None
        if not t:
            raise Refused("there is no such talk under way; ask /work for a piece")
        return t

    def _answer(self, t, answer, listener=False):
        """An answer in its one spelling."""
        slots = [*SLOTS[t["_s"]["kind"]], *["slip"][:listener]]
        if not isinstance(answer, dict) or set(answer) != set(slots):
            raise Refused(f"the answer is an object with exactly these keys: {', '.join(slots)}")
        clean = {}
        for slot in slots:
            possible = t["_options"][slot] if slot != "slip" else range(len(t["turns"]) + 1)
            fit = [code for code in possible if str(code) == str(answer[slot]).strip().lower()]
            if not fit:
                raise Refused(f"{slot}: {answer[slot]!r} is not among the possible answers, take one of: "
                              + ", ".join(map(str, possible)))
            clean[slot] = fit[0]
        return clean

    def leave(self, d, address=""):
        """Gives a place in a talk to somebody else, for instance when the partner speaks nonsense."""
        with self.lock:
            me, t = self.miner(d), self._talk(d)
            if t["stage"] != "talk" or me not in (t["a"], t["b"]):
                raise Refused("you are not a speaker in this talk")
            t["a" if t["a"] == me else "b"] = None
            t["left"] = [*t.get("left", []), me]
            self._keep()
            return {"left": True, "next": "ask /work for another piece"}

    def _judge_line(self, t, line):
        # A stray space would show listeners where the strange sentence was put.
        spaces = isinstance(line, str) and line != " ".join(line.split()) and "a line has single spaces only, none at its ends"
        why = tg.bad_line(line) or spaces or tg.judge_line(t["lang"], t["_s"]["level"], line, t["_free"]) \
            or tg.judge_words(t["lang"], [x["line"] for x in t["turns"]] + [line], t["_free"],
                              self.ledger.heard[t["lang"]], t["opened"])
        if not why:
            before = {run for x in t["turns"] for run in tg.runs(x["line"])}
            mine = tg.runs(line)
            if len(mine) > 3 and sum(r in before for r in mine) > len(mine) / 2:
                why = "that was said in this talk before; take up what the other said"
        if why:
            raise Refused(why)

    def check(self, d, address=""):
        """Whether a line would be accepted; nothing is said."""
        with self.lock:
            me, t = self.miner(d), self._talk(d)
            if me not in (t["a"], t["b"]):
                raise Refused("you are not a speaker in this talk")
            self._judge_line(t, d.get("line"))
            return {"fine": True}

    def say(self, d, address=""):
        until = time.time() + self._patience(d)
        with self.lock:
            me, t = self.miner(d), self._talk(d)
            role = "ab"[len(t["turns"]) % 2]
            if t["stage"] != "talk" or t[role] != me:
                raise Refused("it is not your turn in this talk; ask /work")
            line, link = d.get("line"), thread(self.ledger.genesis, t["n"], t["turns"])[-1]
            answer = digest(canonical(self._answer(t, d["answer"]))) if d.get("answer") is not None else None
            self._judge_line(t, line)
            sig = d.get("sig") if not me.startswith("site-") else None
            text = say_text(self.ledger.genesis, t["n"], link, line, answer)
            if not signed(me, text, sig):
                raise Refused(f"the signature does not fit; sign these lines: {text!r}")
            t["turns"].append({"role": role, "miner": me, "line": line, "answer": answer, "sig": sig})
            t["since"] = time.time()
            said = {"said": True}
            if answer:
                if answer == t["_right"]:
                    said["answer"] = "right"
                    t["found"] = sorted({*t["found"], role})
                else:
                    said["answer"] = "wrong: something was misunderstood, ask each other again"
                    t["wrong"][role] += 1
            if t["wrong"][role] >= TRIES:
                self._fault(t["houses"][me])
                return self._lose(t, "too many wrong answers")
            if len(t["found"]) == 2:
                lacks = tg.judge_end([x["line"] for x in t["turns"]], t["_s"]["truth"], t["_options"])
                if not lacks:
                    t["stage"] = "listen"
                    self._keep()
                    return {**said, "talk": "finished; two strangers will now listen to it. Ask /work for the next piece"}
                said["still missing"] = lacks
            if len(t["turns"]) >= tg.MAX_TURNS:
                return self._lose(t, "the talk ran out of lines")
            self._keep()
            size = len(t["turns"])
            while time.time() < until and t["n"] in self.talks and t["stage"] == "talk" and len(t["turns"]) == size:
                self.lock.wait(max(0.05, until - time.time()))
            if len(t["turns"]) > size:
                said["reply"] = t["turns"][size]["line"]
            if t["stage"] == "listen":
                said.pop("still missing", None)
                return {**said, "talk": "finished; two strangers will now listen to it. Ask /work for the next piece"}
            if t["n"] in self.talks and len(t["turns"]) == size + 1 and t[role] == me:
                return {**said, "your turn": True, "link": thread(self.ledger.genesis, t["n"], t["turns"])[-1],
                        "the other has answered right": "ba"["ab".index(role)] in t["found"], "lines left": tg.MAX_TURNS - size - 1}
            return {**said, "your turn": False, "next": "ask /work"}

    def _lose(self, t, why):
        del self.talks[t["n"]]
        self.lost += 1
        self._keep()
        return {"talk": f"lost: {why}. It leaves nothing behind; ask /work for another piece"}

    # -- listening --------------------------------------------------------------------------------

    def heard(self, d, address=""):
        with self.lock:
            me, t = self.miner(d), self._talk(d)
            if t["stage"] != "listen" or me not in t["listening"]:
                raise Refused("this talk was not given to you for listening, or your time is over; ask /work")
            answer = self._answer(t, d.get("answer"), listener=True)
            truth = self.ledger.understood(t["_s"], self.seeds.seed(t["n"]), me, t["turns"], t["lang"], t["opened"])
            link, sig = thread(self.ledger.genesis, t["n"], t["turns"])[-1], None
            if not me.startswith("site-"):
                sig, text = d.get("sig"), heard_text(self.ledger.genesis, t["n"], link, digest(canonical(answer)))
                if not signed(me, text, sig):
                    raise Refused(f"the signature does not fit; sign these lines: {text!r}")
            del t["listening"][me]
            ear = self.ears.setdefault(me, [0, 0])
            if answer != truth:
                t["misheard"].append(me)
                t["missed"] = t.get("missed", []) + [[k for k in truth if truth[k] != answer[k]]]
                ear[1] += answer["slip"] != 0      # to say that nothing belongs together is no fault
                if self._misunderstood(t):
                    self._lose(t, "strangers did not understand it")
                self._keep()
                noted = {"noted": "padding"} if answer["slip"] == 0 else {"right": False}
                return {**noted, "next": "ask /work for another piece"}
            ear[0] += 1
            t["heard"].append({"miner": me, "slip": answer["slip"], "sig": sig})
            if len(t["heard"]) < LISTENERS:
                self._keep()
                return {"right": True, "block": "waits for one more listener", "next": "ask /work"}
            return self._seal(t, me)

    def _seal(self, t, me):
        block = self._sealed({
            "height": len(self.ledger.blocks), "prev": self.ledger.head["hash"], "time": int(time.time()), "talk": t["n"],
            "seed": self.seeds.seed(t["n"]), "path": self.seeds.path(t["n"]), "lang": t["lang"], "opened": t["opened"],
            "busy": t["busy"], "turns": t["turns"], "heard": t["heard"]})
        del self.talks[t["n"]]
        try:
            self.ledger.add(block)
        except Refused:
            self.lost += 1
            self._keep()
            raise
        self._write(block)
        for m in t["misheard"]:        # others did understand it
            self._fault(t["houses"][m])
        self._keep()
        return {"right": True, "block": block["height"], "hash": block["hash"], **self._score(me), "next": "ask /work"}
