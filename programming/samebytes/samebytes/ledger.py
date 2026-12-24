"""The ledger: what a block is, when it is valid, and what it is worth.

A block holds source text for one program of the fixed list. The same code adds a block at the site
and checks the whole ledger at anybody else's machine.
"""

import hashlib
import json
import re

from . import ed25519
from .compiler import Refused, Result, strip_comments

OPEN_AT_START, OPENED_PER_BLOCK, GROWTH = 60, 2, 50
LEAST_PART = 24         # bytes; shorter chunks are alike in unrelated programs
NOTE_LEAST, NOTE_STEP, NOTE_USED = 0.3, 0.05, 0.4
FIELDS = {"height", "prev", "piece", "text", "says", "contract", "settings", "notes", "miner", "sig", "seen",
          "next", "order", "time", "new_bytes", "points", "hash", "site_sig"}
MORE_FIELDS = {"height", "prev", "more", "time", "hash", "site_sig"}
MORE_AT_ONCE = 200
RULE = ("Every program on Ethereum whose own bytes name an official Solidity compiler from 0.5.9 on, that "
        "holds no other program, has 200 to 24576 bytes, functions with known names, no public source and "
        "at most 0.1 ether. First those of the list; then, in blocks with more, those made later.")
NOTE_FIELDS = {"id", "piece", "text", "says", "contract", "settings", "miner", "sig", "order", "time"}


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def block_hash(block):
    return sha256(canonical({k: v for k, v in block.items() if k not in ("hash", "site_sig")}))


def message(kind, genesis, d):
    """What a miner signs. kind is "mine" or "note"."""
    more = [d["seen"], d["next"] or "-"] if kind == "mine" else []
    return "\n".join([f"samebytes {kind}", genesis, d["piece"], *more, d["contract"],
                      canonical(d["settings"]), sha256(d["text"]), sha256(d["says"])])


def signed(miner, text, sig):
    """True for a right signature; miners known by a secret carry none, only the site's word."""
    if re.fullmatch(r"site-[0-9a-f]{40}", miner):
        return sig == ""
    if not re.fullmatch(r"[0-9a-f]{64}", miner) or not re.fullmatch(r"[0-9a-f]{128}", sig):
        return False
    return ed25519.verify(bytes.fromhex(miner), text.encode(), bytes.fromhex(sig))


def first_block(pieces, site_key, time):
    block = {"height": 0, "prev": "", "name": "samebytes", "list": pieces.sha256, "time": time,
             "site": site_key, "rule": RULE, "numbers": [OPEN_AT_START, OPENED_PER_BLOCK, GROWTH, NOTE_LEAST,
                                         NOTE_STEP, NOTE_USED]}
    return block | {"hash": block_hash(block)}


def read_says(says):
    """What the program does, in the miner's words. Shown to people as the miner's word only."""
    if not isinstance(says, str) or not 20 <= len(says) <= 400 or "\n" in says or \
            not says.isprintable() or re.search(r"://|www\.", says):
        raise Refused('send "says": in one or two plain sentences, 20 to 400 characters without links, '
                      "what this program does with people's money and who controls it; in a note, "
                      "what is still missing")
    return says


def lines(text):
    """The lines of a text that say something."""
    return {s for s in (re.sub(r"\s+", " ", l).strip() for l in text.splitlines()) if len(s) >= 12}


