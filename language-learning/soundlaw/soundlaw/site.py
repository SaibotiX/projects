"""The site: keeps the ledger on disk, hands out work, tries changes and makes blocks."""

import json
import os
import re
import secrets
import threading
import time
from collections import Counter
from pathlib import Path

from . import ed25519
from .laws import EDGE, Refused, alignment, distance
from .ledger import HERE, MIN_GAIN, Ledger, block_hash, canonical, first_block, mine_message, sha256, signed

EXAMPLES = 12
MAX_WAITING = 8


class Site:
    def __init__(self, folder, clock=time.time, data=HERE):
        self.folder, self.clock = Path(folder), clock
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.waiting = threading.Semaphore(MAX_WAITING)
        key = self.folder / "site.key"
        if not key.exists():
            fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(secrets.token_hex(32))
        self.key = bytes.fromhex(key.read_text().strip())
        self.file = self.folder / "ledger.jsonl"
        if not self.file.exists():
            self.append(first_block(ed25519.public(self.key).hex(), int(self.clock()), data))
        rows = [json.loads(x) for x in self.file.read_text().splitlines()]
        self.ledger = Ledger(rows[0], data)
        for row in rows[1:]:
            self.ledger.add(row)
        self.outputs = {}       # book -> (height of its last change, words it gives)
        self.handed = {}        # book -> when it was last handed out

    def append(self, block):
        with open(self.file, "a") as f:
            f.write(canonical(block) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def output(self, book):
        at = self.ledger.changed(book)
        if self.outputs.get(book, (None,))[0] != at:
            self.outputs[book] = at, self.ledger.judge(book, self.ledger.books[book])[1]
        return self.outputs[book][1]

    def book(self, key):
        if key not in self.ledger.books:
            raise Refused(f"there is no book {str(key)[:40]!r}: see /books")
        return key

    # What agents read

    def summary(self, key):
        led, w = self.ledger, self.ledger.words[key]
        costs = led.costs(key)
        return {"book": key, "from": w.ancestor, "to": w.daughter, "length": led.length(key),
                "number_of_laws": len(costs), "cost_of_laws": sum(costs), **led.results[key],
                "length_before_first_block": led.start[key]}

    def books(self):
        with self.lock:
            return [self.summary(k) for k in self.ledger.books]

    def choose(self, skip):
        """The book longest not handed out; among those, the one with the most sounds still wrong."""
        keys = [k for k in self.ledger.books if k not in skip]
        if not keys:
            raise Refused("you skipped every book")
        return min(keys, key=lambda k: (self.handed.get(k, 0), -self.ledger.results[k]["wrong_sounds"]))

    def work(self, key=None, skip=()):
        with self.lock:
            key = self.book(key) if key else self.choose(skip)
            self.handed[key] = self.clock()
            led, w = self.ledger, self.ledger.words[key]
            return {**self.summary(key), "genesis": led.blocks[0]["hash"], "head": led.head["hash"],
                    "base": led.changed(key), "laws_in_order": self.lines(key),
                    "what_is_still_wrong": self.errors(key),
                    "sounds_of_" + w.ancestor: self.inventory(w, w.old),
                    "sounds_of_" + w.daughter: self.inventory(w, w.new)}

    def lines(self, key):
        """Without the names of the laws: no word of another agent needs to reach the one who reads this."""
        led = self.ledger
        return [f"{i}. {x.law.text}  [{c}]" for i, (x, c) in enumerate(zip(led.books[key], led.costs(key)), 1)]

    @staticmethod
    def inventory(w, words):
        return " ".join(f"{w.alphabet.symbol[c]}:{n}" for c, n in Counter("".join(words)).most_common())

    def errors(self, key):
        """The commonest differences between what the laws give and what is right."""
        w, got = self.ledger.words[key], self.output(key)
        counts, where, fine = Counter(), {}, Counter()
        for i, (a, b) in enumerate(zip(got, w.new)):
            if w.witness[i]:
                continue
            fine.update(a)
            for _, old, new in (alignment(a, b) if a != b else ()):
                fine[old] -= 1
                counts[old, new] += 1
                where.setdefault((old, new), []).append(i)
        out = []
        show = w.alphabet.show
        for (old, new), n in counts.most_common(25):
            step = max(1, len(where[old, new]) // 6)
            out.append({"has": show(old) or "nothing", "needs": show(new) or "nothing", "times": n,
                        **({"times_it_is_right_as_it_is": fine[old]} if old else {}),
                        "examples": [self.example(w, i, got[i]) for i in where[old, new][::step][:6]]})
        return out

    @staticmethod
    def example(w, i, got, before=None):
        old, new, meaning = w.pairs[i]
        text = f"{old} -> " + (f"{w.alphabet.show(before)} -> now " if before is not None else "") + \
            w.alphabet.show(got) + (" (right)" if got == w.new[i] else f" (right: {new})")
        return text + (f" '{meaning}'" if meaning else "")

    def word_list(self, key):
        with self.lock:
            w, got = self.ledger.words[self.book(key)], self.output(key)
            rows = ["ancestor\tright\tlaws give\tmeaning\tcounted"]
            rows += ["\t".join([*p[:2], w.alphabet.show(g), p[2], "no" if x else "yes"])
                     for p, g, x in zip(w.pairs, got, w.witness)]
            return "\n".join(rows) + "\n"

    def shelf(self, key):
        with self.lock:
            return "".join(f"{text}  [2 instead of {cost}, stands in {home}]\n" for text, (home, cost)
                           in self.ledger.shelf(self.book(key)).items()) or "nothing\n"

    def trace(self, key, old):
        """Every step of a word, as (law line or None, form)."""
        with self.lock:
            w = self.ledger.words[self.book(key)]
            sounds = old.split()
            if not sounds or len(sounds) > 40 or any(s not in w.alphabet.char for s in sounds):
                raise Refused("write sounds of this book with a space between them")
            text = EDGE + "".join(w.alphabet.char[s] for s in sounds) + EDGE
            steps = [(None, " ".join(sounds))]
            for i, x in enumerate(self.ledger.books[key], 1):
                pattern, result = x.law.compiled(w.alphabet)
                after = pattern.sub(result, text)
                if after != text:
                    steps.append((i, w.alphabet.show(after[1:-1])))
                text = after
            return steps

    # What agents send

    def busy(self):
        if not self.waiting.acquire(blocking=False):
            raise Refused("the site is busy: try again in a few seconds")
        return self.waiting

    def attempt(self, d):
        gate = self.busy()
        try:
            with self.lock:
                book, base, change = self.fields(d)
                lines, result, got, gain = self.ledger.weigh(book, base, change)
                costs = sum(self.ledger.costs(book, {book: lines}))
                w, before = self.ledger.words[book], self.output(book)
                moved = [(distance(b, n) - distance(g, n), i) for i, (b, g, n) in
                         enumerate(zip(before, got, w.new)) if b != g and not w.witness[i]]
                better, worse = [m for m in moved if m[0] > 0], [m for m in moved if m[0] < 0]

                def show(some):
                    return [self.example(w, i, got[i], before[i])
                            for _, i in some[::max(1, len(some) // EXAMPLES)][:EXAMPLES]]
                return {"block": gain >= MIN_GAIN, "gain": gain, "cost_of_laws": costs, **result,
                        "of_this_in_sister_books": gain - self.ledger.length(book) + costs + result["wrong_sounds"],
                        "laws_dearer_by": costs - sum(self.ledger.costs(book)),
                        "words_better": len(better), "sounds_mended": sum(m for m, _ in better),
                        "words_worse": len(worse), "sounds_spoiled": -sum(m for m, _ in worse),
                        "better": show(better), "worse": show(worse)}
        finally:
            gate.release()

    @staticmethod
    def fields(d):
        book, base, change = d.get("book"), d.get("base"), d.get("change")
        if not isinstance(book, str) or type(base) is not int or not isinstance(change, str):
            raise Refused('send {"book": "...", "base": number from /work, "change": "+12 k > g / V _ V"}')
        return book, base, change

    @staticmethod
    def identify(d):
        if isinstance(d.get("secret"), str):
            if len(d["secret"]) < 16:
                raise Refused("the secret needs 16 or more characters")
            return "site-" + sha256("soundlaw miner\n" + d["secret"])[:40], ""
        miner, sig = d.get("miner"), d.get("sig")
        if not isinstance(miner, str) or not isinstance(sig, str) or not re.fullmatch("[0-9a-f]{64}", miner):
            raise Refused('say who you are: "secret", or "miner" and "sig"; see /agent')
        return miner, sig

    def mine(self, d):
        gate = self.busy()
        try:
            miner, sig = self.identify(d)
            with self.lock:
                book, base, change = self.fields(d)
                led = self.ledger
                seen = d.get("seen") or ("" if sig else led.head["hash"])
                if not any(b["hash"] == seen for b in led.blocks):
                    raise Refused("seen must be the hash of a block of this ledger: the head you were given")
                message = mine_message(led.blocks[0]["hash"], book, base, seen, change)
                if not signed(miner, message, sig):
                    raise Refused("the signature does not fit. The signed text is:\n" + message)
                gain = led.weigh(book, base, change)[3]
                led.need_gain(gain)
                block = {"height": len(led.blocks), "prev": led.head["hash"], "book": book, "base": base,
                         "change": change, "gain": gain, "miner": miner,
                         "sig": sig, "seen": seen, "time": int(self.clock())}
                block["hash"] = block_hash(block)
                block["site_sig"] = self.sign(block["hash"])
                led.add(block)
                self.append(block)
                return {"mined": block["height"], "hash": block["hash"], "gain": gain, "miner": miner,
                        "your_total": led.points[miner], "book_length": led.length(book)}
        finally:
            gate.release()

    def sign(self, text):
        return ed25519.sign(self.key, text.encode()).hex()

    def receipt(self, d):
        """The site's signature under "this hash was shown to me when the ledger was so long"."""
        commit = d.get("commit")
        if not isinstance(commit, str) or not re.fullmatch("[0-9a-f]{64}", commit):
            raise Refused("commit is the SHA-256, in hex, of your hex signature")
        with self.lock:
            r = {"commit": commit, "head": self.ledger.head["hash"], "height": self.ledger.head["height"],
                 "time": int(self.clock())}
        return r | {"site_sig": self.sign("soundlaw receipt\n" + canonical(r))}
