"""The site: keeps the ledger, puts blocks in order, and hands out the work."""

import base64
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
from .build import Refused
from .ledger import Ledger, block_hash, first_block, message, signed
from .machine import play
from .repair import (as_bytes, canonical, make, measure, apply, monkeys, number, old_functions, read_example, read_repair, read_run,
                     runs_of, sha256, check_shows)

PLACE_SECONDS = 180     # how long a place in the order is kept for its repair, and others wait at most
AT_ONCE = 2             # builds that run at the same time
KINDS = ("repair", "visit", "part")
WOKEN = Path(__file__).resolve().parent.parent / "woken.json"


class Site:
    def __init__(self, pieces, folder, clock=time.time):
        self.pieces, self.folder, self.clock = pieces, Path(folder), clock
        self.lock, self.busy = threading.RLock(), threading.BoundedSemaphore(AT_ONCE)
        (self.folder / "programs").mkdir(parents=True, exist_ok=True)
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
        for b in blocks[1:]:        # this site judged them itself; "check" does it again
            self.ledger.add(b, judged=b["result"])
            if b["kind"] == "repair" and not (self.folder / "programs" / f"{b['height']}.wasm").exists():
                own = b["body"]
                program, found, _, _ = make(pieces[own["piece"]], own, self.ledger.part_files(own["parts"]))
                self.keep(b["height"], program, found)
        self.woken = {}             # programs that needed no repair, chosen and described by hand
        for own in json.loads(WOKEN.read_text()) if WOKEN.exists() else []:
            if own["piece"] in pieces:
                self.woken[own["piece"]] = own
                if not (self.folder / "programs" / f"{self.slug(own['piece'])}.wasm").exists():
                    program, found, _, _ = make(pieces[own["piece"]], own, {})
                    self.keep(self.slug(own["piece"]), program, found)
        self.places, self.held, self.seen_at = [], [], {}
        self.order = max([b.get("order", 0) for b in blocks], default=0)
        for e in self.lines("waiting.jsonl"):
            self.order = max(self.order, e["order"])
            if e["kind"] == "place":
                self.places.append(e)

    def lines(self, name):
        path = self.folder / name
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def append(self, name, record):
        with open(self.folder / name, "a") as f:
            f.write(canonical(record) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def keep(self, height, program, found):
        base = str(self.folder / "programs" / str(height))
        Path(base + ".json").write_text(json.dumps({p: base64.b64encode(b).decode() for p, b in found.items()}))
        Path(base + ".wasm").write_bytes(program)

    @staticmethod
    def slug(piece):
        return "w-" + piece.replace("/", "-")

    def own(self, piece):
        """The recipe, run and words of a program that runs."""
        return self.ledger.blocks[self.ledger.standing[piece]]["body"] if piece in self.ledger.standing else self.woken.get(piece)

    def program(self, piece):
        """What the page needs to run a program, or None."""
        height, own = self.ledger.standing.get(piece), self.own(piece)
        if not own and piece in self.ledger.opened:
            return {"id": piece, "name": self.pieces.lines[piece]["name"], "waits": self.pieces[piece].script_says[:3000]}
        return {"id": piece, "name": self.pieces.lines[piece]["name"], "block": height or self.slug(piece), "run": own["run"]} if own else None

    def receipt(self, d):
        """d with the site's signature, so that the site cannot deny it."""
        return d | {"site_sig": ed25519.sign(self.key, canonical(d).encode()).hex()}

    # ---- what agents send

    def identify(self, d):
        """The miner's name. A key signs; a secret makes a name on the site's word only."""
        if d.get("secret"):
            if not isinstance(d["secret"], str) or len(d["secret"]) < 16:
                raise Refused("make up a secret of at least 16 characters, and keep it for next time")
            return "site-" + sha256("runsagain miner " + d["secret"])[:40], ""
        if not re.fullmatch(r"[0-9a-f]{64}", str(d.get("miner", ""))):
            raise Refused("send a secret, or miner (your Ed25519 public key, 64 hex digits) and sig")
        return d["miner"], str(d.get("sig", ""))

    def attempt(self, d):
        """Builds and plays without keeping anything. d is a repair as far as it has got, or a part."""
        if d.get("kind") == "part":
            with self.busy:
                self.ledger.judge("part", self.ledger.read("part", d))
            return {"test": "it shows what it should: send it to /mine"}
        piece = self.piece(d)
        before = self.ledger.standing.get(piece.id)
        if before and not any(d.get(k) for k in ("changes", "recipe", "place")):
            d = self.ledger.blocks[before]["body"] | d      # to look at a program that runs already
        own = read_repair(d, piece)
        run = read_run(d.get("run") or {})
        examples = d.get("examples") or [{"keys": ""}]
        if not isinstance(examples, list) or len(examples) > 8:
            raise Refused("examples: at most 8")
        examples = [read_example(e, shows=isinstance(e, dict) and "shows" in e) for e in examples]
        with self.busy:
            program, found, notes, _ = make(piece, own, self.ledger.part_files(own["parts"]))
            outcomes = play(program, found, runs_of(piece.name, run, examples))
            bad = monkeys(program, found, piece.name, run, examples, sha256(program)) if d.get("monkeys") else None
        reached, names, out = set(), set(), []
        for e, o in zip(examples, outcomes):
            reached |= set(o["reached"]["yes"])
            names |= set(o["reached"]["yes"]) | set(o["reached"]["no"])
            r = {"end": o["end"], "screen": o["screen"][:7000], "seconds": o["time"] / 1000}
            if o["text"].count("\n") > 24 and "\x1b" not in o["text"]:
                r["all_text"] = o["text"].replace("\r", "")[:9000]
            if "crash" in o:
                r["crash"] = o["crash"]
            if o["unread"]:
                r["keys_not_read"] = o["unread"]
            if o["wrote"]:
                r["files_written"] = o["wrote"][:20]
            if "shows" in e:
                r["not_shown"] = check_shows(e, o)
            out.append(r)
        answer = {"builds": True, "size": len(program), "examples": out}
        every = old_functions(piece, names)
        yes = old_functions(piece, reached)
        answer["old_functions"] = {"reached": len(yes), "of": len(every), "not_reached": [f for f in every if f not in yes][:80]}
        if notes:
            answer["linker_warns"] = notes[:12]
        try:
            answer["changes"] = measure(piece.files, apply(piece.files, own["changes"]), piece.about["lines"])[0]
        except Refused as e:
            answer["but"] = str(e)
        if d.get("monkeys"):
            answer["monkeys"] = {"crashed": bad[1], "with": bad[0]} if bad else "nothing crashed"
        return answer

    def place(self, d):
        if not re.fullmatch(r"[0-9a-f]{64}", str(d.get("commit", ""))):
            raise Refused("commit is the SHA-256, in hex, of the hex text of your signature")
        with self.lock:
            self.piece(d)
            now = self.clock()
            self.places = [p for p in self.places if p["until"] > now]
            if len(self.places) >= 1000:
                raise Refused("too many places are taken at the moment: try again in some minutes")
            self.order += 1
            p = {"kind": "place", "order": self.order, "piece": d["piece"], "commit": d["commit"], "until": int(now) + PLACE_SECONDS}
            self.places.append(p)
            self.append("waiting.jsonl", p)
            return self.receipt(p)

    def mine(self, d):
        """Takes a block of any kind: judges it, waits for earlier places, and seals it."""
        kind = d.get("kind") or "repair"
        if kind not in KINDS:
            raise Refused(f"kind is one of {', '.join(KINDS)}")
        miner, sig = self.identify(d)
        name = d.get("as") or "nameless"
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,19}", name):
            raise Refused('"as" is a name for your blocks: 2 to 20 small letters, digits and hyphens')
        ledger = self.ledger
        with self.lock:
            body = ledger.read(kind, d)
            own = {"kind": kind, "body": body, "miner": miner, "as": name, "sig": sig, "next": d.get("next") or "",
                   "seen": d.get("seen") or ("" if sig else ledger.head["hash"])}
            text = message(ledger.blocks[0]["hash"], own)
            if not signed(miner, text, sig):
                raise Refused("the signature does not fit. The signed text is:\n" + text)
            if not any(b["hash"] == own["seen"] for b in ledger.blocks):
                raise Refused("seen must be the hash of a block of this ledger: the head you were given")
            if own["next"] and not ledger.may_open(own["next"]):
                raise Refused(f"next: {own['next']} is not closed. Send it again without next or with another: GET /closed shows some")
            if any(h["miner"] == miner and h["body"] == body for h in self.held):
                raise Refused("this is already waiting")
            piece = body.get("piece")
            place = next((p for p in self.places if p["piece"] == piece and sig and p["commit"] == sha256(sig) and p["until"] > self.clock()), None)
            self.order += not place
            own |= {"order": place["order"] if place else self.order, "time": int(self.clock())}
            seen_state = self.state_of(piece)
        with self.busy:
            judged = ledger.judge(kind, body)
        with self.lock:
            own |= {"judged": judged, "state": seen_state}
            self.held.append(own)
            self.settle()
            block = next((b for b in reversed(ledger.blocks) if b.get("order") == own["order"]), None)
            if block:
                shares = own["shares"]
                out = {"mined": block["height"], "hash": block["hash"], "points": sum(n for m, n in shares if m == miner)}
                if kind == "repair":
                    out |= {"reached": len(block["result"]["reached"]), "of": block["result"]["functions"], "see": f"/p/{piece}",
                            "opened": [p for p, h in ledger.opened.items() if h == block["height"]]}
                if any(m != miner for m, _ in shares):
                    out["points_of_others"] = {m[:13]: n for m, n in shares if m != miner}
                if "crash" in block["result"]:
                    out["crash"] = "you found a crash; whoever mends it, you too, gets its points"
                return out
            if "refused" in own:
                raise Refused(own["refused"])
            return self.receipt({"waiting": piece, "order": own["order"], "until": self.waits_until(own),
                                 "why": "somebody took an earlier place for this piece; if nothing right comes from there, the block is yours"})

    def state_of(self, piece):
        """Changes when a block about this piece is added."""
        return sum(b.get("body", {}).get("piece") == piece for b in self.ledger.blocks) if piece else 0

    def waits_until(self, e):
        return max([p["until"] for p in self.places if p["piece"] == e["body"].get("piece") and p["order"] < e["order"] and
                    p["until"] > self.clock()], default=0)

    def settle(self):
        """Makes blocks of what need not wait any longer, the earliest first."""
        with self.lock:
            for e in sorted(self.held, key=lambda e: e["order"]):
                if self.waits_until(e):
                    continue
                self.held.remove(e)
                try:
                    if self.state_of(e["body"].get("piece")) != e["state"]:
                        e["judged"] = self.ledger.judge(e["kind"], e["body"])   # somebody was earlier: does it still hold?
                    if e["next"] and not self.ledger.may_open(e["next"]):
                        raise Refused("next was opened by somebody else meanwhile: send it again without")
                    result, program, found, _ = e["judged"]
                    block = {k: e[k] for k in ("kind", "body", "miner", "as", "sig", "seen", "next", "order", "time")}
                    block |= {"height": len(self.ledger.blocks), "prev": self.ledger.head["hash"], "result": result}
                    block["hash"] = block_hash(block)
                    block["site_sig"] = ed25519.sign(self.key, block["hash"].encode()).hex()
                    e["shares"] = self.ledger.add(block, judged=result)
                except Refused as why:
                    e["refused"] = str(why)
                    print(f"refused: {why}"[:300], file=sys.stderr)
                    continue
                if program:
                    self.keep(block["height"], program, found)
                self.append("ledger.jsonl", block)

    # ---- what agents ask for

    def piece(self, d):
        if not isinstance(d.get("piece"), str) or d["piece"] not in self.pieces:
            raise Refused(f"there is no piece {str(d.get('piece'))[:60]}")
        return self.pieces[d["piece"]]

    def pick(self, skip, shelf, largest):
        """An open piece for whoever asks: one that few have looked at lately, so that agents spread out."""
        now = self.clock()
        self.seen_at = {p: [t for t in ts if t > now - 1800] for p, ts in self.seen_at.items()}
        free = [p for p in self.ledger.opened if self.ledger.is_open(p) and p not in skip and
                (not shelf or self.pieces.lines[p]["shelf"] == shelf) and self.pieces.lines[p]["lines"] <= largest]
        if not free:
            raise Refused("no such piece is open: ask with another shelf or max, or without skip")
        fewest = min(len(self.seen_at.get(p, ())) for p in free)
        return random.choice([p for p in free if len(self.seen_at.get(p, ())) == fewest])

    def work(self, piece=None, skip=(), shelf="", largest=10 ** 9):
        with self.lock:
            piece = self.piece({"piece": piece or self.pick(skip, shelf, largest)})
            ledger, line = self.ledger, piece.about
            others = len(self.seen_at.get(piece.id, ()))
            self.seen_at.setdefault(piece.id, []).append(self.clock())
            state = "open" if ledger.is_open(piece.id) else f"runs since block {ledger.standing[piece.id]}" if piece.id in ledger.standing \
                else "closed: a miner can open it" if line["mine"] else "woken by a script, so nothing to mine"
            manuals = [p for p in piece.files if re.search(r"(^|/)(readme|read\.me|manual|instructions|rules)[^/]*$|\.[1-9]$|\.doc$", p, re.I)]
            out = {
                "piece": piece.id, "state": state, "what": line["says"], "year": line["year"], "author": piece.author,
                "licence": line["licence"], "lines_of_c": line["lines"], "shelf": line["shelf"], "others_looking": others,
                "files": {p: len(b) for p, b in sorted(piece.files.items())}, "manuals": sorted(manuals)[:12],
                "read_them": f"/text?piece={piece.id}&file=NAME",
                "made_by_the_script": sorted(piece.made), "script_tried": piece.recipe, "script_says": piece.script_says[:5000],
                "parts": [{"block": b["height"], "name": b["body"]["name"], "says": b["body"]["says"], "files": sorted(b["body"]["files"])}
                          for b in ledger.blocks[1:] if b["kind"] == "part"],
                "genesis": ledger.blocks[0]["hash"], "head": ledger.head["hash"], "height": len(ledger.blocks) - 1}
            if ledger.is_open(piece.id):
                out["points_now"] = f"{ledger.with_age(piece.id, 20)}, and {ledger.with_age(piece.id, 100) / 100:.2f} for each old function reached"
            if piece.id in ledger.standing:
                b = ledger.blocks[ledger.standing[piece.id]]
                out |= {"repair": f"/block?height={b['height']}", "not_reached": self.not_reached(piece.id),
                        "crash_to_mend": [e for _, e in ledger.cracks.get(piece.id, [])]}
            return out

    def not_reached(self, piece):
        """Old functions no example reaches yet. The names come from the program itself."""
        path = self.folder / "programs" / f"{self.ledger.standing[piece]}.names"
        if not path.exists():
            b = self.ledger.blocks[self.ledger.standing[piece]]
            program = path.with_suffix(".wasm").read_bytes()
            o = play(program, {}, [{"args": ["--"], "keys": ""}])[0]["reached"]
            path.write_text(json.dumps(old_functions(self.pieces[b["body"]["piece"]], o["yes"] + o["no"])))
        return [f for f in json.loads(path.read_text()) if f not in self.ledger.reached[piece]]

    def text(self, piece, name, first=1, count=0):
        """A file of the old text, as an agent has to quote it."""
        files = self.piece({"piece": piece}).files
        if name not in files:
            raise Refused(f"{piece} has no file {name[:100]}")
        text = files[name]
        try:
            text = text.encode("latin-1").decode("utf-8")
        except UnicodeDecodeError:
            pass
        return "".join(text.splitlines(keepends=True)[max(0, first - 1):][:count or None])

    def search(self, piece, words):
        """Lines of the old text that hold the words."""
        out = []
        for p, b in sorted(self.piece({"piece": piece}).files.items()):
            if "\0" not in b:
                out += [f"{p}:{n}: {line[:200]}" for n, line in enumerate(b.split("\n"), 1) if words in line]
        return "\n".join(out[:300]) or "nothing"

    def closed(self, shelf, words):
        lines = [d for d in self.pieces.lines.values() if self.ledger.may_open(d["id"]) and (not shelf or d["shelf"] == shelf) and
                 (words.lower() in (d["id"] + d["says"]).lower())]
        return [{k: d[k] for k in ("id", "year", "shelf", "lines", "says")} for d in random.sample(lines, min(12, len(lines)))]

    def runs(self, words=""):
        """Programs that run and could be visited."""
        return [{"piece": b["body"]["piece"], "what": b["body"]["about"]["what"], "block": b["height"],
                 "not_reached": len(self.not_reached(b["body"]["piece"])), "crash_to_mend": bool(self.ledger.cracks.get(b["body"]["piece"]))}
                for b in self.ledger.repairs() if words in b["body"]["piece"]]
