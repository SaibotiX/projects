"""The ledger: what a block is, when it is valid, and who gets which points.

A block closes one open problem of the fixed list. The same code adds a block at the site and checks
the whole ledger at anybody else's machine.
"""

import hashlib
import json
import re

from . import ed25519
from .kernel import Refused
from .solution import check, finishes

OPEN_AT_START = 60
POINTS, POINTS_PER_BLOCK = 60, 3
FIELDS = {"height", "prev", "problem", "answer", "text", "notes", "miner", "sig", "seen", "next",
          "order", "time", "points", "hash", "site_sig"}


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def block_hash(block):
    return sha256(canonical({k: v for k, v in block.items() if k not in ("hash", "site_sig")}))


def solve_message(genesis, problem, seen, following, text):
    return "\n".join(["everyn solve", genesis, problem, seen, following or "-", sha256(text)])


def note_message(genesis, problem, text):
    return "\n".join(["everyn note", genesis, problem, sha256(text)])


def signed(miner, message, sig):
    """True for a right signature; miners known by a secret carry none, only the site's word."""
    if re.fullmatch(r"site-[0-9a-f]{40}", miner):
        return sig == ""
    if not re.fullmatch(r"[0-9a-f]{64}", miner) or not re.fullmatch(r"[0-9a-f]{128}", sig):
        return False
    return ed25519.verify(bytes.fromhex(miner), message.encode(), bytes.fromhex(sig))


def first_block(problems, site_key, time):
    block = {"height": 0, "prev": "", "name": "everyn", "list": problems.sha256, "time": time,
             "site": site_key, "open_at_start": OPEN_AT_START, "points": [POINTS, POINTS_PER_BLOCK]}
    return block | {"hash": block_hash(block)}


def fingerprint(statement, functions, listed):
    """Equal for statements that differ only in names: of variables, lemmas, and functions that
    agents defined. "listed" are the functions of the list of problems."""
    known = {}

    def shape(name, inside=()):
        if name in listed:
            return name
        if name in inside:
            return f"~{inside.index(name)}"
        f = functions[name]
        if inside and inside[0] not in f.group:
            inside = ()
        if not inside and name in known:
            return known[name]
        text = f.show().split(" = ", 1)[1]
        for i, p in enumerate(f.params):
            text = re.sub(rf"(?<![\w.]){p}(?![\w.(])", f"_{i}", text)
        out = "h" + sha256(swap(text, inside + (name,)))
        if not inside:
            known[name] = out
        return out

    def swap(text, inside=()):
        return re.sub(r"[A-Za-z_][\w.]*(?=\()", lambda m: shape(m.group(), inside), text)
    return sha256(swap(statement.key()))


class Note:
    """A partial result: a signed text with proved lemmas, or a proof that leaves lemmas open."""

    def __init__(self, record, checked):
        self.id, self.record, self.checked = record["id"], record, checked
        self.miner, self.problem, self.text = record["miner"], record["problem"], record["text"]
        self.prints = set()     # fingerprints of its lemmas


