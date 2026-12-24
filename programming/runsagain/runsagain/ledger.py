"""The ledger: what a block is, when it is valid, and what it is worth.

Three kinds of blocks. A repair makes an old program run, or replaces an earlier repair of it. A visit
adds an example that reaches functions no example reached before, or one that crashes the program. A
part is a small replacement for something that is gone, which later repairs may use. The same code
adds a block at the site and checks the whole ledger at anybody else's machine.
"""

import re

from . import ed25519
from .build import Refused, build, clean_path
from .kit import kit_hash
from .machine import play
from .repair import (WORDS, as_bytes, canonical, check_shows, judge, make, old_functions, only, read_example, read_repair,
                     read_rest, runs_of, sha256, words)

OPEN_AT_START, OPENED_PER_BLOCK, GROWTH = 60, 2, 50
BASE, CRACK, PART_SHARE = 20, 5, 5              # points; a fifth of a repair goes to the makers of its parts
TRUER, TRUER_BY = 2 / 3, 3                      # a repair that touches so much less of the old text replaces another
FIELDS = {"height", "prev", "kind", "body", "miner", "as", "sig", "seen", "next", "order", "time", "result", "hash", "site_sig"}
RULE = ("Programs in C up to 2005, in source form, with a licence that allows changing and passing them on, that need no window "
        "system, network, device or part of Linux, and that a plain script does not wake: from 4.4BSD-Lite2, Debian main "
        "(2.0 to 3.1) and the ibiblio Linux archive. More can be added, at the end, from collections that fit this rule.")


def block_hash(block):
    return sha256(canonical({k: v for k, v in block.items() if k not in ("hash", "site_sig")}))


def message(genesis, d):
    """What a miner signs."""
    return "\n".join(["runsagain " + d["kind"], genesis, d["seen"], d["next"] or "-", d["as"], sha256(canonical(d["body"]))])


def signed(miner, text, sig):
    """True for a right signature; miners known by a secret carry none, only the site's word."""
    if re.fullmatch(r"site-[0-9a-f]{40}", miner):
        return sig == ""
    if not re.fullmatch(r"[0-9a-f]{64}", miner) or not re.fullmatch(r"[0-9a-f]{128}", sig):
        return False
    return ed25519.verify(bytes.fromhex(miner), text.encode(), bytes.fromhex(sig))


def first_block(pieces, site_key, time):
    block = {"height": 0, "prev": "", "name": "runsagain", "list": pieces.sha256, "kit": kit_hash(), "time": time, "site": site_key,
             "rule": RULE, "numbers": [OPEN_AT_START, OPENED_PER_BLOCK, GROWTH, BASE, CRACK, PART_SHARE, TRUER_BY]}
    return block | {"hash": block_hash(block)}


def read_part(d):
    only(d, "a part", {"name", "says", "files", "test", "shows"}, {"name", "says", "files", "test", "shows"})
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,30}", str(d["name"])):
        raise Refused("name of a part: 3 to 31 small letters, digits and hyphens")
    files = d["files"]
    if not isinstance(files, dict) or not 1 <= len(files) <= 6 or not all(isinstance(b, str) for b in files.values()):
        raise Refused("files of a part: 1 to 6 texts by name")
    for name, text in files.items():
        if clean_path(name) != name or not re.fullmatch(r"([\w-]+/)?[\w-]+\.[ch]", name) or "main(" in text.replace(" ", ""):
            raise Refused(f"{name}: a part has .c and .h files without a main()")
        if any(len(line) > 200 for line in text.split("\n")) or not all(ord(c) < 256 for c in text):
            raise Refused(f"{name}: lines of at most 200 plain characters")
    if sum(t.count("\n") for t in files.values()) > 600:
        raise Refused("a part has at most 600 lines")
    if not isinstance(d["test"], str) or len(d["test"]) > 8000:
        raise Refused("test is a C program with main() that uses the part")
    return {"name": d["name"], "says": words(d, "says", 20, 400), "files": dict(sorted(files.items())), "test": d["test"],
            "shows": read_example({"shows": d["shows"]})["shows"]}


