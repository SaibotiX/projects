"""Builds the list of problems from Gauthier and Urban's pairs of programs and the names in the OEIS.

    python3 tools/make_list.py PAIRS NAMES.gz OUT [SOLVED]

PAIRS is src/smt_benchmark_progpairs_sem_good of github.com/barakeel/oeis-synthesis (GPL-3.0).
NAMES.gz is https://oeis.org/names.gz (CC BY-SA 4.0). A loop inside a program becomes a function
r1, r2, ...; loops that are the same after renaming share one, so what is proved about it for one
sequence serves the others. SOLVED is the output of tools/provers.py for a list built without it:
what an ordinary prover solved there is left out, being no work for anybody who thinks. Left out are
also programs with an unbounded search, equal pairs, sequences the OEIS calls duplicates, and the
three that everyn/language.txt proves as examples.

Order: of every three problems two are the shortest left, and one is drawn by the hash of its number,
so that problems of every size are open at any time.
"""

import gzip
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from everyn.kernel import Evaluator, Reader, TooLong, define, read_functions, show, variables

EXAMPLES = {"A217", "A23607", "A302"}
X, Y, K = ("v", "x"), ("v", "y"), ("v", "k")
OPS = {"D": "+", "E": "-", "F": "*", "G": "div", "H": "mod"}


def decode(code):
    """A program in postfix letters as a tree: x, y, numbers, operations, if, loop, loop2."""
    stack = []
    for c in code.split():
        if c in "ABC":
            stack.append(("n", "ABC".index(c)))
        elif c in "KL":
            stack.append(("v", "xy"["KL".index(c)]))
        elif c in OPS:
            b, a = stack.pop(), stack.pop()
            stack.append((OPS[c], a, b))
        elif c in "IJN":
            n = 5 if c == "N" else 3
            stack[-n:] = [(c,) + tuple(stack[-n:])]
        else:
            raise ValueError(c)
    assert len(stack) == 1
    return stack[0]


class Compiler:
    def __init__(self):
        self.names, self.texts = {}, []

    def function(self, shape, text):
        """The name of the function with this shape; text(name) defines it when it is new."""
        if shape not in self.names:
            self.names[shape] = f"r{len(self.names) + 1}"
            self.texts.append("def " + text(self.names[shape]))
        return self.names[shape]

    def term(self, p, x, y):
        """Program p with the terms x and y for its two variables."""
        op = p[0]
        if op == "n":
            return p
        if op == "v":
            return x if p[1] == "x" else y
        if op in OPS.values():
            out = (op, self.term(p[1], x, y), self.term(p[2], x, y))
            constant = out[1][0] == out[2][0] == "n" and out[2][1] + (op not in ("div", "mod"))
            value = Evaluator({}, 100).value(out, {}) if constant else -1
            return ("n", value) if value >= 0 else out
        if op == "I":
            c, a, b = (self.term(q, X, Y) for q in p[1:])
            used = [v for v in ("x", "y") if v in variables(c) | variables(a) | variables(b)]
            args = ", ".join(used)
            name = self.function(("I", c, a, b), lambda f:
                                 f"{f}({args}) = if {show(c)} <= 0 then {show(a)} else {show(b)}")
            return ("f", name, tuple({"x": x, "y": y}[v] for v in used))
        k = ("-", K, ("n", 1))
        a = ("v", "a")
        if op == "J":
            count, start = self.term(p[2], x, y), self.term(p[3], x, y)
            # The body once with a stand-in for the function's own name, which is its shape.
            body = self.term(p[1], ("f", "SELF", (k, a)), K)
            name = self.function(("J", body), lambda f:
                                 f"{f}(k, a) = if k <= 0 then a else {show(body).replace('SELF', f)}")
            return ("f", name, (count, start))
        b = ("v", "b")
        count, s, t = (self.term(q, x, y) for q in p[3:])
        first, second = ("f", "SELF", (k, a, b)), ("f", "PAIR", (k, a, b))
        f, g = self.term(p[1], first, second), self.term(p[2], first, second)
        def text(n):
            own = lambda t: show(t).replace("SELF", n).replace("PAIR", n + "b")
            return (f"{n}(k, a, b) = if k <= 0 then a else {own(f)}\n"
                    f"also {n}b(k, a, b) = if k <= 0 then b else {own(g)}")
        return ("f", self.function(("N", f, g), text), (count, s, t))


def mixed(problems):
    left = dict.fromkeys(problems)
    drawn = iter(sorted(problems, key=lambda p: hashlib.sha256(p[0].encode()).digest()))
    out = []
    while left:
        if len(out) % 3 == 2:
            p = next(p for p in drawn if p in left)
        else:
            p = next(iter(left))
        del left[p]
        out.append(p)
    return out


def main(pairs, names, out, solved=None):
    easy = EXAMPLES | {line.split()[0] for line in open(solved) if " -" not in line} if solved else EXAMPLES
    problems, seen = [], set()
    lines = [line.rstrip("\n").split(" | ") for line in open(pairs)]
    lines.sort(key=lambda l: (len(l[1]) + len(l[2]), int(l[0][1:])))
    title = {}
    with gzip.open(names, "rt", encoding="utf-8") as f:
        for line in f:
            title[line[:7]] = " ".join(line[8:].split())
    compiler = Compiler()
    n = ("v", "n")
    for number, a, b in lines:
        name = title.get("A" + number[1:].zfill(6), "Duplicate of nothing")
        if number in easy or "M" in (a + " " + b).split() or name.startswith("Duplicate of"):
            continue
        a, b = decode(a), decode(b)
        if (a, b) in seen:
            continue
        seen.add((a, b))
        # The second variable is 0 at the top level, as in the original semantics.
        short, fast = (show(compiler.term(p, n, ("n", 0))) for p in (a, b))
        problems.append((number, short, fast, name))
    functions = {}
    for t in compiler.texts:
        r = Reader(t)
        r.take("def")
        define(read_functions(r), functions)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(compiler.texts) + "\n\n")
        for p in mixed(problems):
            f.write(" | ".join(p) + "\n")
    print(len(problems), "problems,", len(compiler.texts), "functions")


if __name__ == "__main__":
    main(*sys.argv[1:])
