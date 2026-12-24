"""The public ledger: every finished talk is a block, and anybody can check all of it."""

import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from . import ed25519
from . import tongue as tg
from .lexicon import LANGUAGES
from .town import Dice, Town

HERE = Path(__file__).parent
SEEDS = 1 << 17
KEEP = 64                      # a talk may rest on the town as it was at most so many talks ago
LISTENERS = 2
STARTERS, POOL = 600, 400      # sentences to slip in: how many to begin with, how many of the latest count
NEWCOMER_AT, NEWCOMER_EVERY = 3, 10


class Refused(Exception):
    """Something is not accepted; the text says why and what to do."""


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def rules():
    """One hash over everything that decides whether a block is right."""
    h = hashlib.sha256()
    for path in [HERE / f"{m}.py" for m in ("lexicon", "town", "tongue", "ledger")] + \
            [tg.FOLDER / f"{lang}.{x}" for lang in LANGUAGES for x in ("words.gz", "pairs", "examples.gz")]:
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def starters(lang):
    rows = gzip.decompress((tg.FOLDER / f"{lang}.examples.gz").read_bytes()).decode().split("\n")[:STARTERS]
    return [r.split("\t")[2] for r in rows if 4 <= len(tg.words(r.split("\t")[2])) <= 14]


class Seeds:
    """The secret numbers of all talks, fixed by one root before the first talk."""

    def __init__(self, master):
        self.master = master
        self.rows = [[digest(f"leaf {n} {self.seed(n)}") for n in range(SEEDS)]]
        while len(self.rows[-1]) > 1:
            row = self.rows[-1]
            self.rows.append([digest(row[i] + row[i + 1]) for i in range(0, len(row), 2)])
        self.root = self.rows[-1][0]

    def seed(self, n):
        return digest(f"{self.master} talk {n}")

    def path(self, n):
        return [row[n >> level ^ 1] for level, row in enumerate(self.rows[:-1])]


def rooted(n, seed, path):
    h = digest(f"leaf {n} {seed}")
    for level, other in enumerate(path):
        h = digest(other + h if n >> level & 1 else h + other)
    return h


def thread(genesis, n, turns):
    """A hash after each line, so that a signature under one line covers all before it."""
    links = [digest(f"overheard talk {genesis} {n}")]
    for t in turns:
        links.append(digest(canonical([links[-1], t["role"], t["miner"], t["line"], t["answer"]])))
    return links


def say_text(genesis, n, link, line, answer):
    return f"overheard say\n{genesis}\n{n}\n{link}\n{digest(line)}\n{answer or '-'}"


def heard_text(genesis, n, link, answer):
    return f"overheard heard\n{genesis}\n{n}\n{link}\n{answer}"


def signed(miner, text, sig):
    if miner.startswith("site-"):
        return sig is None
    try:
        return ed25519.verify(bytes.fromhex(miner), text.encode(), bytes.fromhex(sig or ""))
    except ValueError:
        return False


SENTENCE = re.compile(r"[^.!?…]+[.!?…]+")


def sentences(line, free):
    """Sentences that could be slipped into another talk without touching what is asked there."""
    out = []
    for m in SENTENCE.finditer(line):
        text, w = m.group().strip(" -–—»«\"“”„()"), tg.words(m.group())
        if 4 <= len(w) <= 14 and text[0].isalpha() | (text[0] in "¿¡") and not any(tg.begins(x, free) for x in w):
            out.append(text)
    return out


def slip(seed, miner, turns, pool):
    """The strange sentence that this listener gets to hear, and the line it is slipped into.

    Whoever reads with understanding finds it. In a talk padded with things that have nothing to do
    with each other nobody can.
    """
    dice = Dice(f"{seed} slip {miner}")
    said = {s for t in turns for s in (t["line"],)}
    sentence = dice.pick(pool)
    while any(sentence in x for x in said):
        sentence = dice.pick(pool)
    return 1 + dice.below(len(turns)), sentence


def body_hash(block):
    return digest(canonical({k: v for k, v in block.items() if k not in ("hash", "sig")}))


