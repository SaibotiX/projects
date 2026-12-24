"""The language of sound laws, and what a book of laws costs.

A book is an ordered list of laws for one daughter language. Running it on the ancestor's words gives
the words it predicts. Its length is the number of symbols in its laws plus the number of sounds it
still gets wrong. A law that also stands in an earlier book of the family costs only 2. Everything here only reads data: no text of a miner is ever run as a program.
"""

import re
import unicodedata
from functools import lru_cache
from itertools import product

VOWELS = set("aeiouyæøœɐɑɒɔəɘɛɜɞɤɨɪɯɵɶʉʊʌʏɿʅɚɝᵻ")
RESERVED = set("{}/_>#!*.@()|\\")
SHARED_COST = 2
MAX_LAWS, MAX_TARGET, MAX_CONTEXT, MAX_CLASS, STAR = 400, 4, 5, 40, 4
EDGE = "\n"


class Refused(Exception):
    """A text that breaks a rule. The message says which one and is shown to its author."""


def kind(symbol):
    """V vowel, T tone, C any other sound."""
    if symbol[0] in "0123456789¹²³⁴⁵⁶⁷⁸⁹⁰˥˦˧˨˩H" or symbol == "ᶫ":
        return "T"
    glide = unicodedata.lookup("COMBINING INVERTED BREVE BELOW") in symbol      # i, u or y that is no syllable
    return "V" if symbol[0] in VOWELS and not glide else "C"


class Alphabet:
    """One character for each sound, so that ordinary patterns can work on whole word lists."""

    def __init__(self):
        self.char, self.symbol = {}, {}
        self.of_kind = {"V": "", "C": "", "T": ""}

    def add(self, symbol):
        if symbol not in self.char:
            c = chr(0xE000 + len(self.char))
            self.char[symbol], self.symbol[c] = c, symbol
            self.of_kind[kind(symbol)] += c
        return self.char[symbol]

    def word(self, text):
        return "".join(self.add(s) for s in text.split())

    def show(self, chars):
        return " ".join(self.symbol[c] for c in chars)


def tokens(text):
    return re.findall(r"[{}/_>#!*.]|[^\s{}/_>#!*.]+", text)


def elements(words, where):
    """Reads a side of a law into (negated, starred, symbols or V C T . #)."""
    out, i = [], 0
    while i < len(words):
        negated = words[i] == "!"
        i += negated
        if i >= len(words):
            raise Refused(f"{where}: ! needs a sound, a class or V, C, T after it")
        w = words[i]
        if w == "{":
            try:
                end = words.index("}", i)
            except ValueError:
                raise Refused(f"{where}: a {{ is never closed") from None
            what = words[i + 1:end]
            if not what or len(what) > MAX_CLASS:
                raise Refused(f"{where}: a class holds 1 to {MAX_CLASS} sounds")
            i = end
        elif w in ("V", "C", "T", ".", "#"):
            what = w
        else:
            what = [w]
        if isinstance(what, list):
            for s in what:
                if set(s) & RESERVED or len(s) > 8 or s in ("V", "C", "T", "0"):
                    raise Refused(f"{where}: {s!r} cannot stand for a sound here; inside braces only sounds")
        i += 1
        starred = i < len(words) and words[i] == "*"
        i += starred
        if what in (".", "#") and negated or what == "#" and starred:
            raise Refused(f"{where}: . and # take no ! and # takes no *")
        out.append((negated, starred, what))
    return out


def text_of(side):
    return " ".join(("!" if n else "") + (w if isinstance(w, str) else w[0] if len(w) == 1 else
                                          "{" + " ".join(w) + "}") + ("*" if s else "")
                    for n, s, w in side)


def cost_of(side):
    return sum(n + s + (1 if isinstance(w, str) else len(w)) for n, s, w in side)


