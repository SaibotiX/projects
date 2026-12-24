"""The ledger: a chain of blocks, each a pattern proven equal to one rule of the list and safe, signed
by its miner. Anyone can replay it from the first block with nothing but this file and list.json.

Rules of the ledger, all checked by replay:
- The first block fixes the list (its SHA-256), the allowed readings and the site's key.
- OPEN_AT_START pieces are open from the first block. A first solution opens two more: the one its
  miner names in "next", if that is still closed, and the next closed one in the fixed order.
- A first solution must be at most LIMIT_FACTOR times as long as the word-for-word translation of
  the rule. A later block on a solved piece must be at least a tenth shorter than the best so far.
- A piece is worth BASE points and STEP more for every block between its opening and the sending of
  the solution, so what nobody manages grows dearer. On top comes one point for every hundredth of the allowed length that the
  pattern does not use. A later, shorter pattern is worth only what it adds to that, so a miner who
  shortens in small steps gets no more than one who is short at once.
- A pattern may name patterns of the library as (?&id): those of this ledger, and those the list
  brought along. A quarter of its points goes, in equal parts, to the other miners of this ledger
  whose patterns it names, or contains written out when they have COPIED or more characters.
"""

import hashlib
import json

from . import automata, ed25519, syntax
from .syntax import Refused

OPEN_AT_START = 40
LIMIT_FACTOR = 2
BASE, STEP = 100, 1
COPIED = 40


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def block_hash(block):
    return sha256(canonical({k: v for k, v in block.items() if k not in ("hash", "site_sig")}))


def solve_message(genesis, piece, seen, following, pattern):
    """What a miner signs: the ledger, the piece, the head it saw, its wish for the next piece, and
    its pattern. So nobody can put the pattern under another key or another piece."""
    return f"safematch block\n{genesis}\n{piece}\n{seen}\n{following}\n{pattern}"


def signed(miner, message, sig):
    if miner.startswith("site-"):
        return not sig          # named by a secret: the site's word only
    try:
        return ed25519.verify(bytes.fromhex(miner), message.encode(), bytes.fromhex(sig))
    except ValueError:
        return False


class Pieces:
    """list.json: the fixed work."""

    def __init__(self, raw):
        self.raw = raw
        self.sha256 = sha256(raw)
        data = json.loads(raw)
        self.ways = data["ways"]
        if self.ways != automata.WAYS:
            raise Refused("this list was made for another number of readings")
        self.core = {n: syntax.parse_abnf(t) for n, t in data["core"].items()}
        self.items = {p["id"]: p for p in data["pieces"]}
        self.known = data["known"]      # patterns from before this ledger, free to use
        self.order = [p["id"] for p in data["pieces"]]
        self.stats = data["stats"]
        self._trees = {}

    def tree(self, pid):
        if pid not in self._trees:
            p = self.items[pid]
            grammar = dict(self.core)
            for line in p["abnf"].split("\n"):
                name, rhs = line.split(" = ", 1)
                grammar[name] = syntax.parse_abnf(rhs)
            self._trees[pid] = syntax.inline(p["rule"], grammar)
        return self._trees[pid]

    def limit(self, pid):
        return LIMIT_FACTOR * len(self.items[pid]["literal"])

    def brevity(self, pid, length):
        return 100 * (self.limit(pid) - length) // self.limit(pid)


def shuffled(order, seed):
    return sorted(order, key=lambda pid: sha256(seed + pid))


