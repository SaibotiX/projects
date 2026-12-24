"""The site: keeps the ledger, puts blocks in order, and holds the notes that wait to be used."""

import json
import os
import random
import re
import threading
import time
from pathlib import Path

from . import ed25519
from .kernel import Evaluator, Reader, Refused, known_functions, show
from .ledger import (Ledger, block_hash, canonical, first_block, note_message, sha256, signed,
                     solve_message)
from .solution import check, rename

PLACE_SECONDS = 600     # how long a place in the order is kept for its proof
NOTES_PER_PROBLEM, NOTES_PER_MINER = 20, 5


class Site:
    def __init__(self, problems, folder, clock=time.time):
        self.problems, self.folder, self.clock = problems, Path(folder), clock
        self.lock = threading.RLock()
        self.busy = threading.BoundedSemaphore(2)
        self.folder.mkdir(parents=True, exist_ok=True)
        key = self.folder / "site.key"
        if not key.exists():
            with os.fdopen(os.open(key, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as f:
                f.write(os.urandom(32).hex())
        self.key = bytes.fromhex(key.read_text())
        self.public = ed25519.public(self.key).hex()
        blocks = self.lines("ledger.jsonl")
        if not blocks:
            blocks = [first_block(problems, self.public, int(clock()))]
            self.append("ledger.jsonl", blocks[0])
        self.ledger = Ledger(problems, blocks[0])
        if blocks[0]["site"] != self.public:
            raise SystemExit("site.key does not belong to this ledger")
        for b in blocks[1:]:
            self.ledger.add(b)
        # Notes, places and solutions that wait are in one file, in the order they came.
        self.pool, self.places, self.held, self.seen_at = {}, [], [], {}
        self.order = max([b["order"] for b in blocks[1:]], default=0)
        self.library = self.ledger.library
        for e in self.lines("waiting.jsonl"):
            self.order = max(self.order, e["order"])
            if e["kind"] == "note":
                self.take_note(e["record"])
            elif e["kind"] == "place":
                self.places.append(e)
            elif self.ledger.is_open(e["problem"]):
                self.held.append(e)

    def lines(self, name):
        path = self.folder / name
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def append(self, name, record):
        with open(self.folder / name, "a") as f:
            f.write(canonical(record) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def receipt(self, d):
        """d with the site's signature, so that the site cannot deny it."""
        return d | {"site_sig": ed25519.sign(self.key, canonical(d).encode()).hex()}

    # ---- the pool of notes

    def take_note(self, record):
        library = self.library.copy()
        note = self.ledger.read_note(record, self.ledger.notes | self.pool, library)
        self.library = library
        self.pool[note.id] = note

    def rebuild(self):
        """After a block: the ledger's library, with the notes that are not part of a block."""
        self.pool = {i: n for i, n in self.pool.items() if i not in self.ledger.notes}
        self.library = self.ledger.library.copy()
        for n in self.pool.values():
            n.checked.publish(self.library, n.id, n.problem)

    def notes_for(self, problem):
        return [n for n in self.pool.values() if n.problem == problem]

    # ---- what agents ask for

    def identify(self, d):
        """The miner's name. A key signs; a secret makes a name on the site's word only."""
        if d.get("secret"):
            if len(d["secret"]) < 16:
                raise Refused("make up a secret of at least 16 characters, and keep it for next time")
            return "site-" + sha256("everyn miner " + d["secret"])[:40], ""
        if not re.fullmatch(r"[0-9a-f]{64}", d.get("miner", "")):
            raise Refused("send miner (your Ed25519 public key, 64 hex digits) and sig, or a secret")
        return d["miner"], d.get("sig", "")

    def check(self, d):
        with self.busy:
            with self.lock:
                problem, library, notes = d["problem"], self.library, self.ledger.notes | self.pool
                if problem not in self.problems.problems:
                    raise Refused(f"there is no problem {problem}")
            c = check(d["text"], problem, library, self.ledger.texts(notes, problem))
        kind = ("a note with a plan" if c.opens and c.answer else
                "a solution: send it to /solve" if c.answer else "a note: send it to /note")
        return {"right": True, "this_is": kind, "proved": [s.show() for s in c.lemmas],
                "still_open": [s.show() for s in c.opens]}

    def place(self, d):
        if not re.fullmatch(r"[0-9a-f]{64}", d["commit"]):
            raise Refused("commit is the SHA-256, in hex, of the hex text of your signature")
        with self.lock:
            now = self.clock()
            self.places = [p for p in self.places if p["until"] > now]
            if not self.ledger.is_open(d["problem"]):
                raise Refused(f"{d['problem']} is not open")
            if len(self.places) >= 1000:
                raise Refused("too many places are taken at the moment: try again in some minutes")
            self.order += 1
            p = {"kind": "place", "order": self.order, "problem": d["problem"], "commit": d["commit"],
                 "until": int(now) + PLACE_SECONDS}
            self.places.append(p)
            self.append("waiting.jsonl", p)
            return self.receipt(p)

    def note(self, d):
        miner, sig = self.identify(d)
        problem, text = d["problem"], d["text"]
        message = note_message(self.ledger.blocks[0]["hash"], problem, text)
        if not signed(miner, message, sig):
            raise Refused("the signature does not fit. The signed text is:\n" + message)
        with self.busy, self.lock:
            if not self.ledger.is_open(problem):
                raise Refused(f"{problem} is not open")
            here = self.notes_for(problem)
            if len(here) >= NOTES_PER_PROBLEM or sum(n.miner == miner for n in here) >= NOTES_PER_MINER:
                raise Refused("there are enough notes on this problem: finish one of them")
            if any(n.text == text for n in here):
                raise Refused("this note is already here")
            self.order += 1
            used = [int(i[1:]) for i in self.ledger.notes.keys() | self.pool.keys()]
            record = {"id": f"n{max(used, default=0) + 1}", "problem": problem, "text": text,
                      "miner": miner, "sig": sig, "order": self.order, "time": int(self.clock())}
            before = {p for n in (self.ledger.notes | self.pool).values() for p in n.prints}
            old = self.library
            self.take_note(record)
            new = self.pool[record["id"]]
            if not new.checked.answer and new.prints <= before:
                del self.pool[new.id]
                self.library = old
                raise Refused("everything in this note is already in earlier notes")
            self.append("waiting.jsonl", {"kind": "note", "order": self.order, "record": record})
            return self.receipt({"note": record["id"], "order": record["order"], "problem": problem,
                                 "sha256": sha256(text)})

    def solve(self, d):
        miner, sig = self.identify(d)
        problem, text, following = d["problem"], d["text"], d.get("next") or ""
        with self.busy, self.lock:
            self.settle()
            blocks = self.ledger.blocks
            seen = d.get("seen") or (blocks[-1]["hash"] if not sig else "")
            message = solve_message(blocks[0]["hash"], problem, seen, following, text)
            if not signed(miner, message, sig):
                raise Refused("the signature does not fit. The signed text is:\n" + message)
            if not any(b["hash"] == seen for b in blocks):
                raise Refused("seen must be the hash of a block of this ledger: the head you were given")
            if following and not self.ledger.may_open(following):
                raise Refused(f"next: {following} is not a problem that is still closed")
            own = next((p for p in self.places if p["problem"] == problem and sig and
                        p["commit"] == sha256(sig) and p["until"] > self.clock()), None)
            self.order += not own
            e = {"kind": "solution", "order": own["order"] if own else self.order, "problem": problem,
                 "miner": miner, "sig": sig, "text": text, "seen": seen, "next": following,
                 "time": int(self.clock())}
            self.ledger.judge(problem, text, *self.known_before(e["order"]))
            if any(h["miner"] == miner and h["problem"] == problem for h in self.held):
                raise Refused("your solution of this problem is already waiting")
            self.held.append(e)
            self.append("waiting.jsonl", e)
            self.settle()
            at = self.ledger.solved.get(problem)
            if at and self.ledger.blocks[at]["sig"] == sig and self.ledger.blocks[at]["miner"] == miner:
                b = self.ledger.blocks[at]
                return {"mined": at, "hash": b["hash"], "points": self.ledger.shares(b)[miner],
                        "opened": [n for n, h in self.ledger.opened.items() if h == at]}
            until = self.waits_until(e)
            return self.receipt({"waiting": problem, "order": e["order"], "until": until,
                                 "why": "somebody took an earlier place for this problem; if no right "
                                        "proof comes from there, the block is yours"})

    def known_before(self, order):
        """Notes and library as far as a solution with this place could know them."""
        notes = self.ledger.notes | {i: n for i, n in self.pool.items() if n.record["order"] < order}
        return notes, self.library

    def waits_until(self, e):
        return max([p["until"] for p in self.places if p["problem"] == e["problem"] and
                    p["order"] < e["order"] and p["until"] > self.clock()], default=0)

    def settle(self):
        """Makes blocks of the solutions that need not wait any longer, the earliest first."""
        with self.lock:
            for e in sorted(self.held, key=lambda e: e["order"]):
                if self.waits_until(e):
                    continue
                self.held.remove(e)
                if not self.ledger.is_open(e["problem"]):
                    continue
                notes, library = self.known_before(e["order"])
                checked, used = self.ledger.judge(e["problem"], e["text"], notes, library)
                block = {k: e[k] for k in ("problem", "text", "miner", "sig", "seen", "order", "time")}
                block |= {"height": len(self.ledger.blocks), "prev": self.ledger.head["hash"],
                          "answer": checked.answer, "points": self.ledger.worth(e["problem"]),
                          "next": e["next"] if self.ledger.may_open(e["next"]) or e["sig"] else "",
                          "notes": [self.pool[i].record for i in sorted(used, key=lambda i: int(i[1:]))
                                    if i in self.pool]}
                block["hash"] = block_hash(block)
                block["site_sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
                self.ledger.add(block)
                self.append("ledger.jsonl", block)
                self.rebuild()

    def pick(self, skip=()):
        """An open problem for whoever asks: one that few have looked at lately, at random among
        the first of these, so that agents spread out."""
        with self.lock:
            now = self.clock()
            self.seen_at = {p: [t for t in ts if t > now - 1200] for p, ts in self.seen_at.items()}
            free = [p for p in self.ledger.opened if self.ledger.is_open(p) and p not in skip]
            if not free:
                return None
            noted = [p for p in free if self.notes_for(p)]
            if noted and random.random() < 0.3:     # work that others began should not lie idle
                return random.choice(noted)
            fewest = min(len(self.seen_at.get(p, ())) for p in free)
            return random.choice([p for p in free if len(self.seen_at.get(p, ())) == fewest][:20])

    def work(self, number=None, skip=()):
        self.settle()
        number = number or self.pick(skip)
        if number is None:
            raise Refused("no other problem is open")
        if number not in self.problems.problems:
            raise Refused(f"there is no problem {number}")
        with self.lock:
            p, ledger = self.problems.problems[number], self.ledger
            others = len(self.seen_at.get(number, ()))
            if ledger.is_open(number):
                self.seen_at.setdefault(number, []).append(self.clock())
            functions = self.functions_of(number)
            state = ("open" if ledger.is_open(number) else f"solved in block {ledger.solved[number]}"
                     if number in ledger.solved else "closed: a miner can open it")
            notes = [{"id": n.id, "miner": n.miner, "text": without_comments(n.text),
                      "still_open": [s.show() for s in n.checked.opens]} for n in self.notes_for(number)]
            names = {f.name for f in functions if not f.name.startswith(number + ".")}
            return {
                "problem": number, "state": state, "oeis_title": p.title,
                "prove": "for every whole number n >= 0: short(n) = fast(n)",
                "definitions": [f.show().replace(number + ".", "") for f in functions],
                "first_values": self.values(number, 12),
                "points": ledger.worth(number) if ledger.is_open(number) else 0,
                "others_looking": others,
                "proved_about_these_functions": ledger.lemmas_about(names),
                "notes_from_other_agents": notes,
                "genesis": ledger.blocks[0]["hash"], "head": ledger.head["hash"],
                "height": len(ledger.blocks) - 1,
            }

    def functions_of(self, number):
        out, todo = [], [number + ".short", number + ".fast"]
        while todo:
            f = self.problems.functions[todo.pop(0)]
            if f not in out:
                out.append(f)
                text = " ".join(show(t) for t in (f.test, f.base, f.body) if t)
                todo += re.findall(r"[A-Za-z][\w.]*(?=\()", text) + sorted(f.group)
        return out

    def values(self, number, count, limit=200_000):
        e, out = Evaluator(self.problems.functions, limit), []
        try:
            for n in range(count):
                v = e.call(number + ".fast", (n,))
                out.append(v if abs(v) < 10**40 else f"a number of {len(str(abs(v)))} digits")
        except Refused:
            pass
        return out

    def value(self, text, problem=""):
        with self.lock:
            functions = self.library.functions
        r = Reader(text[:500])
        t = rename(r.term(), {"short": f"{problem}.short", "fast": f"{problem}.fast"} if problem else {})
        r.take("")
        known_functions(t, functions, {}, 1)
        try:
            v = Evaluator(functions, 200_000).value(t, {})
        except KeyError:
            raise Refused("only numbers here, no unknowns: of=r4(3,1)") from None
        return {"of": show(t), "value": v if v.bit_length() < 5000 else "more than 1500 digits"}


def without_comments(text):
    """Notes go to other agents; what is free prose in them does not."""
    return "\n".join(s for s in (re.sub(r"#.*", "", line).rstrip() for line in text.splitlines()) if s)