class Ledger:
    def __init__(self, first):
        if first.get("kind") != "overheard" or first.get("height") != 0 or first.get("hash") != body_hash(first):
            raise Refused("this is not the first block of an overheard ledger")
        if first["rules"] != rules():
            raise Refused("the ledger was made with other rules or word lists than those of this program")
        self.check_site(first, first)
        self.blocks, self.shares, self.spoken, self.used = [first], Counter(), Counter(), set()
        self.towns = {lang: Town(lang) for lang in LANGUAGES}
        self.past = {lang: {0: town.copy()} for lang, town in self.towns.items()}
        self.heard = {lang: {} for lang in LANGUAGES}
        # Sentences for slip(): of the collection first, then more and more of what was said in town.
        self.pool = {lang: starters(lang) for lang in LANGUAGES}
        self.pool_size = {lang: {0: len(p)} for lang, p in self.pool.items()}
        self.scenes = [None]           # what each block was about, for the pages

    @staticmethod
    def check_site(first, block):
        if not ed25519.verify(bytes.fromhex(first["site"]), block["hash"].encode(), bytes.fromhex(block["sig"])):
            raise Refused(f"block {block['height']}: the site did not sign it")

    @property
    def genesis(self):
        return self.blocks[0]["hash"]

    @property
    def head(self):
        return self.blocks[-1]

    def situation(self, lang, opened, seed, busy):
        town = self.past[lang].get(opened)
        if not town:
            raise Refused("the talk rests on a time too long ago")
        s = town.situation(seed, busy)
        if not s:
            raise Refused("nobody in the town was free for this talk")
        return town, s

    def judge(self, b):
        """Everything a block claims, except its place in the chain. Returns the situation."""
        n, lang, turns = b["talk"], b["lang"], b["turns"]
        if n in self.used or not 0 <= n < SEEDS or rooted(n, b["seed"], b["path"]) != self.blocks[0]["seeds"]:
            raise Refused("the number of the talk was used before or is not the one fixed in the first block")
        town, s = self.situation(lang, b["opened"], b["seed"], b["busy"])
        options = town.options(s)
        free, lines, right = town.free_words(s, options), [t["line"] for t in turns], digest(canonical(s["truth"]))
        links = thread(self.genesis, n, turns)
        if len(turns) > tg.MAX_TURNS or any(t["role"] != "ab"[i % 2] for i, t in enumerate(turns)):
            raise Refused("the two speakers did not take turns")
        for t, link in zip(turns, links):
            why = tg.bad_line(t["line"]) or tg.judge_line(lang, s["level"], t["line"], free)
            if why:
                raise Refused(why)
            if not signed(t["miner"], say_text(self.genesis, n, link, t["line"], t["answer"]), t["sig"]):
                raise Refused("a line is not signed by its speaker")
        why = tg.judge_words(lang, lines, free, self.heard[lang], b["opened"]) or tg.judge_end(lines, s["truth"], options)
        if why:
            raise Refused(why)
        voices = {r: {t["miner"] for t in turns if t["role"] == r} for r in "ab"}
        listeners = [x["miner"] for x in b["heard"]]
        if voices["a"] & voices["b"] or len(set(listeners)) != LISTENERS or len(listeners) != LISTENERS \
                or set(listeners) & (voices["a"] | voices["b"]):
            raise Refused("speakers and listeners must be different miners")
        if any(not any(t["role"] == r and t["answer"] == right for t in turns) for r in "ab"):
            raise Refused("a speaker did not find the answer")
        for x in b["heard"]:
            answer = self.understood(s, b["seed"], x["miner"], turns, lang, b["opened"])
            if x["slip"] != answer["slip"] or not signed(x["miner"], heard_text(self.genesis, n, links[-1], digest(canonical(answer))), x["sig"]):
                raise Refused("a listener did not give the right answer")
        return s

    def slipped(self, seed, miner, turns, lang, opened):
        pool = self.pool[lang][:self.pool_size[lang][opened]][-POOL:]
        return slip(seed, miner, turns, pool)

    def understood(self, s, seed, miner, turns, lang, opened):
        """What this listener has to answer: the truth, and the line with the strange sentence."""
        return {**s["truth"], "slip": self.slipped(seed, miner, turns, lang, opened)[0]}

    @staticmethod
    def earners(b):
        """The last holder of each role and the two listeners."""
        return [b["turns"][-2]["miner"], b["turns"][-1]["miner"]] + [x["miner"] for x in b["heard"]]

    def add(self, b):
        try:
            if b["height"] != len(self.blocks) or b["prev"] != self.head["hash"] or b["hash"] != body_hash(b):
                raise Refused("the block does not follow the one before it")
            self.check_site(self.blocks[0], b)
            s = self.judge(b)
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise Refused(f"block {b.get('height')}: malformed ({e!r})")
        town, lang = self.towns[b["lang"]], b["lang"]
        free = town.free_words(s, town.options(s)) + tuple(w for p in town.people.values() for w in tg.words(p["name"]))
        self.pool[lang] += [x for t in b["turns"] for x in sentences(t["line"], free)]
        movers = []
        self.spoken.update(self.earners(b)[:2])
        for miner in self.earners(b):
            self.shares[miner] += 1
            if self.shares[miner] % NEWCOMER_EVERY == NEWCOMER_AT:
                movers.append(miner)
        for t in b["turns"]:
            for run in tg.runs(t["line"]):
                self.heard[lang].setdefault(run, town.talks)
        town.settle(s, b["height"], movers)
        self.past[lang][town.talks] = town.copy()
        self.pool_size[lang][town.talks] = len(self.pool[lang])
        self.past[lang].pop(town.talks - KEEP, None)
        self.used.add(b["talk"])
        self.blocks.append(b)
        self.scenes.append(s)
        return s
