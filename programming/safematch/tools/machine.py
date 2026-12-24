"""What a plain processor can do with a rule, without thought. make_list.py uses it to leave out rules
that need no agent, and to tell apart rules that mean the same.

- star_normal_form: the known rewriting that removes loops over parts that can match nothing.
- Dfa: the smallest deterministic automaton of a rule; equal rules have equal fingerprints.
- eliminate: the textbook way from such an automaton back to a regular expression, in many orders.
- blow_up: whether the number of readings doubles again and again, and an input that shows it.
"""

import hashlib
import random
from collections import deque

from safematch import automata, syntax
from safematch.automata import Alphabet, Automaton, Work, cells
from safematch.syntax import Refused, alt, cat, ranges


def star_normal_form(t):
    k = t[0]
    if k in ("cat", "alt"):
        return (cat if k == "cat" else alt)(star_normal_form(x) for x in t[1])
    if k != "rep":
        return t
    body, lo, hi = t[1], t[2], t[3]
    if hi is None and (lo == 0 or Automaton.nullable(body)):
        return ("rep", inside_star(body), 0, None)
    if body[0] == "rep" and body[2] == 0 and body[3] == 1 and hi != 1:
        return ("rep", star_normal_form(body[1]), 0, hi)
    return ("rep", star_normal_form(body), lo, hi)


def inside_star(t):
    """A tree with the same star that itself does not match nothing."""
    k = t[0]
    if k == "alt":
        parts = [inside_star(x) for x in t[1] if x != ("empty",)]
        return alt(parts) if parts else ("empty",)
    if k == "cat" and Automaton.nullable(t):
        return alt(inside_star(x) for x in t[1])
    if k == "rep" and (t[3] is None and t[2] <= 1 or (t[2], t[3]) == (0, 1)
                       or t[2] == 0 and t[3] is not None and t[3] >= 1):
        return inside_star(t[1])
    return star_normal_form(t)


class Dfa:
    def __init__(self, tree, most=3000):
        a = Automaton(tree, False)
        alphabet, work = Alphabet(a), Work()
        start = frozenset([0])
        index, self.edges, self.final, todo = {start: 0}, [], [], deque([start])
        while todo:
            s = todo.popleft()
            self.final.append(automata.accepts(a, s))
            out = {}
            targets = set()
            for p in s:
                work.spend(1 + len(a.follow[p]))
                targets.update(a.follow[p])
            for m, qs in cells(((alphabet.mask(a, q), q) for q in targets), work):
                n = frozenset(qs)
                if n not in index:
                    if len(index) >= most:
                        raise Refused("too many states")
                    index[n] = len(index)
                    todo.append(n)
                out[index[n]] = out.get(index[n], 0) | m
            self.edges.append(out)
        self.cuts = alphabet.cuts
        self.minimize()

    def minimize(self):
        group = [int(f) for f in self.final]
        while True:
            keys = {}
            new = []
            for s, out in enumerate(self.edges):
                sig = {}
                for t, m in out.items():
                    sig[group[t]] = sig.get(group[t], 0) | m
                new.append(keys.setdefault((group[s], tuple(sorted(sig.items()))), len(keys)))
            if len(keys) == len(set(group)):
                break
            group = new
        edges, final = {}, {}
        for s, out in enumerate(self.edges):
            e = edges.setdefault(group[s], {})
            final[group[s]] = self.final[s]
            for t, m in out.items():
                e[group[t]] = e.get(group[t], 0) | m
        order, todo = {group[0]: 0}, deque([group[0]])       # breadth first, so equal is equal
        while todo:
            s = todo.popleft()
            for t, m in sorted(edges[s].items(), key=lambda x: x[1] & -x[1]):
                if t not in order:
                    order[t] = len(order)
                    todo.append(t)
        self.final = [final[s] for s in order]
        self.edges = [{order[t]: self.ranges(m) for t, m in edges[s].items()} for s in order]

    def ranges(self, m):
        ends = self.cuts[1:] + [syntax.TOP + 1]
        return ranges((c, e - 1) for i, (c, e) in enumerate(zip(self.cuts, ends)) if m >> i & 1)

    def fingerprint(self):
        text = repr([(f, sorted(e.items())) for f, e in zip(self.final, self.edges)])
        return hashlib.sha256(text.encode()).hexdigest()