class Law:
    """target > result / left _ right"""

    def __init__(self, line):
        line = unicodedata.normalize("NFD", " ".join(line.split()))
        if len(line) > 600:
            raise Refused("a law has at most 600 characters")
        body, slash, context = line.partition("/")
        before, arrow, after = body.partition(">")
        if not arrow or ">" in after:
            raise Refused(f"{line!r}: a law looks like  a > b  or  a > b / left _ right")
        left, _, right = context.partition("_")
        if slash and context.count("_") != 1:
            raise Refused(f"{line!r}: after / comes a context with exactly one _ in it")
        self.target = [] if before.strip() == "0" else elements(tokens(before), line)
        self.result = [] if after.strip() == "0" else elements(tokens(after), line)
        self.left, self.right = elements(tokens(left), line), elements(tokens(right), line)
        if not before.strip() or not after.strip():
            raise Refused(f"{line!r}: write 0 for nothing")
        if any(s or w == "#" for _, s, w in self.target):
            raise Refused(f"{line!r}: what changes can hold no # and no *")
        if any(n or s or isinstance(w, str) for n, s, w in self.result):
            raise Refused(f"{line!r}: the result is made of sounds and classes only")
        if len(self.target) > MAX_TARGET or len(self.result) > MAX_TARGET:
            raise Refused(f"{line!r}: at most {MAX_TARGET} sounds may change in one law")
        for side in (self.left, self.right):
            if len(side) > MAX_CONTEXT or sum(s for _, s, _ in side) > 2:
                raise Refused(f"{line!r}: a context has at most {MAX_CONTEXT} parts a side, two with *")
        if not self.target and not (self.left or self.right):
            raise Refused(f"{line!r}: a sound that comes from nothing needs a context")
        if any(w == "#" for _, _, w in self.left[1:] + self.right[:-1]):
            raise Refused(f"{line!r}: # is the edge of the word: first on the left or last on the right")
        for side in (self.target, self.left, self.right):
            if any(len(set(w)) < len(w) for _, _, w in side):
                raise Refused(f"{line!r}: a class holds the same sound twice")
        # A class in the result answers to a class of the same size in the target, in order.
        sources = [i for i, (n, _, w) in enumerate(self.target)
                   if not n and isinstance(w, list) and len(w) > 1]
        self.pairs = []
        for _, _, w in self.result:
            if len(w) > 1:
                if not sources or len(self.target[sources[0]][2]) != len(w):
                    raise Refused(f"{line!r}: a class in the result needs a class of the same size "
                                  "in what changes: {p t k} > {b d g}")
                self.pairs.append(sources.pop(0))
        # One spelling for one law, so that the same law in two books is seen to be the same.
        paired = dict(zip(self.pairs, (i for i, x in enumerate(self.result) if len(x[2]) > 1)))
        for side in (self.target, self.left, self.right):
            for i, (n, s, w) in enumerate(side):
                if isinstance(w, list) and len(w) > 1:
                    if side is self.target and i in paired:
                        w, to = map(list, zip(*sorted(zip(w, self.result[paired[i]][2]))))
                        self.result[paired[i]] = (False, False, to)
                    side[i] = (n, s, sorted(w))
        self.cost = max(1, cost_of(self.target)) + max(1, cost_of(self.result)) \
            + cost_of(self.left) + cost_of(self.right)
        self.text = (text_of(self.target) or "0") + " > " + (text_of(self.result) or "0")
        if self.left or self.right:
            self.text += " / " + " ".join(x for x in (text_of(self.left), "_", text_of(self.right)) if x)

    def words(self):
        """The law as a sentence for people."""
        names = {"V": "a vowel", "C": "a consonant", "T": "a tone", ".": "any sound"}

        def say(side):
            out = []
            for n, s, w in side:
                x = names[w] if isinstance(w, str) and w != "#" else "or".join(f" {y} " for y in w).strip()
                out.append(("anything but " if n else "") + x + (" (any number, or none)" if s else ""))
            return " and then ".join(out)

        if not self.result:
            text = f"{say(self.target)} is lost"
        elif not self.target:
            text = f"{say(self.result)} is added"
        elif len(self.target) == len(self.result) == len(self.pairs) == 1:
            text = ", ".join(f"{a} becomes {b}" for a, b in zip(self.target[0][2], self.result[0][2]))
        else:
            text = f"{say(self.target)} becomes {say(self.result)}"
        places = []
        for side, where, edge in ((self.left, "after", "start"), (self.right, "before", "end")):
            sounds = [x for x in side if x[2] != "#"]
            if sounds:
                places.append(f"{where} {say(sounds)}")
            if len(sounds) < len(side):
                places.append(f"at the {edge} of a word")
                if sounds:
                    places[-2:] = [" ".join(places[-2:])]
        return " ".join([text, ", ".join(places)]).strip()

    def symbols(self):
        for side in (self.target, self.result, self.left, self.right):
            for _, _, w in side:
                if isinstance(w, list):
                    yield from w

    def compiled(self, alphabet):
        def one(n, w):
            if w == "#":
                return EDGE
            if w == ".":
                return f"[^{EDGE}]"
            chars = alphabet.of_kind[w] if isinstance(w, str) else "".join(alphabet.char[s] for s in w)
            if n:
                return f"[^{EDGE}{chars}]"
            return f"[{chars}]" if chars else "(?!)"

        behind = []
        stars = [i for i, (_, s, _) in enumerate(self.left) if s]
        for counts in product(range(STAR + 1), repeat=len(stars)):
            times = dict(zip(stars, counts))
            behind.append("(?<=" + "".join(one(n, w) * times.get(i, 1)
                                           for i, (n, _, w) in enumerate(self.left)) + ")")
        pattern = "" if self.target else r"(?!\A)(?!\Z)"       # nothing is added outside the first and last word
        pattern += "(?:" + "|".join(behind) + ")" if self.left else ""
        pattern += "".join(f"({one(n, w)})" for n, _, w in self.target)
        if self.right:
            pattern += "(?=" + "".join(one(n, w) + (f"{{0,{STAR}}}" if s else "")
                                       for n, s, w in self.right) + ")"
        if not self.pairs:
            return re.compile(pattern), "".join(alphabet.char[w[0]] for _, _, w in self.result)
        plan, sources = [], list(self.pairs)
        for _, _, w in self.result:
            if len(w) > 1:
                at = sources.pop(0)
                plan.append((at + 1, {alphabet.char[a]: alphabet.char[b]
                                      for a, b in zip(self.target[at][2], w)}))
            else:
                plan.append((0, alphabet.char[w[0]]))
        return re.compile(pattern), lambda m: "".join(t[m.group(g)] if g else t for g, t in plan)


