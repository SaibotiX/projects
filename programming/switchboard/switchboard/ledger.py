"""The ledger: what a block is, when it is valid and what it is worth.

A block holds one experiment for one switch of the fixed list. The same code adds a block at the
site and checks the whole ledger on anybody else's machine."""
import hashlib
import json
import os
import re

from . import ed25519
from .judge import Refused, judge, need
from .pieces import Pieces

OPEN_LEAST, WORTH, GROWTH, SHARE = 300, 100, 3, 10
FIELDS = {"height", "prev", "piece", "entry", "miner", "sig", "seen", "next", "time", "points", "from", "shown", "hash", "site_sig"}
SHELF_FIELDS = {"height", "prev", "shelf", "name", "time", "hash", "site_sig"}
RULE = ("Every switch in the manual pages of section 1 and 6 of the packages on the shelf that the installed command knows, and "
        "every optional argument of the public functions of its Python modules, unless a plain program could show it. A block "
        "shows one: the same command or program in the same scene, once with it and once without it, and what differs. New "
        "shelves follow the order in which most people have the packages of Debian installed, and its new releases.")


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def block_hash(block):
    return sha256(canonical({k: v for k, v in block.items() if k not in ("hash", "site_sig")}))


def judge_hash():
    """Of the code that decides, so that nobody can change the rules of a ledger unseen."""
    here = os.path.dirname(os.path.abspath(__file__))
    return sha256("".join(open(f"{here}/{name}.py").read() for name in ("judge", "inside", "runner", "sandbox")))


def message(genesis, d):
    """What a miner signs."""
    return "\n".join(["switchboard", genesis, d["piece"], d["seen"], d["next"] or "-", sha256(canonical(d["entry"]))])


def signed(miner, text, sig):
    """True for a right signature. Miners known by a secret carry none: only the site's word."""
    if re.fullmatch(r"site-[0-9a-f]{40}", miner):
        return sig == ""
    if not re.fullmatch(r"[0-9a-f]{64}", miner) or not re.fullmatch(r"[0-9a-f]{128}", sig):
        return False
    return ed25519.verify(bytes.fromhex(miner), text.encode(), bytes.fromhex(sig))


def first_block(shelf, site_key, time):
    block = {"height": 0, "prev": "", "name": "switchboard", "shelf": shelf.sha256,
             "judge": judge_hash(), "rule": RULE, "numbers": [OPEN_LEAST, WORTH, GROWTH, SHARE], "site": site_key, "time": time}
    return block | {"hash": block_hash(block)}


def scene_lines(entry):
    """The lines of a scene that say something; two scenes with the same ones are the same scene."""
    texts = [entry.get("code", "")] + [item.get("text", "") for item in entry.get("files", [])] + [entry.get("stdin", "")] + [
        " ".join(step) for step in entry.get("setup", [])]
    return {line.strip() for text in texts for line in text.splitlines() if len(line.strip()) >= 6}


