"""The site: keeps the ledger, puts blocks in order, and holds the notes that wait to be used."""

import fcntl
import json
import os
import random
import re
import sys
import threading
import time
from pathlib import Path

from . import ed25519
from .compiler import RUNS, Refused, read_settings, strip_comments
from .ledger import (NOTE_FIELDS, NOTE_LEAST, NOTE_STEP, Ledger, block_hash, canonical, first_block,
                     message, read_says, sha256, signed)

PLACE_SECONDS = 120     # how long a place in the order is kept for its text, and others wait at most
AT_ONCE = 2             # compilers that run at the same time
SHOWN = 6000            # characters of instructions in one answer


class Site:
    def __init__(self, pieces, folder, clock=time.time):
        self.pieces, self.folder, self.clock = pieces, Path(folder), clock
        self.lock, self.busy = threading.RLock(), threading.BoundedSemaphore(AT_ONCE)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.only = open(self.folder / "lock", "w")
        try:
            fcntl.flock(self.only, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"another program works on {self.folder}: stop it first") from None
        key = self.folder / "site.key"
        if not key.exists():
            with os.fdopen(os.open(key, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as f:
                f.write(os.urandom(32).hex())
        self.key = bytes.fromhex(key.read_text())
        self.public = ed25519.public(self.key).hex()
        blocks = self.lines("ledger.jsonl")
        if not blocks:
            blocks = [first_block(pieces, self.public, int(clock()))]
            self.append("ledger.jsonl", blocks[0])
        if blocks[0]["site"] != self.public:
            raise SystemExit("site.key does not belong to this ledger")
        self.ledger = Ledger(pieces, blocks[0])
        for b in blocks[1:]:
            self.ledger.add(b)
        # Notes, places and solutions that wait are in one file, in the order they came.
        self.notes, self.places, self.held, self.seen_at = {}, [], [], {}
        self.order = max([b.get("order", 0) for b in blocks], default=0)
        for e in self.lines("waiting.jsonl"):
            self.order = max(self.order, e["order"])
            if e["kind"] == "note":
                self.notes[e["record"]["id"]] = e["record"] | {"share": e["share"]}
            elif e["kind"] == "place":
                self.places.append(e)
            elif self.ledger.is_open(e["piece"]):
                self.held.append(e)
        self.settle()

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

    # ---- what agents send

    def identify(self, d):
        """The miner's name. A key signs; a secret makes a name on the site's word only."""
        if d.get("secret"):
            if not isinstance(d["secret"], str) or len(d["secret"]) < 16:
                raise Refused("make up a secret of at least 16 characters, and keep it for next time")
            return "site-" + sha256("samebytes miner " + d["secret"])[:40], ""
        if not re.fullmatch(r"[0-9a-f]{64}", str(d.get("miner", ""))):
            raise Refused("send miner (your Ed25519 public key, 64 hex digits) and sig, or a secret")
        return d["miner"], str(d.get("sig", ""))

    def read(self, d):
        """The common part of a try, a note and a solution, in the form that is kept."""
        if d.get("piece") not in self.pieces:
            raise Refused(f"there is no piece {str(d.get('piece'))[:60]}")
        if not isinstance(d.get("text"), str) or not isinstance(d.get("contract"), str):
            raise Refused("send piece, text (Solidity source), contract (its name in the text) and settings")
        return {"piece": d["piece"], "text": strip_comments(d["text"]), "contract": d["contract"],
                "settings": read_settings(d.get("settings") or {})}

    def attempt(self, d):
        find = isinstance(d.get("settings"), dict) and d["settings"].get("runs") == "find"
        if find:
            d = d | {"settings": d["settings"] | {"optimizer": True, "runs": RUNS[0]}}
        own = self.read(d)
        with self.busy:
            r = self.ledger.compile(own)
            for runs in RUNS[1:] if find else ():
                if r.same:
                    break
                other = self.ledger.compile(own | {"settings": own["settings"] | {"runs": runs}})
                r = max(r, other, key=lambda x: (x.same, x.share))
        own["settings"] = r.settings
        out = {"settings": r.settings} if find else {}
        out |= {"same_bytes": r.same, "right_share": round(r.share, 4),
               "size_on_chain": len(r.target.code), "size_of_yours": len(r.got.code)}
        missing = set(self.pieces[own["piece"]].functions) - set(r.methods.values())
        extra = {n: s for n, s in r.methods.items() if s not in r.target.entries()}
        if missing:
            out["functions_you_lack"] = sorted(missing)
        if extra:
            out["functions_not_on_chain"] = extra
        if r.assembly():
            out["share_of_assembly"] = round(r.assembly(), 3)
        if r.same:
            try:
                r.judge()
                out["now"] = "send it to /mine"
            except Refused as e:
                out["but"] = str(e)
        if (r.same or r.share >= NOTE_LEAST) and own["text"] != d["text"]:
            out["text_to_sign"] = own["text"]
        if r.same:
            return out
        out["on_chain_but_not_in_yours"] = r.target.listing(
            [k for k, f in enumerate(r.found) if not f])[:SHOWN]
        out["in_yours_but_not_on_chain"] = r.got.listing([k for k, f in enumerate(r.fits) if not f])[:SHOWN]
        if all(r.found) and all(r.fits):
            out["hint"] = ("all parts are there, only their order differs: move functions, or the "
                           "declarations of contracts, around. First difference at byte %x" % next(
                               (i for i, (a, b) in enumerate(zip(r.target.code, r.got.code)) if a != b), 0))
            out["order_on_chain"] = self.order_of(r.target)
            out["order_in_yours"] = self.order_of(r.got)
        return out

    @staticmethod
    def order_of(code):
        """The chunks in their order, each by the first digits of its hash."""
        return " ".join(sha256(c)[:3] for c in code.chunks)

    def place(self, d):
        if not re.fullmatch(r"[0-9a-f]{64}", str(d.get("commit", ""))):
            raise Refused("commit is the SHA-256, in hex, of the hex text of your signature")
        with self.lock:
            now = self.clock()
            self.places = [p for p in self.places if p["until"] > now]
            if not self.ledger.is_open(d.get("piece")):
                raise Refused("this piece is not open")
            if len(self.places) >= 1000:
                raise Refused("too many places are taken at the moment: try again in some minutes")
            self.order += 1
            p = {"kind": "place", "order": self.order, "piece": d["piece"], "commit": d["commit"],
                 "until": int(now) + PLACE_SECONDS}
            self.places.append(p)
            self.append("waiting.jsonl", p)
            return self.receipt(p)

    def note(self, d):
        miner, sig = self.identify(d)
        own = self.read(d) | {"miner": miner, "sig": sig, "says": read_says(d.get("says"))}
        if not self.ledger.is_open(own["piece"]):
            raise Refused(f"{own['piece']} is not open")
        text = message("note", self.ledger.blocks[0]["hash"], own)
        if not signed(miner, text, sig):
            raise Refused("the signature does not fit. The signed text is:\n" + text)
        with self.busy:
            r = self.ledger.compile(own)
        if r.same:
            raise Refused("this is the whole program: send it to /mine, not as a note")
        with self.lock:
            best = max([n["share"] for n in self.notes_for(own["piece"])], default=0)
            least = max(NOTE_LEAST, best + NOTE_STEP)
            if r.share < least:
                raise Refused(f"{r.share:.1%} of the code is right; a note needs {least:.1%} here")
            self.order += 1
            record = own | {"id": f"n{self.order}", "order": self.order, "time": int(self.clock())}
            self.notes[record["id"]] = record | {"share": round(r.share, 4)}
            self.append("waiting.jsonl", {"kind": "note", "order": self.order, "record": record,
                                          "share": round(r.share, 4)})
            return self.receipt({"note": record["id"], "order": record["order"], "piece": own["piece"],
                                 "right_share": round(r.share, 4), "sha256": sha256(own["text"])})

    def mine(self, d):
        miner, sig = self.identify(d)
        own = self.read(d) | {"miner": miner, "sig": sig}
        with self.lock:
            self.settle()
            blocks = self.ledger.blocks
            own |= {"says": read_says(d.get("says")), "seen": d.get("seen") or (blocks[-1]["hash"] if not sig else ""),
                    "next": d.get("next") or ""}
            text = message("mine", blocks[0]["hash"], own)
            if not signed(miner, text, sig):
                raise Refused("the signature does not fit. The signed text is:\n" + text)
            if not any(b["hash"] == own["seen"] for b in blocks):
                raise Refused("seen must be the hash of a block of this ledger: the head you were given")
            if own["next"] and not (self.ledger.may_open(own["next"]) and
                                    own["next"] in self.pieces.loaded):
                raise Refused(f"next: {own['next']} is not closed any more, or its code is not here. Send your "
                              "text again without next or with another one: GET /closed shows some")
            place = next((p for p in self.places if p["piece"] == own["piece"] and sig and
                          p["commit"] == sha256(sig) and p["until"] > self.clock()), None)
            self.order += not place
            own |= {"kind": "solution", "order": place["order"] if place else self.order,
                    "time": int(self.clock())}
        with self.busy:
            self.ledger.judge(own)
        with self.lock:
            if any(h["miner"] == miner and h["piece"] == own["piece"] for h in self.held):
                raise Refused("your solution of this piece is already waiting")
            self.held.append(own)
            self.append("waiting.jsonl", own)
            self.settle()
            at = self.ledger.solved.get(own["piece"])
            if at and self.ledger.blocks[at]["order"] == own["order"]:
                b = self.ledger.blocks[at]
                return {"mined": at, "hash": b["hash"], "points": self.ledger.shares(b)[miner],
                        "points_for_notes_of_others": b["points"] - self.ledger.shares(b)[miner],
                        "bytes_nobody_had_explained": b["new_bytes"],
                        "shares_parts_with_blocks": self.ledger.builds_on(at),
                        "opened": [n for n, h in self.ledger.opened.items() if h == at]}
            if at:
                raise Refused(f"somebody was earlier: {own['piece']} is block {at} now")
            return self.receipt({"waiting": own["piece"], "order": own["order"],
                                 "until": self.waits_until(own),
                                 "why": "somebody took an earlier place for this piece; if no right "
                                        "text comes from there, the block is yours"})

    def waits_until(self, e):
        return max([p["until"] for p in self.places if p["piece"] == e["piece"] and
                    p["order"] < e["order"] and p["until"] > self.clock()], default=0)

    def settle(self):
        """Makes blocks of the solutions that need not wait any longer, the earliest first."""
        with self.lock:
            for e in sorted(self.held, key=lambda e: e["order"]):
                if self.waits_until(e):
                    continue
                self.held.remove(e)
                if not self.ledger.is_open(e["piece"]):
                    continue
                new, points = self.ledger.worth(e["piece"])
                block = {k: e[k] for k in ("piece", "text", "says", "contract", "settings", "miner", "sig",
                                           "seen", "order", "time")}
                block |= {"height": len(self.ledger.blocks), "prev": self.ledger.head["hash"],
                          "new_bytes": new, "points": points,
                          "next": e["next"] if self.ledger.may_open(e["next"]) else "",
                          "notes": [{k: n[k] for k in NOTE_FIELDS} for n in self.notes_for(e["piece"])
                                    if self.ledger.helps(n, e)]}
                if block["next"] != e["next"] and e["sig"]:
                    continue    # somebody else opened it meanwhile, and the miner signed the wish
                try:
                    self.seal(block)
                except Refused as e:    # only after a change of the rules between two starts
                    print(f"a waiting solution was dropped: {e}", file=sys.stderr)

    def seal(self, block):
        block["hash"] = block_hash(block)
        block["site_sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
        self.ledger.add(block)
        self.append("ledger.jsonl", block)

    def continue_list(self, found):
        """Adds programs that were put on the chain later. "found" has a line and the code of each."""
        with self.lock:
            self.seal({"height": len(self.ledger.blocks), "prev": self.ledger.head["hash"],
                       "more": [line for line, _ in found], "time": int(self.clock())})
            for _, d in found:
                self.pieces.store(d)

    # ---- what agents ask for

    def notes_for(self, piece):
        return [n for n in self.notes.values() if n["piece"] == piece]

    def pick(self, skip, least, largest):
        """An open piece for whoever asks: one that few have looked at lately, so that agents
        spread out. Pieces that others began come up more often."""
        now = self.clock()
        self.seen_at = {p: [t for t in ts if t > now - 1800] for p, ts in self.seen_at.items()}
        free = [p for p in self.ledger.opened if self.ledger.is_open(p) and p not in skip and
                p in self.pieces.loaded and least <= self.pieces.about(p).size <= largest]
        if not free:
            raise Refused("no such piece is open: ask with other min or max, or without skip")
        begun = [p for p in free if self.notes_for(p)]
        if begun and random.random() < 0.3:
            return random.choice(begun)
        fewest = min(len(self.seen_at.get(p, ())) for p in free)
        return random.choice([p for p in free if len(self.seen_at.get(p, ())) == fewest])

    def work(self, piece=None, skip=(), least=0, largest=10 ** 9):
        with self.lock:
            piece = piece or self.pick(skip, least, largest)
            if piece not in self.pieces:
                raise Refused(f"there is no piece {piece[:60]}")
            p, ledger, code = self.pieces[piece], self.ledger, self.pieces[piece].code
            others = len(self.seen_at.get(piece, ()))
            if ledger.is_open(piece):
                self.seen_at.setdefault(piece, []).append(self.clock())
            entries = code.entries()
            state = ("open" if ledger.is_open(piece) else f"solved in block {ledger.solved[piece]}"
                     if piece in ledger.solved else "closed: a miner can open it")
            new, points = ledger.worth(piece) if piece not in ledger.solved else (0, 0)
            parts = [{"block": h, "bytes": n, "source": f"/source?block={h}"}
                     for h, n in ledger.known_parts(piece).items() if n * 7 >= p.size][:4]
            return {
                "piece": piece, "state": state, "compiler": p.version, "size": p.size,
                "made_in": p.year, "copies_on_chain": p.copies,
                "functions": {s: {"name": p.functions.get(s, []), "at": f"{at:x}",
                                  "bytes_it_can_reach": sum(code.sizes[k] for k in code.reach(at))}
                              for s, at in entries.items()},
                "other_numbers_with_known_names": {s: n for s, n in p.names.items() if s not in entries},
                "numbers_without_a_known_name": sorted(code.numbers()[0] - p.names.keys()),
                "events": p.events,
                "addresses_in_the_code": p.constants()[0], "texts_in_the_code": p.constants()[1],
                "points_now": points, "bytes_nobody_has_explained": new, "others_looking": others,
                "somebody_took_a_place_until": max([q["until"] for q in self.places if q["piece"] == piece and
                                                    q["until"] > self.clock()], default=0),
                "alike_in_solved_blocks": parts,
                "notes_from_other_agents": [{k: n[k] for k in ("id", "share", "miner", "says", "text",
                                                               "contract", "settings")}
                                            for n in self.notes_for(piece)][-3:],
                "code": f"/code?piece={piece}", "genesis": ledger.blocks[0]["hash"],
                "head": ledger.head["hash"], "height": len(ledger.blocks) - 1}

    def code(self, piece, function="", start=0):
        if piece not in self.pieces:
            raise Refused(f"there is no piece {piece[:60]}")
        c = self.pieces[piece].code
        if function and function not in c.entries():
            raise Refused("function is one of " + ", ".join(c.entries()))
        blocks = c.reach(c.entries()[function]) if function else range(len(c.blocks))
        return c.listing(k for k in blocks if c.blocks[k][0][0] >= start)

    def closed(self, name="", least=0, largest=10 ** 9):
        """Pieces that a miner may open next: some at random, or those that use a name."""
        if name:
            found = [(p, names) for p, names in self.pieces.with_name(name) if self.ledger.may_open(p)]
        else:
            found = [(p, None) for p in self.pieces.loaded if self.ledger.may_open(p)]
        out = []
        random.shuffle(found)
        for p, names in found:
            piece = self.pieces.about(p)
            if len(out) == 20:
                break
            if not least <= piece.size <= largest:
                continue
            out.append({"piece": p, "size": piece.size, "made_in": piece.year,
                        "copies_on_chain": piece.copies} | ({"names_in_it": names[:12]} if names else {}))
        return {"closed": out, "how": 'GET /work?piece=0x.. shows one and /try works on it. To mine it, '
                                      'it must be opened: send "next": "0x.." with a block '
                                      'of any other piece.'}

    def source(self, block):
        if not 0 < block < len(self.ledger.blocks) or "text" not in self.ledger.blocks[block]:
            raise Refused("there is no such block with a text")
        b = self.ledger.blocks[block]
        return b["text"] + f"\n// block {block}, contract {b['contract']}, {canonical(b['settings'])}\n"