class Ledger:
    def __init__(self, problems, genesis):
        expected = first_block(problems, genesis.get("site"), genesis.get("time"))
        if genesis != expected:
            raise Refused("block 0: it does not fit the list of problems or the rules of this program")
        self.problems, self.blocks = problems, [genesis]
        self.library = problems.copy()
        self.opened = {}        # problem -> height at which it opened
        self.solved = {}        # problem -> height of its block
        self.points, self.miners = {}, {}
        self.notes = {}         # notes that are part of blocks
        self.built_on = {}      # height -> heights of later blocks that cite it or repeat a lemma
        self.first_shown = {}   # fingerprint of a lemma -> height of the first block with it
        self.helpers = {}       # height -> other keys whose notes the block rests on
        self.next_in_list = 0
        for _ in range(OPEN_AT_START):
            self.open_next(0)

    def open_next(self, height, number=None):
        order = self.problems.order
        while number is None and self.next_in_list < len(order):
            if order[self.next_in_list] not in self.opened:
                number = order[self.next_in_list]
            self.next_in_list += 1
        if number:
            self.opened.setdefault(number, height)

    @property
    def head(self):
        return self.blocks[-1]

    def is_open(self, number):
        return number in self.opened and number not in self.solved

    def worth(self, number):
        return POINTS + POINTS_PER_BLOCK * (len(self.blocks) - 1 - self.opened[number])

    def read_note(self, record, notes, library):
        """Checks a note against the library and earlier notes, and returns it with its results
        published in "library". "notes" maps ids to the notes it may build on."""
        if set(record) != {"id", "problem", "text", "miner", "sig", "order", "time"}:
            raise Refused("a note has other fields than it should")
        if not re.fullmatch(r"n[1-9]\d*", record["id"]) or record["problem"] not in self.problems.problems:
            raise Refused("a note has no valid id or problem")
        message = note_message(self.blocks[0]["hash"], record["problem"], record["text"])
        if not signed(record["miner"], message, record["sig"]):
            raise Refused(f"the signature of note {record['id']} is wrong")
        problem = record["problem"]
        checked = check(record["text"], problem, library, self.texts(notes, problem))
        if checked.answer and not checked.opens:
            raise Refused("this solves the problem: send it to /solve, not as a note")
        if not checked.lemmas and not checked.answer:
            raise Refused("a note needs at least one proved lemma, or a goal that uses open lemmas")
        note = Note(record, checked)
        checked.publish(library, note.id, problem)
        note.prints = {fingerprint(library.lemmas[f"{note.id}.{s.name}"], library.functions,
                                   self.problems.functions)
                       for s in checked.lemmas}
        return note

    @staticmethod
    def texts(notes, problem):
        return {n.id: n.text for n in notes.values() if n.problem == problem and n.checked.opens}

    def used_notes(self, text, checked, notes, library):
        """Ids of the notes a text rests on, and of those whose lemmas it repeats."""
        used = set()

        def cited(t, c):
            below = finishes(t)
            return [u.split(".")[0] for u in c.uses if re.match(r"n\d+\.", u)] + ([below] if below else [])
        functions = library.functions | {f.name: f for f in checked.functions}
        prints = {fingerprint(s, functions, self.problems.functions) for s in checked.lemmas}
        todo = cited(text, checked)
        todo += [n.id for n in notes.values() if n.prints & prints]
        while todo:
            i = todo.pop()
            if i not in used and i in notes:
                used.add(i)
                todo += cited(notes[i].text, notes[i].checked)
        return used

    def judge(self, problem, text, notes, library):
        """Checks a solution. Returns what it proves and the notes it uses. "notes" and "library"
        are those known at the site, or in a block those it carries."""
        if not self.is_open(problem):
            at = self.solved.get(problem)
            raise Refused(f"{problem} was solved in block {at}" if at else f"{problem} is not open")
        checked = check(text, problem, library, self.texts(notes, problem))
        if not checked.answer:
            raise Refused("the text has no goal { ... } and no counterexample")
        if checked.opens:
            raise Refused(f"the lemma {checked.opens[0].name} is still open: send this as a note")
        return checked, self.used_notes(text, checked, notes, library)

    def shares(self, block):
        """Half to the miner, half to the helpers in equal parts."""
        others = self.helpers[block["height"]]
        part = block["points"] // 2 // len(others) if others else 0
        return {block["miner"]: block["points"] - part * len(others)} | {o: part for o in others}

    def add(self, block):
        """Checks a finished block against everything before it, and takes it in."""
        height = len(self.blocks)

        def need(right, why):
            if not right:
                raise Refused(f"block {height}: {why}")
        need(isinstance(block, dict) and set(block) == FIELDS, "it has other fields than it should")
        need(block["height"] == height, "its height is wrong")
        need(block["prev"] == self.head["hash"], "it does not follow the block before it")
        need(block["hash"] == block_hash(block), "its content was changed: the hash does not fit")
        need(ed25519.verify(bytes.fromhex(self.blocks[0]["site"]), block["hash"].encode(),
                            bytes.fromhex(block["site_sig"])), "the site's signature is wrong")
        problem, following = block["problem"], block["next"]
        need(self.is_open(problem), f"{problem} is not open")
        need(block["points"] == self.worth(problem), "its points are wrong")
        need(any(b["hash"] == block["seen"] for b in self.blocks), "its miner saw another ledger")
        need(following == "" or self.may_open(following), f"{following} cannot be opened")
        message = solve_message(self.blocks[0]["hash"], problem, block["seen"], following, block["text"])
        need(signed(block["miner"], message, block["sig"]), "the miner's signature is wrong")
        library, notes = self.library.copy(), dict(self.notes)
        try:
            for record in block["notes"]:
                need(record["id"] not in notes, "it repeats a note")
                need(record["order"] < block["order"], "a note is younger than the solution")
                notes[record["id"]] = self.read_note(record, notes, library)
            checked, used = self.judge(problem, block["text"], notes, library)
        except Refused as e:
            raise Refused(f"block {height}: {e}") from None
        need(used - self.notes.keys() == {n["id"] for n in block["notes"]},
             "it carries other notes than those it uses")
        need(checked.answer == block["answer"], "it is not the kind of answer it says")
        checked.publish(library, f"b{height}", problem)
        self.library, self.notes = library, notes
        self.blocks.append(block)
        self.solved[problem] = height
        if following:
            self.open_next(height, following)
        self.open_next(height)
        # A note shares in the block that first carries it, and in the one that solves its problem.
        first = {n["id"] for n in block["notes"]}
        self.helpers[height] = sorted({notes[i].miner for i in used if i in first or
                                       notes[i].problem == problem} - {block["miner"]})
        for miner, part in self.shares(block).items():
            self.points[miner] = self.points.get(miner, 0) + part
        self.miners.setdefault(block["miner"], []).append(height)
        cited = {int(u[1:].split(".")[0]) for u in checked.uses if re.match(r"b\d+\.", u)}
        for s in checked.lemmas:
            print_ = fingerprint(library.lemmas[f"b{height}.{s.name}"], library.functions,
                                 self.problems.functions)
            cited.add(self.first_shown.setdefault(print_, height))
        for h in sorted(cited - {height}):
            self.built_on.setdefault(h, []).append(height)
        return checked

    def may_open(self, number):
        return number in self.problems.problems and number not in self.opened

    def lemmas_about(self, names, limit=40):
        """Statements in the library that speak of one of these functions."""
        out = []
        for name, s in self.library.lemmas.items():
            text = s.show()
            if any(f in names for f in re.findall(r"[A-Za-z][\w.]*(?=\()", text)) and not name.endswith(".goal"):
                out.append(text)
        return out[-limit:]