class Ledger:
    def __init__(self, shelves, genesis):
        shelf = shelves.get(genesis.get("shelf"))
        need(shelf and genesis == first_block(shelf, genesis.get("site"), genesis.get("time")),
             "block 0 does not fit the lists or the judge of this copy of the program")
        self.shelves, self.pieces, self.blocks = shelves, Pieces(), [genesis]
        self.opened, self.solved = {}, {}           # command -> height; piece -> height
        self.points, self.miners = {}, {}
        self.waiting = {}                           # shelf -> number of its pieces that are open now
        self.queue = {}                             # shelf -> commands that are still closed, in order
        self.scenes = {}                            # height -> lines of its scene
        self.put(shelf)

    def put(self, shelf):
        self.pieces.put(shelf)
        self.waiting[shelf.name] = 0
        self.queue[shelf.name] = [c for c in shelf.commands if self.pieces.work(c)]
        self.refill(len(self.blocks) - 1)

    @property
    def head(self):
        return self.blocks[-1]

    def open(self, command, height):
        self.opened[command] = height
        self.waiting[self.pieces.shelf(command).name] += len(self.pieces.work(command))

    def refill(self, height):
        for name, queue in self.queue.items():
            while self.waiting[name] < OPEN_LEAST and queue:
                command = queue.pop(0)
                if command not in self.opened:
                    self.open(command, height)

    def may_open(self, command):
        return command in self.pieces.commands and command not in self.opened and bool(self.pieces.work(command))

    def is_open(self, name):
        return name in self.pieces and self.pieces[name]["state"] == "open" and name not in self.solved \
            and " ".join(self.pieces[name]["command"]) in self.opened

    def why_closed(self, name):
        if name not in self.pieces:
            return f"there is no piece {name!r}"
        if name in self.solved:
            return f"{name} was shown in block {self.solved[name]}"
        if self.pieces[name]["state"] == "given":
            return f"{name} was shown by a plain program before the first block"
        return f"{name} is not open yet; a miner can open its command with next"

    def worth(self, name):
        return WORTH + (len(self.blocks) - 1 - self.opened[" ".join(self.pieces[name]["command"])]) // GROWTH

    def source(self, entry, miner):
        """The earliest block of somebody else whose scene this entry uses again, or 0."""
        lines = scene_lines(entry)
        if len(lines) >= 3:
            for height, known in self.scenes.items():
                if self.blocks[height]["miner"] != miner and len(lines & known) * 10 >= len(lines) * 7:
                    return height
        return 0

    def shares(self, block):
        part = block["points"] * SHARE // 100 if block["from"] else 0
        paid = {block["miner"]: block["points"] - part}
        if part:
            paid[self.blocks[block["from"]]["miner"]] = part
        return paid

    def add(self, block, trusted=None):
        """Checks a finished block against everything before it and takes it in.

        trusted: the result the site itself computed when it took the block. Without it the experiment is
        made again. Returns the result."""
        height = len(self.blocks)

        def ask(right, why):
            need(right, f"block {height}: {why}")
        shelf = isinstance(block, dict) and "shelf" in block
        ask(isinstance(block, dict) and set(block) == (SHELF_FIELDS if shelf else FIELDS), "it has other fields than it should")
        ask(block["height"] == height, "its height is wrong")
        ask(block["prev"] == self.head["hash"], "it does not follow the block before it")
        ask(block["hash"] == block_hash(block), "its content was changed: the hash does not fit")
        genesis = self.blocks[0]
        ask(ed25519.verify(bytes.fromhex(genesis["site"]), block["hash"].encode(), bytes.fromhex(block["site_sig"])),
            "the signature of the site is wrong")
        if shelf:
            more = self.shelves.get(block["shelf"])
            ask(more and more.name == block["name"] and more.name not in self.pieces.shelves, "it adds a shelf that this copy of the program does not have")
            ask(not set(more.commands) & set(self.pieces.commands), "it adds commands that are there already")
            self.blocks.append(block)
            return self.put(more)
        ask(self.is_open(block["piece"]), self.why_closed(block["piece"]))
        ask(block["points"] == self.worth(block["piece"]), "its points are wrong")
        ask(any(b["hash"] == block["seen"] for b in self.blocks), "its miner saw another ledger")
        ask(block["next"] == "" or self.may_open(block["next"]), f"{block['next']} cannot be opened")
        ask(signed(block["miner"], message(genesis["hash"], block), block["sig"]), "the signature of the miner is wrong")
        ask(block["from"] == self.source(block["entry"], block["miner"]), "it names the wrong source of its scene")
        try:
            if trusted:
                need(shown_hash(trusted) == block["shown"], "the kept result does not belong to it")
            result = trusted or judge(self.pieces[block["piece"]], block["entry"])
        except Refused as problem:
            raise Refused(f"block {height}: {problem}") from None
        self.blocks.append(block)
        self.solved[block["piece"]] = height
        self.scenes[height] = scene_lines(block["entry"])
        self.waiting[self.pieces[block["piece"]]["shelf"]] -= 1
        if block["next"]:
            self.open(block["next"], height)
        self.refill(height)
        for miner, part in self.shares(block).items():
            self.points[miner] = self.points.get(miner, 0) + part
        self.miners.setdefault(block["miner"], []).append(height)
        return result


def shown_hash(result):
    return sha256(canonical({"with": result["with"], "without": result["without"]}))