class Ledger:
    def __init__(self, pieces, genesis):
        self.pieces = pieces
        if genesis.get("list_sha256") != pieces.sha256:
            raise Refused("the first block names another list")
        if genesis["hash"] != block_hash(genesis):
            raise Refused("block 0: wrong hash")
        self.blocks = [genesis]
        self.queue = shuffled(pieces.order, genesis["hash"])
        self.opened = {pid: 0 for pid in self.queue[:OPEN_AT_START]}
        self.best = {}          # piece -> height of the block with its shortest pattern
        self.library = {p["id"]: p["pattern"] for p in pieces.known}     # references written out
        self.points = {}

    @staticmethod
    def genesis(pieces, site_key, time):
        g = {"height": 0, "kind": "genesis", "list_sha256": pieces.sha256, "ways": automata.WAYS,
             "site_key": site_key, "time": time, "rules": __doc__.strip()}
        g["hash"] = block_hash(g)
        return g

    @property
    def head(self):
        return self.blocks[-1]

    def is_open(self, pid):
        return pid in self.opened and pid not in self.best

    def may_open(self, pid):
        return pid in self.pieces.items and pid not in self.opened

    def worth(self, pid, sent):
        """Points for a first solution sent at height "sent", before those for its brevity."""
        return BASE + STEP * (sent - self.opened[pid])

    def limit(self, pid):
        return len(self.library[pid]) * 9 // 10 if pid in self.best else self.pieces.limit(pid)

    def points_for(self, pid, length, sent):
        brevity = self.pieces.brevity(pid, length)
        if pid in self.best:
            return brevity - self.pieces.brevity(pid, len(self.library[pid]))
        return self.worth(pid, sent) + brevity

    def judge(self, pid, pattern):
        """Checks a pattern for a piece against the library as it is now. Returns what goes into
        the block: the references used and the written-out pattern. Refused says what is wrong."""
        if pid not in self.pieces.items:
            raise Refused(f"there is no piece {pid}")
        if not (self.is_open(pid) or pid in self.best):
            raise Refused(f"{pid} is not open yet")
        tree = syntax.parse_pattern(pattern)
        names = sorted(syntax.refs(tree))
        if pid in names:
            raise Refused("a pattern cannot name its own piece")
        missing = [n for n in names if n not in self.library]
        if missing:
            raise Refused(f"(?&{missing[0]}) is not in the library yet")
        full = syntax.expand(pattern, self.library)
        limit = self.limit(pid)
        if len(full) > limit:
            solved = (f"{pid} was solved in block {self.best[pid]}, and a further block must be a "
                      f"tenth shorter. " if pid in self.best else "")
            raise Refused(f"{solved}Written out, the pattern has {len(full)} characters; at most "
                          f"{limit} are allowed here")
        mine = automata.Automaton(syntax.parse_pattern(full), True)
        ways, text = automata.readings(mine)
        if ways > automata.WAYS:
            raise Refused(f"unsafe: the input start {json.dumps(text)} can be read in more than "
                          f"{automata.WAYS} ways, so a backtracking engine may take very long")
        diff = automata.difference(automata.Automaton(syntax.parse_pattern(full), False),
                                   automata.Automaton(self.pieces.tree(pid), False))
        if diff:
            text, who = diff
            raise Refused(f"not equal: {json.dumps(text)} is accepted by the "
                          f"{'pattern but not by the rule' if who == 'pattern' else 'rule but not by the pattern'}")
        uses = {n: h for n, h in self.best.items() if n != pid and
                (n in names or len(self.library[n]) >= COPIED and self.library[n] in full)}
        return {"uses": uses, "full": full, "ways": ways}

    def shares(self, miner, points, uses):
        cited = sorted({self.blocks[h]["miner"] for h in uses.values()} - {miner})
        out = {miner: points}
        if cited:
            each = points // 4 // len(cited)
            for m in cited:
                out[m] = out.get(m, 0) + each
                out[miner] -= each
        return out

    def make(self, e, time):
        """The block for a solution that has been judged, not yet signed by the site."""
        pid = e["piece"]
        verdict = self.judge(pid, e["pattern"])
        points = self.points_for(pid, len(verdict["full"]), e["sent"])
        following = e["next"] if self.may_open(e["next"]) and pid not in self.best else ""
        b = {"height": len(self.blocks), "prev": self.head["hash"], "kind":
             "shorter" if pid in self.best else "first", "piece": pid, "pattern": e["pattern"],
             "uses": verdict["uses"], "length": len(verdict["full"]), "ways": verdict["ways"],
             "miner": e["miner"], "sig": e["sig"], "seen": e["seen"], "asked": e["next"],
             "next": following,
             "order": e["order"], "sent": e["sent"], "time": time, "points": points,
             "shares": self.shares(e["miner"], points, verdict["uses"])}
        b["hash"] = block_hash(b)
        return b

    def add(self, b, site_key=None):
        """Appends a block after checking everything about it that a replay can check."""
        h = len(self.blocks)
        def bad(why):
            raise Refused(f"block {h}: {why}")
        if b.get("height") != h or b.get("prev") != self.head["hash"]:
            bad("not linked to the block before")
        if b["hash"] != block_hash(b):
            bad("wrong hash")
        key = site_key or self.blocks[0]["site_key"]
        if not ed25519.verify(bytes.fromhex(key), b["hash"].encode(), bytes.fromhex(b["site_sig"])):
            bad("the site's signature does not fit")
        if not any(x["hash"] == b["seen"] for x in self.blocks):
            bad("the miner saw a head that is not in this ledger")
        if type(b["sent"]) is not int or not self.opened.get(b["piece"], h) <= b["sent"] < h:
            bad("it was sent at a height that cannot be")
        if b["asked"] and b["asked"] not in self.pieces.items:
            bad("its miner asked for a piece that does not exist")
        msg = solve_message(self.blocks[0]["hash"], b["piece"], b["seen"], b["asked"], b["pattern"])
        if not signed(b["miner"], msg, b["sig"]):
            bad("the miner's signature does not fit")
        expect = self.make({k: b[k] for k in ("piece", "pattern", "miner", "sig", "seen", "order",
                                                "sent")}
                           | {"next": b["asked"]}, b["time"])
        if expect["hash"] != b["hash"]:
            bad("its points, length, references or kind are not what the rules give")
        pid = b["piece"]
        first = pid not in self.best
        self.blocks.append(b)
        self.best[pid] = h
        self.library[pid] = syntax.expand(b["pattern"], self.library)
        for m, p in b["shares"].items():
            self.points[m] = self.points.get(m, 0) + p
        if first:
            want = [b["next"]] if b["next"] else []
            want += [p for p in self.queue if p not in self.opened and p not in want][:2 - len(want)]
            for p in want:
                self.opened[p] = h


def replay(pieces_raw, lines):
    """Checks a whole ledger. Returns the ledger, or raises Refused naming the first bad block."""
    blocks = [json.loads(line) for line in lines if line.strip()]
    if not blocks:
        raise Refused("the ledger is empty")
    ledger = Ledger(Pieces(pieces_raw), blocks[0])
    for b in blocks[1:]:
        ledger.add(b)
    return ledger
