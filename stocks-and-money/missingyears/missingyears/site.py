"""The site: keeps the ledger, puts blocks in order, and says what is open."""

import json
import os
import random
import re
import threading
import time
from pathlib import Path

from . import ed25519
from .accounts import MAIN, Refused
from .ledger import Ledger, block_hash, canonical, first_block, message, sha256, signed
from .reading import entries, is_amount_line

PLACE_SECONDS = 120     # how long a place in the order is kept for its reading
MAX_PLACES, PLACES_PER_PIECE = 1000, 5
KIND = {"balance": "balance sheet", "income": "income statement", "cash": "cash flow statement",
        "note": "table from the notes"}


class Site:
    def __init__(self, shelf, folder, clock=time.time, address="127.0.0.1"):
        self.shelf, self.folder, self.clock, self.address = shelf, Path(folder), clock, address
        self.lock = threading.RLock()
        self.folder.mkdir(parents=True, exist_ok=True)
        key = self.folder / "site.key"
        if not key.exists():
            with os.fdopen(os.open(key, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as f:
                f.write(os.urandom(32).hex())
        self.key = bytes.fromhex(key.read_text())
        self.public = ed25519.public(self.key).hex()
        blocks = self.lines("ledger.jsonl")
        if not blocks:
            blocks = [first_block(shelf, self.public, int(clock()))]
            self.append("ledger.jsonl", blocks[0])
        if blocks[0]["site"] != self.public:
            raise SystemExit("site.key does not belong to this ledger")
        self.ledger = Ledger(shelf, blocks[0])
        for b in blocks[1:]:
            self.ledger.add(b)
        # Places and readings that wait are kept in one file, in the order they came.
        self.places, self.held, self.seen_at = [], [], {}
        self.order = max([b["order"] for b in blocks[1:] if "order" in b], default=0)
        mined = {b["sig"] for b in blocks[1:] if b.get("sig")}
        for e in self.lines("waiting.jsonl"):
            self.order = max(self.order, e["order"])
            if e["kind"] == "place":
                self.places.append(e)
            elif e["sig"] not in mined:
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

    # ---- what agents ask for

    def work(self, number=None, skip=(), kind=None, brief=False):
        self.settle()
        with self.lock:
            number = number or self.pick(skip, kind)
            if number is None:
                raise Refused("no other piece of this sort is open; a block with \"next\" opens a company, see /companies")
            if number not in self.shelf.pieces:
                raise Refused(f"there is no piece {number}")
            p, ledger = self.shelf.pieces[number], self.ledger
            looking = len(self.seen_at.get(number, ()))
            self.seen_at.setdefault(number, []).append(self.clock())
            if number in ledger.by:
                state = f"read in block {ledger.by[number][-1]}: only a better reading counts"
            elif "gift" in p:
                state = "read by the plain program: only a better reading counts"
            else:
                state = "open" if number in ledger.opened else "closed until its company is opened"
            out = {
                "piece": number, "state": state, "company": p["company"], "company_number": p["cik"],
                "statement": KIND[p["kind"]], "you_need": MAIN[p["kind"]],
                "report": f"{p['form']} filed {p['filed']}, SEC accession number {p['accession']}",
                "heading": p["heading"],
                "text": "\n".join(f"{i}| {s}" for i, s in enumerate(p["lines"], 1)),
                "amounts": {str(i): " ".join(number_text(e.value, e.places) for e in entries(s))
                            for i, s in enumerate(p["lines"], 1) if is_amount_line(s)},
                **self.around(number),
                "points": self.worth(number), "others_looking": looking,
                "genesis": ledger.blocks[0]["hash"], "head": ledger.head["hash"], "height": len(ledger.blocks) - 1,
            }
            if brief:
                out.pop("main_statements", None)
            accounts = ledger.accounts(number)
            if accounts:
                out["reading_now"] = self.text_of(number)
                out["contradicted"] = [f"{w} {y}: {fact_text(v)} in {n}" for w, y, n, v in ledger.clashes(number, accounts)]
            return out

    def worth(self, number):
        if number not in self.ledger.opened or number in self.ledger.read:
            return 0
        return 20 + len(self.ledger.blocks) - 1 - self.ledger.opened[number]

    def text_of(self, number):
        """The reading that counts now."""
        by = self.ledger.by.get(number)
        return self.ledger.blocks[by[-1]]["text"] if by else self.shelf.pieces[number]["gift"]

    def around(self, number):
        """What helps with this piece: for a note the main statements of its report, for a main
        statement the same one from the report next to it; and what else is open in the report."""
        p = self.shelf.pieces[number]
        report = self.shelf.reports[p["accession"]]
        out = {"open_in_the_same_report": [n for n in report if n != number and n in self.ledger.opened
                                           and n not in self.ledger.read][:12]}
        if p["kind"] != "note":
            return out | {"already_read": self.neighbours(number)}
        main = []
        for n in report:
            q = self.shelf.pieces[n]
            if q["kind"] != "note" and (a := self.ledger.accounts(n)):
                main.append({"piece": n, "statement": KIND[q["kind"]], "unit": a.unit,
                             "years": [c[0] for c in a.columns],
                             "lines": [f"{r.line}| {r.label[:70]} | " + " ".join("-" if v is None else number_text(v, a.places)
                                                                                for v in r.values) for r in a.rows if any(r.values)]})
        return out | {"main_statements": main}

    def neighbours(self, number):
        p = self.shelf.pieces[number]
        near = [q for n in self.shelf.companies[p["cik"]] if n != number and self.ledger.accounts(n)
                and (q := self.shelf.pieces[n])["kind"] == p["kind"]]
        near.sort(key=lambda q: abs(int(q["filed"][:4]) - int(p["filed"][:4])))
        out = []
        for q in near[:1]:
            a = self.ledger.accounts(q["id"])
            by = self.ledger.by.get(q["id"])
            out.append({"piece": q["id"], "filed": q["filed"],
                        "read_by": f"block {by[-1]}" if by else "the plain program",
                        "columns": [f"{y}{' (part)' if part else ''}" for y, part, _ in a.columns],
                        "lines": [f"{r.line}| {r.label} | " + " ".join("-" if v is None else number_text(v, a.places) for v in r.values) +
                                  (" | = " + " ".join(("-" if s < 0 else "+") + str(n) for s, n in r.parts) if r.parts else "")
                                  for r in a.rows]})
        return out

    def pick(self, skip=(), kind=None):
        """An open piece that few have looked at lately, at random, so that agents spread out."""
        now = self.clock()
        self.seen_at = {p: [t for t in ts if t > now - 900] for p, ts in self.seen_at.items()}
        free = [n for n in self.ledger.open_pieces() if n not in skip and
                (kind is None or (kind == "note") == (self.shelf.pieces[n]["kind"] == "note"))]
        if not free:
            return None
        fewest = min(len(self.seen_at.get(n, ())) for n in free)
        free = [n for n in free if len(self.seen_at.get(n, ())) == fewest]
        # Notes are tied to main statements, so these come first more often.
        main = [n for n in free if self.shelf.pieces[n]["kind"] != "note"]
        return random.choice(main if main and random.random() < .5 else free)

    def open_list(self, doubt=False, kind=None):
        with self.lock:
            if doubt:
                out = []
                for cik in self.ledger.companies:
                    for n in self.shelf.companies[cik]:
                        a = self.ledger.accounts(n)
                        if a and (c := self.ledger.clashes(n, a)):
                            out.append({"piece": n, "company": self.shelf.names[cik],
                                        "contradicted": [f"{w} {y} in {m}" for w, y, m, _ in c]})
                return {"doubtful": out[:300]}
            return {"open": [{"piece": n, "company": self.shelf.pieces[n]["company"],
                              "statement": KIND[self.shelf.pieces[n]["kind"]], "filed": self.shelf.pieces[n]["filed"],
                              "lines": len(self.shelf.pieces[n]["lines"]), "points": self.worth(n)}
                             for n in self.ledger.open_pieces()
                             if kind is None or (kind == "note") == (self.shelf.pieces[n]["kind"] == "note")]}

    def closed_companies(self):
        with self.lock:
            return {"companies": {c: f"{self.shelf.names[c]}, {len(self.shelf.work(c))} pieces"
                                  for c in self.shelf.order if self.ledger.may_open(c)}}

    def identify(self, d):
        """The miner's name. A key signs; a secret makes a name on the site's word only."""
        if d.get("secret"):
            if len(d["secret"]) < 16:
                raise Refused("make up a secret of at least 16 characters, and keep it for next time")
            return "site-" + sha256("missingyears miner " + d["secret"])[:40], ""
        if not re.fullmatch(r"[0-9a-f]{64}", d.get("miner", "")):
            raise Refused("send miner (your Ed25519 public key, 64 hex digits) and sig, or a secret")
        return d["miner"], d.get("sig", "")

    def check(self, d):
        with self.lock:
            accounts, points, _ = self.ledger.judge(d["piece"], d["text"])
            joints = self.ledger.joints(d["piece"], accounts)
            clashes = self.ledger.clashes(d["piece"], accounts)
        return {"right": True, "would_earn": points, "lines_in_sums": len(accounts.rows),
                "columns": [name_of(c) for c in accounts.columns],
                "names": {str(r.line): r.label for r in accounts.rows},
                "confirmed_by_other_statements": [f"{w}{f' {y}' if y else ''} in {n}" for w, y, n in joints],
                "contradicted": [f"{w} {y}: {fact_text(v)} in {n}. Look whether your columns and unit are "
                                 "right; companies also change old figures later" for w, y, n, v in clashes],
                "next": "send it to /mine"}

    def place(self, d):
        if not re.fullmatch(r"[0-9a-f]{64}", d["commit"]):
            raise Refused("commit is the SHA-256, in hex, of the hex text of your signature")
        with self.lock:
            now = self.clock()
            self.places = [p for p in self.places if p["until"] > now]
            if d["piece"] not in self.ledger.open_pieces():
                raise Refused(f"{d['piece']} is not open")
            if len(self.places) >= MAX_PLACES or sum(p["piece"] == d["piece"] for p in self.places) >= PLACES_PER_PIECE:
                raise Refused("too many places are taken at the moment: try again in some minutes")
            self.order += 1
            p = {"kind": "place", "order": self.order, "piece": d["piece"], "commit": d["commit"],
                 "until": int(now) + PLACE_SECONDS}
            self.places.append(p)
            self.append("waiting.jsonl", p)
            return self.receipt(p)

    def mine(self, d):
        miner, sig = self.identify(d)
        piece, text, following = d["piece"], d["text"], d.get("next") or ""
        with self.lock:
            self.settle()
            blocks = self.ledger.blocks
            seen = d.get("seen") or (blocks[-1]["hash"] if not sig else "")
            words = message(blocks[0]["hash"], piece, seen, following, text)
            if not signed(miner, words, sig):
                raise Refused("the signature does not fit. The signed text is:\n" + words)
            if not any(b["hash"] == seen for b in blocks):
                raise Refused("seen must be the hash of a block of this ledger: the head you were given")
            if following and not self.ledger.may_open(following):
                raise Refused(f"next: {following} is not a company that is still closed; see /companies")
            self.ledger.judge(piece, text)
            own = next((p for p in self.places if p["piece"] == piece and sig and
                        p["commit"] == sha256(sig) and p["until"] > self.clock()), None)
            self.order += not own
            e = {"kind": "reading", "order": own["order"] if own else self.order, "piece": piece,
                 "miner": miner, "sig": sig, "text": text, "seen": seen, "next": following,
                 "time": int(self.clock())}
            until = self.waits_until(e)
            if until:
                if any(h["miner"] == miner and h["piece"] == piece for h in self.held):
                    raise Refused("your reading of this piece is already waiting")
                self.held.append(e)
                self.append("waiting.jsonl", e)
                return self.receipt({"waiting": piece, "order": e["order"], "until": until,
                                     "why": "somebody took an earlier place for this piece; if no right "
                                            "reading comes from there, the block is yours"})
            before = set(self.ledger.companies)
            block = self.make_block(e)
            self.settle()
            return {"mined": block["height"], "hash": block["hash"], "points": block["points"],
                    "points_to_others": sum(block["shared"].values()),
                    "confirmed_figures": len(self.ledger.joined[block["height"]]),
                    "opened": [self.shelf.names[c] for c in self.ledger.companies if c not in before],
                    "your_points": self.ledger.points[miner], "page": f"/statement/{piece}"}

    def waits_until(self, e):
        return max([p["until"] for p in self.places if p["piece"] == e["piece"] and
                    p["order"] < e["order"] and p["until"] > self.clock()], default=0) \
            if e["piece"] in self.ledger.opened and e["piece"] not in self.ledger.read else 0

    def make_block(self, e):
        accounts, points, shared = self.ledger.judge(e["piece"], e["text"])
        block = {k: e[k] for k in ("piece", "text", "miner", "sig", "seen", "next", "order", "time")}
        block |= {"height": len(self.ledger.blocks), "prev": self.ledger.head["hash"],
                  "points": points, "shared": shared}
        block["hash"] = block_hash(block)
        block["site_sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
        self.ledger.add(block)
        self.append("ledger.jsonl", block)
        return block

    def add_shelf(self, path):
        """Makes a further file part of the list, with a block that names it."""
        with self.lock:
            block = {"height": len(self.ledger.blocks), "prev": self.ledger.head["hash"],
                     "shelf": self.shelf.bring(path), "time": int(self.clock())}
            block["hash"] = block_hash(block)
            block["site_sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
            self.ledger.add(block)
            self.append("ledger.jsonl", block)
            return block

    def settle(self):
        """Makes blocks of the readings that need not wait any longer, the earliest first."""
        with self.lock:
            for e in sorted(self.held, key=lambda e: e["order"]):
                if not self.waits_until(e):
                    self.held.remove(e)
                    try:
                        self.make_block(e)
                    except Refused:
                        pass        # somebody with an earlier place has read the piece


def number_text(value, places, minus="-", comma=""):
    whole = str(abs(value)).rjust(places + 1, "0")
    text = f"{int(whole[:len(whole) - places]):,}".replace(",", comma) + ("." + whole[-places:] if places else "")
    return (minus if value < 0 else "") + text


def name_of(column):
    year, part, heading = column
    return " ".join(x for x in (str(year) if year else "", heading, "(part of a year)" if part else "") if x)


def fact_text(value):
    return f"{value:,.0f} dollars"
