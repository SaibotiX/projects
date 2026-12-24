"""The site: keeps the ledger, puts blocks in order and hands out work."""
import json
import os
import random
import re
import threading
import time

from . import ed25519
from .judge import Refused, brief, judge, need
from .ledger import Ledger, block_hash, canonical, first_block, message, sha256, shown_hash, signed

PLACE_SECONDS = 120         # how long an earlier place keeps others waiting
PLACE_REST = 600            # after a place that nobody used, a piece takes no other for so long
AT_ONCE = 2                 # experiments at the same time


class Site:
    def __init__(self, shelves, folder, clock=time.time, first="commands"):
        self.shelves, self.folder, self.clock = shelves, folder, clock
        self.lock, self.busy = threading.RLock(), threading.BoundedSemaphore(AT_ONCE)
        self.places = {}                            # piece -> (commit, until, rest)
        os.makedirs(folder, exist_ok=True)
        key = folder + "/site.key"
        if not os.path.exists(key):
            with os.fdopen(os.open(key, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as out:
                out.write(os.urandom(32).hex())
        self.key = bytes.fromhex(open(key).read())
        self.public = ed25519.public(self.key).hex()
        blocks = self.read("ledger.jsonl")
        if not blocks:
            blocks = [first_block(shelves.named(first), self.public, int(clock()))]
            self.append("ledger.jsonl", blocks[0])
        if blocks[0]["site"] != self.public:
            raise SystemExit("site.key does not belong to this ledger")
        self.results = {entry["hash"]: entry["result"] for entry in self.read("results.jsonl")}
        self.ledger = Ledger(shelves, blocks[0])
        self.pieces = self.ledger.pieces
        for block in blocks[1:]:
            result = self.ledger.add(block, self.results.get(block["hash"]))
            if result and block["hash"] not in self.results:
                self.keep(block, result)

    def read(self, name):
        path = f"{self.folder}/{name}"
        return [json.loads(line) for line in open(path)] if os.path.exists(path) else []

    def append(self, name, record):
        with open(f"{self.folder}/{name}", "a") as out:
            out.write(canonical(record) + "\n")
            out.flush()
            os.fsync(out.fileno())

    def keep(self, block, result):
        self.results[block["hash"]] = result
        self.append("results.jsonl", {"hash": block["hash"], "result": result})

    def result(self, height):
        return self.results[self.ledger.blocks[height]["hash"]]

    def extend(self, name):
        """Puts one more shelf into the ledger."""
        shelf = self.shelves.named(name)
        need(shelf, f"there is no folder shelves/{name}")
        with self.lock:
            block = {"height": len(self.ledger.blocks), "prev": self.ledger.head["hash"], "shelf": shelf.sha256, "name": name, "time": int(self.clock())}
            block["hash"] = block_hash(block)
            block["site_sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
            self.ledger.add(block)
            self.append("ledger.jsonl", block)

    # ---- what agents ask

    def work(self, command=None, piece=None, skip=(), shelf=None):
        with self.lock:
            ledger = self.ledger
            if piece:
                need(ledger.is_open(piece), ledger.why_closed(piece))
            else:
                need(command is None or command in self.pieces.commands, f"no command {command!r} on the shelves")
                need(shelf is None or shelf in self.pieces.shelves, f"no shelf {shelf!r}; there are {sorted(self.pieces.shelves)}")
                choice = [name for c in ([command] if command else ledger.opened) for name in self.pieces.work(c)
                          if ledger.is_open(name) and name not in skip and shelf in (None, self.pieces[name]["shelf"])]
                need(choice, "nothing open there; ask /work without a command" if command else "every open piece is in skip")
                piece = random.choice(choice)
            item = self.pieces[piece]
            command = " ".join(item["command"])
            shown = [ledger.solved[name] for name in self.pieces.commands[command] if name in ledger.solved]
            kind = {"kind": "argument", "function": command, "argument": item["names"][0], "default": item["value"]} if item.get("kind") == "python" else {
                "kind": "switch", "command": item["command"], "names": item["names"], "value": item["value"]}
            return {"piece": piece, **kind,
                    "manual": item["manual"], "worth": ledger.worth(piece),
                    "whole_manual": "/manual?command=" + command.replace(" ", "%20"),
                    "scenes_of_this_command": [
                        {"block": height, "piece": ledger.blocks[height]["piece"],
                         "entry": {k: v for k, v in ledger.blocks[height]["entry"].items() if k != "says"}} for height in shown[-3:]],
                    "genesis": ledger.blocks[0]["hash"], "head": ledger.head["hash"]}

    def attempt(self, d):
        need(d.get("piece") in self.pieces, f"there is no piece {str(d.get('piece'))[:80]!r}")
        with self.busy:
            result = judge(self.pieces[d["piece"]], d.get("entry"))
        return {"difference": True, "differs_in": result["effect"], "with": brief(result["with"], 1500),
                "without": brief(result["without"], 1500), "now": "if this shows what the manual says, send it to /mine"}

    def identify(self, d):
        secret = d.get("secret")
        if secret:
            need(isinstance(secret, str) and len(secret) >= 16, "make up a secret of at least 16 characters and keep it for next time")
            return "site-" + sha256("switchboard miner " + secret)[:40], ""
        need(re.fullmatch(r"[0-9a-f]{64}", str(d.get("miner", ""))), "send miner (Ed25519 public key, 64 hex digits) and sig, or a secret")
        return d["miner"], str(d.get("sig", ""))

    def place(self, d):
        """An agent that does not trust the site shows only the hash of its signature first."""
        piece, commit, now = str(d.get("piece")), str(d.get("commit")), self.clock()
        need(re.fullmatch(r"[0-9a-f]{64}", commit), "commit is the SHA-256, in hex, of your hex signature")
        with self.lock:
            need(self.ledger.is_open(piece), self.ledger.why_closed(piece))
            held = self.places.get(piece)
            need(not held or now >= held[2], "somebody has or had a place here a short while ago; send to /mine directly")
            self.places[piece] = (commit, now + PLACE_SECONDS, now + PLACE_REST)
            receipt = {"piece": piece, "commit": commit, "head": self.ledger.head["hash"], "until": int(now + PLACE_SECONDS)}
            return receipt | {"site_sig": ed25519.sign(self.key, canonical(receipt).encode()).hex()}

    def mine(self, d):
        piece, entry, choice = str(d.get("piece")), d.get("entry"), str(d.get("next") or "")
        miner, sig = self.identify(d)
        with self.lock:
            ledger = self.ledger
            need(ledger.is_open(piece), ledger.why_closed(piece))
            need(not choice or ledger.may_open(choice), f"{choice!r} cannot be opened: unknown, open already or without work. See /closed")
            seen = str(d.get("seen") or ledger.head["hash"])
            need(any(b["hash"] == seen for b in ledger.blocks), "seen is not the hash of a block of this ledger")
        need(isinstance(entry, dict), "entry must be a JSON object")
        block = {"piece": piece, "entry": entry, "miner": miner, "sig": sig, "seen": seen, "next": choice}
        lines = message(ledger.blocks[0]["hash"], block)
        need(signed(miner, lines, sig), "the signature does not fit. These lines had to be signed:\n" + lines)
        self.wait_for(piece, sig)
        with self.busy:
            result = judge(self.pieces[piece], entry)
        with self.lock:
            need(ledger.is_open(piece), ledger.why_closed(piece))
            self.wait_for(piece, sig)
            need(not choice or ledger.may_open(choice), f"{choice} was opened by somebody else meanwhile; send it again without next")
            block |= {"height": len(ledger.blocks), "prev": ledger.head["hash"], "time": int(self.clock()),
                      "points": ledger.worth(piece), "from": ledger.source(entry, miner), "shown": shown_hash(result)}
            block["hash"] = block_hash(block)
            block["site_sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
            self.keep(block, result)
            self.append("ledger.jsonl", block)
            ledger.add(block, result)
            self.places.pop(piece, None)
        return {"mined": True, "height": block["height"], "points": ledger.shares(block)[miner], "scene_from_block": block["from"] or None,
                "your_points": ledger.points[miner], "miner": miner, "page": page_of(self.pieces[piece]), "hash": block["hash"]}

    def wait_for(self, piece, sig):
        held = self.places.get(piece)
        if held and self.clock() < held[1] and (not sig or sha256(sig) != held[0]):
            raise Refused(f"another agent took a place for this piece before you. Send this again in {int(held[1] - self.clock()) + 1} seconds")

    def closed(self, name=""):
        with self.lock:
            return {"commands": {c: len(self.pieces.work(c)) for c in self.pieces.commands
                                 if self.ledger.may_open(c) and name in c}}

    def standing(self):
        with self.lock:
            ledger = self.ledger
            total = sum(p["state"] == "open" for p in self.pieces.all.values())
            return {"blocks": len(ledger.solved), "miners": len(ledger.miners), "open_now": sum(ledger.waiting.values()), "to_do_in_all": total - len(ledger.solved),
                    "shown_by_a_plain_program": len(self.pieces.all) - total, "head": ledger.head["hash"], "genesis": ledger.blocks[0]["hash"]}


def page_of(piece):
    from urllib.parse import quote
    return "/" + quote(" ".join(piece["command"])) + "/" + quote(piece["names"][0], safe="")
