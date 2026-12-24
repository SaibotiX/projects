"""The two exact checks: does a pattern accept the same texts as a rule, and how many ways can a
backtracking engine read any start of an input.

Both work on position automata (Glushkov): one state per character class written in the tree. Each
edge carries the number of ways the tree reaches it. With repeated parts never matching the empty
text, those numbers count exactly the readings that a backtracking engine (Python, JavaScript, PCRE,
Java) tries one after the other. If every start of every input has at most WAYS readings, matching
the whole of an input of length n takes at most about WAYS * n steps, whatever the input.

Costs are counted in states, not seconds, so every machine reaches the same verdict.
"""

from bisect import bisect_right
from collections import deque

from .syntax import Refused

WAYS = 8                  # readings allowed for any start of an input
MAX_POSITIONS = 6000      # character classes once counts are written out
MAX_STATES = 60_000       # sets or vectors visited by one check
MAX_EDGES = 300_000       # connections between positions
MAX_WORK = 12_000_000     # connections followed by one check


class Work:
    """Counts what a check does, so that no pattern can keep the site busy for long."""

    def __init__(self):
        self.left = MAX_WORK

    def spend(self, n):
        self.left -= n
        if self.left < 0:
            raise Refused("the check needs too much work: this pattern or rule is too large")


class Automaton:
    """Positions 1..n; 0 is the start. follow[p] maps q to the number of ways p goes to q."""

    def __init__(self, tree, counted):
        # counted: count readings and refuse repeated parts that can match nothing (patterns);
        # otherwise only the language matters (rules of a standard).
        self.counted = counted
        self.cls = [()]
        self.follow = [{}]
        self.edges = 0
        null, first, last = self.build(tree)
        self.follow[0] = first
        self.last = dict(last)
        self.null = null

    def clip(self, v):
        return min(v, WAYS + 1) if self.counted else min(v, 1)

    def new(self, rs):
        if len(self.cls) > MAX_POSITIONS:
            raise Refused(f"more than {MAX_POSITIONS} character classes once counts are written out")
        self.cls.append(rs)
        self.follow.append({})
        return len(self.cls) - 1

    def link(self, last, first):
        self.edges += len(last) * len(first)
        if self.edges > MAX_EDGES:
            raise Refused(f"too large: more than {MAX_EDGES} connections between its parts")
        for p, a in last.items():
            f = self.follow[p]
            for q, b in first.items():
                f[q] = self.clip(f.get(q, 0) + a * b)

    def join(self, x, y):
        """The automaton parts of x followed by y; y was built after x."""
        n1, f1, l1 = x
        n2, f2, l2 = y
        self.link(l1, f2)
        first = dict(f1)
        if n1:
            first |= {q: self.clip(n1 * b) for q, b in f2.items()}
        last = dict(l2)
        if n2:
            last |= {p: self.clip(n2 * a) for p, a in l1.items()}
        return self.clip(n1 * n2), first, last

    def build(self, t):
        k = t[0]
        if k == "chars":
            p = self.new(t[1])
            return 0, {p: 1}, {p: 1}
        if k == "empty":
            return 1, {}, {}
        if k == "cat":
            out = (1, {}, {})
            for x in t[1]:
                out = self.join(out, self.build(x))
            return out
        if k == "alt":
            null, first, last = 0, {}, {}
            for x in t[1]:
                n, f, l = self.build(x)
                null = self.clip(null + n)
                for d, s in ((first, f), (last, l)):
                    for p, v in s.items():
                        d[p] = self.clip(d.get(p, 0) + v)
            return null, first, last
        if k == "rep":
            body, lo, hi = t[1], t[2], t[3]
            if (lo, hi) == (0, 1):
                n, f, l = self.build(body)
                return self.clip(n + 1), f, l
            if self.counted and self.nullable(body):
                raise Refused("a repeated part can match the empty text: an engine may try it in "
                              "countless ways. Make the part itself non-empty")
            out = (1, {}, {})
            for _ in range(lo - 1 if hi is None and lo else lo):
                out = self.join(out, self.build(body))
            if hi is None:
                n, f, l = self.build(body)
                self.link(l, f)
                loop = (n if lo else 1, f, l)
                return self.join(out, loop)
            tail = (1, {}, {})
            # x{0,k} is read as (x(x(...)?)?)?: one reading per count, as engines count.
            parts = [self.build(body) for _ in range(hi - lo)]
            for part in reversed(parts):
                n, f, l = self.join(part, tail)
                tail = (self.clip(n + 1), f, l)
            return self.join(out, tail)
        raise Refused(f"cannot build {k}")

    @staticmethod
    def nullable(t):
        k = t[0]
        if k == "chars":
            return False
        if k == "empty":
            return True
        if k == "cat":
            return all(map(Automaton.nullable, t[1]))
        if k == "alt":
            return any(map(Automaton.nullable, t[1]))
        return t[2] == 0 or Automaton.nullable(t[1])


