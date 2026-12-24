"""Is a line said in the language, in simple words, and not said before? Counted, not judged.

The measure is a list of words and a sieve of word pairs from the sentences people wrote for
Tatoeba. A pair of neighbours that nobody ever wrote is allowed now and then, not all the time.
"""

import gzip
import hashlib
import re
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).parent / "tongues"
SIEVE_HASHES = 5
LEVELS = {1: 3000, 2: 6000, 3: 20000}      # how many of the commonest words are free to use
MAX_WORDS, MIN_WORDS, MAX_STRANGE = 35, 2, 3
MIN_TURNS, MAX_TURNS, MIN_TALK = 8, 24, 100
FAMILIAR, NEW, RUN = 0.58, 0.55, 4
ALLOWED = re.compile(r"[^\W\d_ºª]|[ .,;:?!¿¡'’\"«»„“”…()–—-]")
WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")


def words(text):
    return WORD.findall(text.lower().replace("’", "'"))


def begins(word, starts):
    """Whether a word, also behind an apostrophe as in l'église, begins with one of these."""
    return any(part.startswith(starts) for part in (word, word.rpartition("'")[2]))


def places(pair, bits):
    digest = hashlib.blake2b(pair.encode(), digest_size=4 * SIEVE_HASHES).digest()
    return [int.from_bytes(digest[i:i + 4], "big") % bits for i in range(0, len(digest), 4)]


class Tongue:
    def __init__(self, lang):
        listed = gzip.decompress((FOLDER / f"{lang}.words.gz").read_bytes()).decode().split("\n")
        self.rank = {w: i for i, w in enumerate(listed)}
        self.sieve = (FOLDER / f"{lang}.pairs").read_bytes()

    def known_pair(self, a, b):
        return all(self.sieve[p >> 3] >> (p & 7) & 1 for p in places(f"{a} {b}", len(self.sieve) * 8))

    def strange(self, line, level, free):
        """Words beyond the level; names and the words of the task are free."""
        return [w for w in words(line) if self.rank.get(w, 10**9) >= LEVELS[level] and not begins(w, free)]

    def pairs(self, line, free):
        """Neighbouring words, each pair with whether people have written it."""
        w = words(line)
        return [(a, b, self.known_pair(a, b)) for a, b in zip(w, w[1:])
                if not begins(a, free) and not begins(b, free)]


@lru_cache(None)
def tongue(lang):
    return Tongue(lang)


def runs(line):
    w = words(line)
    return [" ".join(w[i:i + RUN]) for i in range(len(w) - RUN + 1)]


def bad_line(line):
    """Why a line cannot be said in any language, or None."""
    if not isinstance(line, str) or len(line) > 400:
        return "the line is text of at most 400 characters"
    odd = sorted({c for c in line if not ALLOWED.fullmatch(c)})
    if odd:
        return f"a line has letters and plain punctuation only, numbers in words; not allowed: {' '.join(odd)}"
    if not MIN_WORDS <= len(words(line)) <= MAX_WORDS:
        return f"a line has {MIN_WORDS} to {MAX_WORDS} words; this one has {len(words(line))}"
    return None


def judge_line(lang, level, line, free):
    strange = tongue(lang).strange(line, level, free)
    if len(strange) > MAX_STRANGE:
        return (f"too many rare words for level {level}: {', '.join(strange)}. At most {MAX_STRANGE} in a line; "
                f"use the {LEVELS[level]} commonest word forms")
    return None


def familiar(lang, lines, free):
    pairs = [p for line in lines for p in tongue(lang).pairs(line, free)]
    return (sum(p[2] for p in pairs) / len(pairs) if pairs else 0.0), [f"{a} {b}" for a, b, ok in pairs if not ok]


def fresh(lines, heard, until):
    """The share of runs of four words not said in the first `until` talks of the town, nor in this one."""
    seen, new, total = set(), 0, 0
    for line in lines:
        for run in runs(line):
            total += 1
            new += heard.get(run, until) >= until and run not in seen
            seen.add(run)
    return new / total if total else 1.0


def unsaid(truth, options, lines):
    """Parts of the right answer that no word of the talk names."""
    text = " " + " ".join(w for line in lines for w in words(line)).replace("'", " ") + " "
    return [slot for slot, code in truth.items()
            if not any(" " + " ".join(words(way)).replace("'", " ") in text for way in options[slot][code])]


def judge_words(lang, lines, free, heard, until):
    """Whether the lines so far are usual language and new in the town; short beginnings pass."""
    share, odd = familiar(lang, lines, free)
    if len(odd) > 9 and share < FAMILIAR:
        return (f"only {share:.0%} of the neighbouring words so far were ever written side by side by people, "
                f"{FAMILIAR:.0%} are needed. Never seen together: {'; '.join(odd[-10:])}")
    share = fresh(lines, heard, until)
    if sum(len(runs(x)) for x in lines) > 25 and share < NEW:
        return f"only {share:.0%} of the runs of four words so far are new in this town, {NEW:.0%} are needed: say it in other words"
    return None


def judge_end(lines, truth, options):
    """What a talk whose answer was found still lacks, or None."""
    total = sum(len(words(x)) for x in lines)
    if len(lines) < MIN_TURNS or total < MIN_TALK:
        return f"a talk has at least {MIN_TURNS} lines and {MIN_TALK} words; this one has {len(lines)} and {total}: talk on"
    missing = unsaid(truth, options, lines)
    if missing:
        return f"nobody has said this part of the answer aloud yet: {', '.join(missing)}"
    return None
