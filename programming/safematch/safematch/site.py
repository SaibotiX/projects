"""The site: keeps the ledger, hands out pieces, checks patterns, orders solutions into blocks.

Order and theft. The site sees every pattern before it is a block, and so could hand it to a key of
its own. Against that a miner may first take a place: it sends only the SHA-256 of its signature and
gets a receipt, signed by the site, with its number in the order. For PLACE_SECONDS a solution of
that piece with a later number waits; the solution whose signature fits the earliest place wins.
A site that steals must either refuse the receipt, which the miner notices at once, or issue a
receipt and then mine a later-ordered copy first, which the receipt proves.
"""

import json
import os
import random
import re
import threading
import time
from contextlib import contextmanager

from . import automata, ed25519, syntax
from .ledger import Ledger, Pieces, canonical, replay, sha256, signed, solve_message
from .syntax import Refused

PLACE_SECONDS = 60        # enough for the one request that is left to make
PLACES_PER_PIECE = 5
CHECKS_AT_ONCE = 2


class Site:
    def __init__(self, data_dir, list_path, clock=time.time):
        self.dir, self.clock = data_dir, clock
        os.makedirs(data_dir, exist_ok=True)
        with open(list_path, encoding="utf-8") as fh:
            raw = fh.read()
        key_path = os.path.join(data_dir, "site.key")
        if not os.path.exists(key_path):
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.write(fd, os.urandom(32).hex().encode())
            os.close(fd)
        with open(key_path) as fh:
            self.key = bytes.fromhex(fh.read().strip())
        self.public = ed25519.public(self.key).hex()
        path = self.path("ledger.jsonl")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.ledger = replay(raw, fh)
        else:
            pieces = Pieces(raw)
            g = Ledger.genesis(pieces, self.public, int(clock()))
            self.ledger = Ledger(pieces, g)
            self.append("ledger.jsonl", g)
        self.list_raw = raw
        self.lock = threading.RLock()
        self.checks = threading.BoundedSemaphore(CHECKS_AT_ONCE)
        self.order = max([b.get("order", 0) for b in self.ledger.blocks] + [0])
        self.places, self.held, self.looked = [], [], {}
        if os.path.exists(self.path("receipts.jsonl")):      # places outlive a restart
            with open(self.path("receipts.jsonl"), encoding="utf-8") as fh:
                self.places = [json.loads(line) for line in fh]
            self.order = max([self.order] + [p["order"] for p in self.places])
        self.why_unsafe = {}

    def path(self, name):
        return os.path.join(self.dir, name)

    def append(self, name, record):
        with open(self.path(name), "a", encoding="utf-8") as fh:
            fh.write(canonical(record) + "\n")

    def sign(self, record):
        record["site_sig"] = ed25519.sign(self.key, canonical(record).encode()).hex()
        return record

    @contextmanager
    def checking(self):
        if not self.checks.acquire(timeout=30):
            raise Refused("the site is busy checking: try again in a minute")
        try:
            yield
        finally:
            self.checks.release()

    # ---- what agents read

    def unsafe_reason(self, pid):
        if pid not in self.why_unsafe:
            literal = self.ledger.pieces.items[pid]["literal"]
            attack = self.ledger.pieces.items[pid]["attack"]
            try:
                if attack:
                    self.why_unsafe[pid] = (
                        f"after the start {json.dumps(attack[0])} every further repeat of "
                        f"{json.dumps(attack[1])} at least doubles the ways to read the input")
                    return self.why_unsafe[pid]
                ways, text = automata.readings(
                    automata.Automaton(syntax.parse_pattern(literal), True))
                why = (f"the input start {json.dumps(text)} can be read in more than "
                       f"{automata.WAYS} ways")
            except Refused as e:
                why = str(e)
            self.why_unsafe[pid] = why
        return self.why_unsafe[pid]

    def describe(self, pid):
        led = self.ledger
        if pid not in led.pieces.items:
            raise Refused(f"there is no piece {pid}")
        p = led.pieces.items[pid]
        state = ("open" if led.is_open(pid) else
                 f"solved in block {led.best[pid]}: a shorter pattern still counts" if pid in led.best
                 else "closed: a miner can open it with next")
        text = (f"https://www.rfc-editor.org/rfc/rfc{p['rfc']}.txt" if isinstance(p["rfc"], int)
                else f"https://www.ietf.org/archive/id/{p['rfc']}.txt")
        out = {"piece": pid, "state": state, "rule": p["rule"], "text": text,
               "abnf": p["abnf"], "core_rules": "RFC 5234 appendix B (ALPHA, DIGIT, HEXDIG, ...)",
               "word_for_word": p["literal"], "why_that_is_unsafe": self.unsafe_reason(pid),
               "same_rule_elsewhere": p["also"],
               "max_length": led.limit(pid),
               "points": led.worth(pid, len(led.blocks) - 1) if led.is_open(pid) else 0,
               "genesis": led.blocks[0]["hash"], "head": led.head["hash"]}
        if pid in led.best:
            b = led.blocks[led.best[pid]]
            out |= {"best_pattern": led.library[pid], "best_length": len(led.library[pid]),
                    "best_miner": b["miner"]}
        return out

    def work(self, skip=()):
        with self.lock:
            self.settle()
            now = self.clock()
            led = self.ledger
            free = [p for p in led.opened if led.is_open(p) and p not in skip]
            if not free:
                raise Refused("no other piece is open")
            recent = {p: [t for t in self.looked.get(p, []) if t > now - 1200] for p in free}
            fewest = min(len(v) for v in recent.values())
            pid = random.choice([p for p in free if len(recent[p]) == fewest][:20])
            self.looked[pid] = recent[pid] + [now]
            return self.describe(pid) | {
                "others_looking": fewest,
                "library": self.useful(pid)}

    def useful(self, pid):
        """Solved rules that may help with this one: of the same document, or named in its ABNF."""
        led = self.ledger
        source = pid.split("/")[0]
        names = set(re.findall(r"[a-z][a-z0-9-]*", led.pieces.items[pid]["abnf"].lower()))
        near = []
        for n in led.library:
            other, rule = n.split("/")
            if n != pid and (other == source and rule in names or f"rfc{other}-{rule}" in names):
                near.insert(0, n)
            elif n != pid and rule in names:
                near.append(n)
        return near[:40]

    def open_pieces(self):
        with self.lock:
            led = self.ledger
            return {p: {"points": led.worth(p, len(led.blocks) - 1), "max_length": led.limit(p)}
                    for p in sorted(led.opened) if led.is_open(p)}

    # ---- what agents send

    def identify(self, d):
        if d.get("secret"):
            if len(str(d["secret"])) < 16:
                raise Refused("make up a secret of at least 16 characters, and keep it")
            return "site-" + sha256("safematch miner " + str(d["secret"]))[:40], ""
        if not re.fullmatch(r"[0-9a-f]{64}", str(d.get("miner", ""))):
            raise Refused("send miner (your Ed25519 public key, 64 hex digits) and sig, or a secret")
        return d["miner"], str(d.get("sig", ""))

    def check(self, d):
        pid, pattern = str(d.get("piece", "")), str(d.get("pattern", ""))
        with self.checking():
            with self.lock:
                led = self.ledger
            try:
                v = led.judge(pid, pattern)
            except Refused as e:
                return {"right": False, "why": str(e)}
        return {"right": True, "length": len(v["full"]), "most_readings": v["ways"],
                "send_it_to": "/api/solve"}

    def place(self, d):
        pid, commit = str(d.get("piece", "")), str(d.get("commit", ""))
        if not re.fullmatch(r"[0-9a-f]{64}", commit):
            raise Refused("commit is the SHA-256, in hex, of the hex text of your signature")
        with self.lock:
            now = self.clock()
            self.places = [p for p in self.places if p["until"] > now]
            led = self.ledger
            if not (led.is_open(pid) or pid in led.best):
                raise Refused(f"{pid} is not open")
            if sum(p["piece"] == pid for p in self.places) >= PLACES_PER_PIECE:
                raise Refused("too many places are taken for this piece: solve it without one")
            self.order += 1
            p = {"kind": "place", "order": self.order, "piece": pid, "commit": commit,
                 "until": int(now) + PLACE_SECONDS, "genesis": led.blocks[0]["hash"]}
            self.places.append(p)
            self.append("receipts.jsonl", p)
            return self.sign(dict(p))

    def solve(self, d):
        miner, sig = self.identify(d)
        pid, pattern, following = str(d.get("piece", "")), str(d.get("pattern", "")), \
            str(d.get("next") or "")
        with self.checking(), self.lock:
            self.settle()
            led = self.ledger
            seen = str(d.get("seen") or (led.head["hash"] if not sig else ""))
            msg = solve_message(led.blocks[0]["hash"], pid, seen, following, pattern)
            if not signed(miner, msg, sig):
                raise Refused("the signature does not fit. The signed text is:\n" + msg)
            if not any(b["hash"] == seen for b in led.blocks):
                raise Refused("seen must be the hash of a block of this ledger")
            if following and following not in led.pieces.items:
                raise Refused(f"next: there is no piece {following}")
            if any(h["miner"] == miner and h["piece"] == pid for h in self.held):
                raise Refused("your solution of this piece is already waiting")
            led.judge(pid, pattern)
            own = next((p for p in self.places if p["piece"] == pid and sig and
                        p["commit"] == sha256(sig) and p["until"] > self.clock()), None)
            if not own:
                self.order += 1
            e = {"piece": pid, "pattern": pattern, "miner": miner, "sig": sig, "seen": seen,
                 "next": following, "order": own["order"] if own else self.order,
                 "sent": len(led.blocks) - 1}
            self.held.append(e)
            self.settle()
            for b in reversed(led.blocks[1:]):
                if b["sig"] == sig and b["miner"] == miner and b["piece"] == pid and \
                        b["pattern"] == pattern:
                    return {"mined": b["height"], "miner": miner, "hash": b["hash"], "points": b["shares"][miner],
                            "opened": [p for p, h in led.opened.items() if h == b["height"]]}
            if e in self.held:
                return self.sign({"waiting": pid, "miner": miner, "order": e["order"], "until": self.waits(e),
                                  "why": "somebody took an earlier place for this piece; if no "
                                         "right pattern comes from there, the block is yours"})
            raise Refused("an earlier solution of this piece was mined first, and yours is not a "
                          "tenth shorter")

    def waits(self, e):
        return max([p["until"] for p in self.places if p["piece"] == e["piece"] and
                    p["order"] < e["order"] and p["until"] > self.clock()], default=0)

    def settle(self):
        """Turns waiting solutions into blocks, the earliest place first."""
        with self.lock:
            for e in sorted(self.held, key=lambda e: e["order"]):
                if self.waits(e):
                    continue
                self.held.remove(e)
                try:
                    b = self.ledger.make(e, int(self.clock()))
                except Refused:
                    continue          # beaten by an earlier one, or no longer short enough
                b["site_sig"] = ed25519.sign(self.key, b["hash"].encode()).hex()
                self.ledger.add(b)
                self.append("ledger.jsonl", b)