class Alphabet:
    """Code points cut into atoms that no class of either automaton divides. Each position's class
    is kept as a bit mask of atoms."""

    def __init__(self, *automata):
        cuts = {0}
        for a in automata:
            for rs in a.cls[1:]:
                for lo, hi in rs:
                    cuts.update((lo, hi + 1))
        self.cuts = sorted(cuts)
        self.masks = {}       # (automaton id, position) -> atoms as bits

    def mask(self, a, p):
        key = (id(a), p)
        if key not in self.masks:
            m = 0
            for lo, hi in a.cls[p]:
                i, j = bisect_right(self.cuts, lo) - 1, bisect_right(self.cuts, hi)
                m |= ((1 << (j - i)) - 1) << i
            self.masks[key] = m
        return self.masks[key]

    def char(self, mask):
        atom = (mask & -mask).bit_length() - 1
        lo = self.cuts[atom]
        hi = self.cuts[atom + 1] - 1 if atom + 1 < len(self.cuts) else 0x10FFFF
        for c in range(max(lo, 0x21), min(hi, 0x7E) + 1):
            return chr(c)
        return chr(lo)


def cells(items, work):
    """items: (mask, value) pairs. Returns (mask, values) for every set of atoms on which exactly
    the same items apply, leaving out atoms where none applies."""
    groups = {}
    for m, v in items:
        groups.setdefault(m, []).append(v)
    out = []
    for m, v in groups.items():
        work.spend(len(out) + len(v))
        nxt, rest = [], m
        for cm, vs in out:
            both = cm & m
            if both:
                nxt.append((both, vs + v))
                if cm & ~m:
                    nxt.append((cm & ~m, vs))
                rest &= ~cm
            else:
                nxt.append((cm, vs))
        if rest:
            nxt.append((rest, list(v)))
        out = nxt
    return out


def steps(a, alphabet, states, tag, work):
    """For a set of positions: (atoms, next set) for each group of atoms that lead alike."""
    targets = set()
    for p in states:
        work.spend(1 + len(a.follow[p]))
        targets.update(a.follow[p])
    return [(alphabet.mask(a, q), (tag, q)) for q in targets]


def accepts(a, states):
    return any(p in a.last for p in states) or (0 in states and a.null > 0)


def difference(left, right):
    """None if both accept the same texts, else the shortest text that one of them accepts and the
    other does not, and which one accepts it."""
    alphabet, work = Alphabet(left, right), Work()
    start = (frozenset([0]), frozenset([0]))
    seen, todo = {start: ""}, deque([start])
    while todo:
        pair = todo.popleft()
        text = seen[pair]
        a, b = accepts(left, pair[0]), accepts(right, pair[1])
        if a != b:
            return text, "pattern" if a else "rule"
        items = (steps(left, alphabet, pair[0], 0, work)
                 + steps(right, alphabet, pair[1], 1, work))
        for m, vs in sorted(cells(items, work), key=lambda c: c[0] & -c[0]):
            nxt = (frozenset(q for t, q in vs if t == 0), frozenset(q for t, q in vs if t == 1))
            if nxt not in seen:
                if len(seen) >= MAX_STATES:
                    raise Refused("the comparison needs too many states: this rule or pattern is "
                                  "too large to check")
                seen[nxt] = text + alphabet.char(m)
                todo.append(nxt)
    return None


def readings(a):
    """The largest number of readings of any start of an input, up to WAYS + 1, and a shortest
    input start that has that many."""
    alphabet, work = Alphabet(a), Work()
    start = ((0, 1),)
    seen, todo = {start: ""}, deque([start])
    worst, worst_text = 1, ""
    while todo:
        vec = todo.popleft()
        text = seen[vec]
        weight = {}
        for p, c in vec:
            work.spend(1 + len(a.follow[p]))
            for q, m in a.follow[p].items():
                weight[q] = min(weight.get(q, 0) + c * m, WAYS + 1)
        for m, qs in sorted(cells(((alphabet.mask(a, q), q) for q in weight), work),
                            key=lambda c: c[0] & -c[0]):
            v = tuple(sorted((q, weight[q]) for q in qs))
            total = sum(w for _, w in v)
            if total > worst:
                worst, worst_text = min(total, WAYS + 1), text + alphabet.char(m)
                if worst > WAYS:
                    return worst, worst_text
            if v not in seen:
                if len(seen) >= MAX_STATES:
                    raise Refused("counting the readings needs too many states: the pattern is too "
                                  "large to check")
                seen[v] = text + alphabet.char(m)
                todo.append(v)
    return worst, worst_text