class Ledger:
    def __init__(self, pieces, genesis):
        if genesis != first_block(pieces, genesis.get("site"), genesis.get("time")):
            raise Refused("block 0: it does not fit the list, the kit or the rules of this program")
        self.pieces, self.blocks = pieces, [genesis]
        self.opened, self.standing = {}, {}     # piece -> height
        self.points, self.names = {}, {}
        self.reached = {}                       # piece -> old functions that some example reaches
        self.known, self.cracks = {}, {}        # piece -> [example], piece -> [(height, example)] not yet mended
        self.crashed = {}                       # piece -> [example] that crashed some repair, mended or not
        self.earned = {}                        # height of a repair -> [miner, points it still holds]
        self.replaced = {}                      # height -> height of the repair that took its place
        self.next_in_list = 0
        for _ in range(OPEN_AT_START):
            self.open_next(0)

    # ---- the queue

    def open_next(self, height, piece=None):
        while piece is None and self.next_in_list < len(self.pieces.order):
            if self.pieces.order[self.next_in_list] not in self.opened:
                piece = self.pieces.order[self.next_in_list]
            self.next_in_list += 1
        if piece:
            self.opened.setdefault(piece, height)

    @property
    def head(self):
        return self.blocks[-1]

    def is_open(self, piece):
        return piece in self.opened and piece not in self.standing

    def may_open(self, piece):
        return piece in self.pieces and self.pieces.lines[piece]["mine"] and piece not in self.opened

    def age(self, piece):
        return len(self.blocks) - 1 - self.opened.get(piece, len(self.blocks) - 1)

    def with_age(self, piece, points):
        return points + points * self.age(piece) // GROWTH

    # ---- judging

    def part_files(self, heights):
        out = {}
        for h in heights:
            if not 0 < h < len(self.blocks) or self.blocks[h]["kind"] != "part":
                raise Refused(f"parts: block {h} holds no part")
            for name, text in self.blocks[h]["body"]["files"].items():
                out[f"parts/b{h}/{name}"] = text
        return out

    def read(self, kind, d):
        """The body in the form that is hashed and kept."""
        if kind == "part":
            return read_part({k: v for k, v in d.items() if k not in ("kind", "secret", "as", "miner", "sig", "seen", "next")})
        if d.get("piece") not in self.pieces:
            raise Refused(f"there is no piece {str(d.get('piece'))[:60]}")
        piece = self.pieces[d["piece"]]
        if kind == "visit":
            if piece.id not in self.standing:
                raise Refused(f"{piece.id} does not run yet: only a program that runs can be visited")
            return {"piece": piece.id, "example": read_example(d.get("example"))}
        return read_repair(d, piece) | read_rest(d, piece)

    def judge(self, kind, body):
        """(result, program, files it finds, warnings of the linker), or Refused with the reason."""
        return getattr(self, "judge_" + kind)(body)

    def judge_part(self, body):
        files = {f"parts/b0/{n}": t for n, t in body["files"].items()}
        for w in (w for t in body["files"].values() for w in WORDS.findall(t)):
            if len(w) > 200:
                raise Refused("a part may not hold long texts")
        program, _ = build(as_bytes(files | {"test.c": body["test"]}), {"main": "test.c"}, ["parts/b0"])
        o = play(program, {}, [{"seed": 1}])[0]
        if "crash" in o:
            raise Refused(f"the test crashed: {o['crash']['why']} in {' < '.join(o['crash']['at'])}")
        missing = check_shows(body, o)
        if missing:
            raise Refused(f"the test does not show {missing[0]!r}. It shows:\n{o['screen'][:2000]}")
        return {"output": o["output"]}, None, None, []

    def judge_visit(self, body):
        piece = self.pieces[body["piece"]]
        own = self.blocks[self.standing[piece.id]]["body"]
        program, found, _, _ = make(piece, own, self.part_files(own["parts"]))
        e = body["example"]
        o = play(program, found, runs_of(piece.name, own["run"], [e]))[0]
        reached = old_functions(piece, o["reached"]["yes"])
        new = [f for f in reached if f not in self.reached[piece.id]]
        result = {"program": sha256(program), "output": o["output"], "of": self.standing[piece.id]}
        if "crash" in o:
            if self.cracks.get(piece.id):
                raise Refused("it crashes, but another crash of this program is waiting to be mended; mend that first")
            return result | {"crash": o["crash"]["why"], "at": o["crash"]["at"], "new": []}, None, None, []
        missing = check_shows(e, o)
        if missing:
            raise Refused(f"the screen does not show {missing[0]!r}. It {o['end']}, and shows:\n{o['screen'][:3000]}")
        if not new:
            raise Refused("this example reaches no old function that was not reached before, and nothing crashes")
        return result | {"new": new}, None, None, []

    def judge_repair(self, body):
        piece = self.pieces[body["piece"]]
        before = self.standing.get(piece.id)
        if not before and not self.is_open(piece.id):
            raise Refused(f"{piece.id} is not open")
        parts = self.part_files(body["parts"])
        result, program, found, used, notes = judge(piece, body, parts)
        if set(used) != set(body["parts"]):
            idle = sorted(set(body["parts"]) - set(used))
            raise Refused(f"the examples run nothing of the part in block {idle[0]}: leave it out of parts")
        if before:
            old = self.blocks[before]
            open_cracks = self.cracks.get(piece.id, [])
            seen = self.known[piece.id] + self.crashed.get(piece.id, [])
            for e, o in zip(seen, play(program, found, runs_of(piece.name, body["run"], seen), seconds=60)):
                if "crash" in o:
                    raise Refused(f"it crashes on an input that was sent before: {canonical(e)[:600]}")
                if open_cracks and e in self.known[piece.id] and check_shows(e, o):
                    raise Refused(f"an earlier example comes out differently: {canonical(e)[:600]} shows\n{o['screen'][:1500]}")
            truer = result["touched"] <= TRUER * old["result"]["touched"] and \
                old["result"]["touched"] - result["touched"] >= TRUER_BY and len(result["reached"]) >= len(old["result"]["reached"])
            if not open_cracks and not truer:
                raise Refused(f"{piece.id} runs since block {before}. Another repair takes its place only if it mends a crash, or if "
                              f"it touches at most two thirds as much of the old text (yours {result['touched']} lines, there "
                              f"{old['result']['touched']}), at least {TRUER_BY} lines less, and reaches as many old functions "
                              f"(yours {len(result['reached'])}, there {len(old['result']['reached'])})")
            result["instead_of"] = before
            result["mends"] = [h for h, _ in open_cracks]
        return result, program, found, notes

    # ---- points: only those of functions reached for the first time are new; the rest only moves

    def shares(self, block):
        """[(miner, points)], some of them negative, that this block moves or makes."""
        kind, r, miner = block["kind"], block["result"], block["miner"]
        if kind == "part":
            return []
        piece = block["body"]["piece"]
        if kind == "visit":
            if "crash" not in r:
                return [(miner, len(r["new"]))]
            holder, holds = self.earned[r["of"]]
            n = min(CRACK, holds)
            return [(holder, -n), (miner, n)]
        if "instead_of" in r:
            holder, holds = self.earned[r["instead_of"]]
            n = min(CRACK, holds) if r["mends"] else holds
            more = len(set(r["reached"]) - self.reached[piece])
            return [(holder, -n), (miner, n + more)]
        points = self.with_age(piece, BASE + len(r["reached"]))
        makers = sorted({self.blocks[h]["miner"] for h in block["body"]["parts"]} - {miner})
        part = points // PART_SHARE // len(makers) if makers else 0
        return [(miner, points - part * len(makers))] + [(m, part) for m in makers]

    def add(self, block, judged=None):
        """Checks a finished block against everything before it, and takes it in. judged is the result
        when this program has just made it, or trusts the site that did."""
        height = len(self.blocks)

        def need(right, why):
            if not right:
                raise Refused(f"block {height}: {why}")
        genesis = self.blocks[0]
        need(isinstance(block, dict) and set(block) == FIELDS and block["kind"] in ("repair", "visit", "part"), "it has other fields than it should")
        need(block["height"] == height and block["prev"] == self.head["hash"], "it does not follow the block before it")
        need(block["hash"] == block_hash(block), "its content was changed: the hash does not fit")
        need(ed25519.verify(bytes.fromhex(genesis["site"]), block["hash"].encode(), bytes.fromhex(block["site_sig"])), "the site's signature is wrong")
        need(any(b["hash"] == block["seen"] for b in self.blocks), "its miner saw another ledger")
        need(block["next"] == "" or self.may_open(block["next"]), f"{block['next']} cannot be opened")
        need(re.fullmatch(r"[a-z][a-z0-9-]{1,19}", block["as"]), "the name of its miner is odd")
        need(signed(block["miner"], message(genesis["hash"], block), block["sig"]), "the miner's signature is wrong")
        kind, body = block["kind"], block["body"]
        try:
            need(self.read(kind, body) == body, "its body is not in the form the rules ask for")
            result = judged or self.judge(kind, body)[0]
        except Refused as e:
            raise Refused(f"block {height}: {e}") from None
        need(result == block["result"], f"it says something else than what comes out here: {canonical(result)[:400]}")
        shares = self.shares(block)
        self.blocks.append(block)
        for miner, n in shares:
            self.points[miner] = self.points.get(miner, 0) + n
        self.names[block["miner"]] = block["as"]
        if kind != "part":
            self.take_in(block, shares)
        if block["next"]:
            self.open_next(height, block["next"])
        if kind == "repair" and "instead_of" not in result:
            for _ in range(OPENED_PER_BLOCK - bool(block["next"])):
                self.open_next(height)
        return shares

    def take_in(self, block, shares):
        piece, r, height = block["body"]["piece"], block["result"], block["height"]
        if block["kind"] == "visit":
            if "crash" in r:
                self.earned[r["of"]][1] += shares[0][1]
                self.cracks.setdefault(piece, []).append((height, block["body"]["example"]))
                self.crashed.setdefault(piece, []).append(block["body"]["example"])
            else:
                self.known[piece].append(block["body"]["example"])
                self.reached[piece] |= set(r["new"])
            return
        holds = shares[0][1]
        if "instead_of" in r:
            self.earned[r["instead_of"]][1] += shares[0][1]
            self.replaced[r["instead_of"]] = height
            holds = shares[1][1]
            if not r["mends"]:              # examples that rested on the other text need not hold any more
                self.known[piece] = []
        self.earned[height] = [block["miner"], holds]
        self.cracks[piece] = []
        self.known.setdefault(piece, []).extend(block["body"]["examples"])
        self.reached.setdefault(piece, set()).update(r["reached"])
        self.standing[piece] = height

    def repairs(self):
        """The blocks whose repairs stand, the newest first."""
        return [self.blocks[h] for h in sorted(self.standing.values(), reverse=True)]