def eliminate(dfa, longest, seed):
    """A pattern for the automaton by removing one state after the other, or None when it grows
    beyond "longest" characters."""
    rng = random.Random(seed)
    n = len(dfa.edges)
    START, END = -1, n
    into = {s: {} for s in range(-1, n + 1)}
    out = {s: {} for s in range(-1, n + 1)}

    total = 0

    def put(p, q, t, size):
        nonlocal total
        if q in out[p]:
            old, was = out[p][q]
            total -= was
            t = alt((old, t))
            if old[0] == t[1][1][0] == "chars":
                t = syntax.simplify(t)
            size = len(syntax.show(t)) if t[0] == "chars" else was + size + 1
        out[p][q] = into[q][p] = (t, size)
        total += size

    put(START, 0, ("empty",), 0)
    for s, e in enumerate(dfa.edges):
        for t, rs in e.items():
            put(s, t, ("chars", rs), len(syntax.show(("chars", rs))))
        if dfa.final[s]:
            put(s, END, ("empty",), 0)
    left = set(range(n))

    def weight(s):
        loop = out[s][s][1] if s in out[s] else 0
        ins = [v[1] for p, v in into[s].items() if p != s]
        outs = [v[1] for q, v in out[s].items() if q != s]
        w = sum(ins) * max(len(outs) - 1, 0) + sum(outs) * max(len(ins) - 1, 0) \
            + loop * max(len(ins) * len(outs) - 1, 0)
        return w * (1 + seed * 0.2 * rng.random())

    while left:
        s = min(left, key=weight)
        left.remove(s)
        loop = out[s].pop(s, None)
        into[s].pop(s, None)
        middle = [("rep", loop[0], 0, None)] if loop else []
        ins, outs = into.pop(s), out.pop(s)
        for p in ins:
            total -= ins[p][1]
            del out[p][s]
        for q in outs:
            total -= outs[q][1]
            del into[q][s]
        total -= loop[1] if loop else 0
        for p, (a, x) in ins.items():
            for q, (b, y) in outs.items():
                put(p, q, cat([a] + middle + [b]), x + y + (loop[1] + 1 if loop else 0))
                if total > 1.5 * longest:  # every edge ends up in the pattern; tidy saves some
                    return None
    pattern = syntax.show(tidy(out[START][END][0]))
    return pattern if len(pattern) <= longest else None


def tidy(t):
    """x x* as x+ and (nothing|x) as x?, the same readings in fewer characters."""
    if t[0] == "rep":
        return ("rep", tidy(t[1]), t[2], t[3])
    if t[0] == "alt":
        parts = [tidy(x) for x in t[1]]
        full = [x for x in parts if x != ("empty",)]
        return ("rep", alt(full), 0, 1) if len(full) < len(parts) and full else alt(parts)
    if t[0] != "cat":
        return t
    out = []
    for x in t[1]:
        x = tidy(x)
        for y in x[1] if x[0] == "cat" else (x,):
            if y[0] == "rep" and y[2:] == (0, None):
                body = list(y[1][1]) if y[1][0] == "cat" else [y[1]]
                if out[-len(body):] == body:
                    del out[-len(body):]
                    y = ("rep", y[1], 1, None)
            out.append(y)
    return cat(out)


def by_machine(dfa, longest, tries=12):
    """The shortest safe pattern found without thought, or None."""
    best = None
    for seed in range(tries if len(dfa.edges) <= 60 else 2 if len(dfa.edges) <= 200 else 0):
        p = eliminate(dfa, longest, seed)
        if p is None or best and len(p) >= len(best):
            continue
        try:
            if automata.readings(Automaton(syntax.parse_pattern(p), True))[0] <= automata.WAYS:
                best = p
        except Refused:
            pass
    return best


def blow_up(a, most=1_500_000):
    """(start, repeated) such that every further "repeated" at least doubles the readings, or None.
    Two readings of one text form a pair; they multiply without end when a pair of equal states
    leads to different ones, or twice to the same, and back. Looks at "most" steps at the utmost, so
    None can also mean: not found."""
    alphabet = Alphabet(a)
    nodes, edges, text, todo = {(0, 0): 0}, [], [""], deque([(0, 0)])
    while todo:
        p, q = todo.popleft()
        out = {}
        most -= len(a.follow[p]) * len(a.follow[q])
        if most < 0:
            edges.extend({} for _ in range(len(nodes) - len(edges)))
            break
        for r, m in a.follow[p].items():
            for s, n in a.follow[q].items():
                both = alphabet.mask(a, r) & alphabet.mask(a, s)
                if not both:
                    continue
                pair = (min(r, s), max(r, s))
                if pair not in nodes:
                    nodes[pair] = len(nodes)
                    text.append(text[nodes[p, q]] + alphabet.char(both))
                    todo.append(pair)
                double = p == q and r == s and m > 1
                old = out.get(nodes[pair])
                out[nodes[pair]] = (alphabet.char(both), double or bool(old and old[1]))
        edges.append(out)
    names = list(nodes)
    part = components(edges)
    for i, (p, q) in enumerate(names):
        if p != q:
            continue
        for j, (c, double) in edges[i].items():
            if part[i] != part[j] or not (double or names[j][0] != names[j][1]):
                continue
            seen, todo = {j: c}, deque([j])
            while todo:
                k = todo.popleft()
                if k == i:
                    return text[i], seen[k]
                for l, (d, _) in edges[k].items():
                    if part[l] == part[i] and l not in seen:
                        seen[l] = seen[k] + d
                        todo.append(l)
    return None


def components(edges):
    """The strongly connected component of every node (Tarjan, without recursion)."""
    n = len(edges)
    low, num, part, stack, count = [0] * n, [-1] * n, [-1] * n, [], 0
    for root in range(n):
        if num[root] >= 0:
            continue
        work = [(root, iter(edges[root]))]
        num[root] = low[root] = count
        count += 1
        stack.append(root)
        while work:
            v, it = work[-1]
            for w in it:
                if num[w] < 0:
                    num[w] = low[w] = count
                    count += 1
                    stack.append(w)
                    work.append((w, iter(edges[w])))
                    break
                if part[w] < 0:
                    low[v] = min(low[v], num[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == num[v]:
                    while True:
                        w = stack.pop()
                        part[w] = v
                        if w == v:
                            break
    return part