@lru_cache(maxsize=400_000)
def distance(a, b):
    """Sounds to change, add or drop to make b from a."""
    if a == b:
        return 0
    while a and b and a[-1] == b[-1]:
        a, b = a[:-1], b[:-1]
    while a and b and a[0] == b[0]:
        a, b = a[1:], b[1:]
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(last + (x != y), row[j] + 1, row[j - 1] + 1)
    return row[-1]


def alignment(a, b):
    """Cheapest edits from a to b as (position in a, old sound or "", new sound or "")."""
    n, m = len(a), len(b)
    d = [[i + j if not i * j else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i-1][j-1] + (a[i-1] != b[j-1]), d[i-1][j] + 1, d[i][j-1] + 1)
    i, j, out = n, m, []
    while i or j:
        if i and j and d[i][j] == d[i-1][j-1] + (a[i-1] != b[j-1]):
            i, j = i - 1, j - 1
            if a[i] != b[j]:
                out.append((i, a[i], b[j]))
        elif i and d[i][j] == d[i-1][j] + 1:
            i -= 1
            out.append((i, a[i], ""))
        else:
            j -= 1
            out.append((i, "", b[j]))
    return out[::-1]


class Words:
    """The word list of one book: pairs of ancestor and daughter. Every fifth pair is a witness: it
    is shown to all but never counted, and tells whether the laws hold for words they were not made
    for."""

    def __init__(self, key, family, ancestor, daughter, pairs):
        self.key, self.family, self.ancestor, self.daughter = key, family, ancestor, daughter
        self.pairs = pairs                      # (old, new, meaning)
        self.alphabet = Alphabet()
        self.old = [self.alphabet.word(p[0]) for p in pairs]
        self.new = [self.alphabet.word(p[1]) for p in pairs]
        self.witness = [i % 5 == 4 for i in range(len(pairs))]

    def run(self, laws, words=None):
        text = EDGE + EDGE.join(self.old if words is None else words) + EDGE
        for law in laws:
            for s in law.symbols():
                self.alphabet.add(s)
        for law in laws:
            pattern, result = law.compiled(self.alphabet)
            text = pattern.sub(result, text)
            if len(text) > 80 * (len(self.old) + 1):
                raise Refused("these laws make the words grow without end")
        return text[1:-1].split(EDGE)

    def judge(self, laws):
        """What the laws give: sounds still wrong, how many words are right, how the witnesses do."""
        got = self.run(laws)
        wrong = right = seen = 0
        for a, b, w in zip(got, self.new, self.witness):
            if w:
                seen += 1
                right += a == b
            else:
                wrong += distance(a, b)
        counted = [i for i, w in enumerate(self.witness) if not w]
        return {"wrong_sounds": wrong, "words": len(counted), "words_right": sum(got[i] == self.new[i] for i in counted),
                "witnesses": seen, "witnesses_right": right}, got