class Ledger:
    def __init__(self, pieces, genesis):
        if genesis != first_block(pieces, genesis.get("site"), genesis.get("time")):
            raise Refused("block 0: it does not fit the list, the compilers or the rules of this program")
        self.pieces, self.blocks = pieces, [genesis]
        self.opened, self.solved = {}, {}   # piece -> height
        self.points, self.miners = {}, {}
        self.explained = set()              # chunks of all programs read so far
        self.where = {}                     # chunk -> heights of the blocks whose program has it
        self.shared = {}                    # height -> {earlier height: bytes that both have}
        self.known_lines = set()            # of the texts of all blocks
        self.methods = {}                   # height -> {name of a function: its number}
        self.order = list(pieces.order)
        self.next_in_list = 0
        for _ in range(OPEN_AT_START):
            self.open_next(0)

    def open_next(self, height, piece=None):
        while piece is None and self.next_in_list < len(self.order):
            if self.order[self.next_in_list] not in self.opened:
                piece = self.order[self.next_in_list]
            self.next_in_list += 1
        if piece:
            self.opened.setdefault(piece, height)

    @property
    def head(self):
        return self.blocks[-1]

    def is_open(self, piece):
        return piece in self.opened and piece not in self.solved

    def may_open(self, piece):
        return piece in self.pieces and piece not in self.opened

    def worth(self, piece):
        """(bytes that no block has explained before, points)"""
        code, new, seen = self.pieces[piece].code, 0, set()
        for c, size in zip(code.chunks, code.sizes):
            if c not in self.explained and c not in seen:
                new += size
                seen.add(c)
        age = len(self.blocks) - 1 - self.opened.get(piece, len(self.blocks) - 1)
        return new, new + new * age // GROWTH

    def known_parts(self, piece):
        """{height: bytes of this program that the program of that block has as well}, the largest
        first. Short chunks do not count, since unrelated programs share them."""
        code, out = self.pieces[piece].code, {}
        for c, size in zip(code.chunks, code.sizes):
            for h in self.where.get(c, ()) if size >= LEAST_PART else ():
                out[h] = out.get(h, 0) + size
        return dict(sorted(out.items(), key=lambda x: -x[1]))

    def compile(self, d):
        p = self.pieces[d["piece"]]
        return Result(p.code, p.version, d["text"], d["contract"], d["settings"])

    def judge(self, d):
        """Checks a solution; the text must be free of comments."""
        if not self.is_open(d["piece"]):
            at = self.solved.get(d["piece"])
            raise Refused(f"{d['piece']} was solved in block {at}" if at else f"{d['piece']} is not open")
        if strip_comments(d["text"]) != d["text"]:
            raise Refused("the text holds comments or empty lines: nobody can check them, so they are "
                          "not taken in")
        read_says(d["says"])
        if not all(c.isprintable() or c in "\n\t" for c in d["text"]):
            raise Refused("the text holds characters that cannot be seen: write them as \\u.... in strings")
        r = self.compile(d)
        if not r.same:
            raise Refused(f"these are not the same bytes: {r.share:.1%} of the code is right. "
                          "POST /try shows where they differ")
        r.judge()
        return r

    def helps(self, note, d):
        """True if a solution took much of its text from a note of somebody else. Lines that stand in
        earlier blocks do not count: whoever copies them into a note has added nothing."""
        own = lines(d["text"]) - self.known_lines
        return note["miner"] != d["miner"] and note["piece"] == d["piece"] and \
            note["order"] < d["order"] and len(own & lines(note["text"])) >= NOTE_USED * len(own) > 0

    def shares(self, block):
        """Half to the miner, half in equal parts to those whose notes the text rests on."""
        others = sorted({n["miner"] for n in block["notes"]})
        part = block["points"] // 2 // len(others) if others else 0
        return {block["miner"]: block["points"] - part * len(others)} | {o: part for o in others}

    def add(self, block):
        """Checks a finished block against everything before it, and takes it in."""
        height = len(self.blocks)

        def need(right, why):
            if not right:
                raise Refused(f"block {height}: {why}")
        more = isinstance(block, dict) and "more" in block
        need(isinstance(block, dict) and set(block) == (MORE_FIELDS if more else FIELDS),
             "it has other fields than it should")
        need(block["height"] == height, "its height is wrong")
        need(block["prev"] == self.head["hash"], "it does not follow the block before it")
        need(block["hash"] == block_hash(block), "its content was changed: the hash does not fit")
        genesis = self.blocks[0]
        need(ed25519.verify(bytes.fromhex(genesis["site"]), block["hash"].encode(),
                            bytes.fromhex(block["site_sig"])), "the site's signature is wrong")
        if more:
            need(isinstance(block["more"], list) and 0 < len(block["more"]) <= MORE_AT_ONCE,
                 "it adds nothing or too much")
            try:
                self.pieces.add(block["more"])
            except Refused as e:
                raise Refused(f"block {height}: {e}") from None
            self.order += [line[:42] for line in block["more"]]
            self.blocks.append(block)
            return
        need(self.is_open(block["piece"]), f"{block['piece']} is not open")
        need((block["new_bytes"], block["points"]) == self.worth(block["piece"]), "its points are wrong")
        need(any(b["hash"] == block["seen"] for b in self.blocks), "its miner saw another ledger")
        need(block["next"] == "" or self.may_open(block["next"]), f"{block['next']} cannot be opened")
        need(signed(block["miner"], message("mine", genesis["hash"], block), block["sig"]),
             "the miner's signature is wrong")
        for n in block["notes"]:
            need(isinstance(n, dict) and set(n) == NOTE_FIELDS, "a note has other fields than it should")
            need(signed(n["miner"], message("note", genesis["hash"], n), n["sig"]),
                 "the signature of a note is wrong")
            read_says(n["says"])
            need(self.helps(n, block), "it names a note that it does not use")
        try:
            self.methods[height] = self.judge(block).methods
        except Refused as e:
            raise Refused(f"block {height}: {e}") from None
        self.shared[height] = self.known_parts(block["piece"])
        for c in set(self.pieces[block["piece"]].code.chunks):
            self.explained.add(c)
            self.where.setdefault(c, []).append(height)
        self.known_lines |= lines(block["text"])
        self.blocks.append(block)
        self.solved[block["piece"]] = height
        if block["next"]:
            self.open_next(height, block["next"])
        for _ in range(OPENED_PER_BLOCK - bool(block["next"])):
            self.open_next(height)
        for miner, part in self.shares(block).items():
            self.points[miner] = self.points.get(miner, 0) + part
        self.miners.setdefault(block["miner"], []).append(height)

    def builds_on(self, height):
        """The earlier blocks, three at most, whose programs share a quarter of this one or more."""
        size = self.pieces[self.blocks[height]["piece"]].size
        return [h for h, n in self.shared[height].items() if n * 4 >= size][:3]
