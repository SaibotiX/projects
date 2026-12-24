"""The checker: decides whether a text proves a statement about whole numbers. Everything rests on it.

Terms are integers built from + - * div mod and named functions. div rounds down, mod is what is
left, and by zero they are fixed as "a div 0 = 0" and "a mod 0 = a", so every term has a value.
A function either does not call itself, or has the form
    f(k, ...) = if k <= 0 then BASE else STEP
where BASE does not call the group being defined and STEP calls it only with first argument k-1.
So every function is total, and the equation that defines it can never contradict anything.

A proof is a list of steps. Each step adds a fact to those known; a block is finished when its goal
follows from the facts by linear arithmetic over the integers, with every product of unknowns taken
as one more unknown. Nothing is searched for beyond that: finding the facts is the work.

The cost of a check is counted in operations, not seconds, so all machines give the same verdict.
"""

import re
from fractions import Fraction
from math import gcd

MAX_TEXT = 60_000
MAX_NODES = 30_000      # size of all terms of a text, with powers written out
MAX_GROUP = 4           # functions defined together
MAX_WORK = 2_000_000


class Refused(Exception):
    """The text is not a proof. The message says where and why."""

    def __init__(self, why):
        super().__init__(why if len(why) < 6000 else why[:4000] + " [...] " + why[-1500:])


class TooLong(Refused):
    pass


class Work:
    """Operations left for one check."""

    def __init__(self, limit=MAX_WORK):
        self.left = limit

    def spend(self, n=1):
        self.left -= n
        if self.left < 0:
            raise TooLong("the check needs too many operations: use fewer facts, or smaller lemmas")


# ---------------------------------------------------------------- reading

TOKEN = re.compile(r"\s+|#[^\n]*|(\d+)|([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)|(<=|>=|=>|[-+*^()=<>,:{}])", re.ASCII)
RESERVED = {"div", "mod", "if", "then", "else", "def", "also", "lemma", "open", "goal", "induct",
            "use", "unfold", "have", "case", "mul", "by", "same", "euclid", "quot", "eval", "and",
            "finish", "counterexample", "IH"}
RELATIONS = {"=", "<=", "<", ">=", ">"}
OPERATIONS = {"+", "-", "*", "div", "mod"}


class Reader:
    @classmethod
    def of_list(cls, text):
        """For the list of problems, which is longer than any text an agent may send."""
        return cls(text, limit=None)

    def __init__(self, text, limit=MAX_TEXT):
        if limit and len(text) > limit:
            raise Refused(f"the text is longer than {MAX_TEXT} characters")
        self.tokens, self.at, pos, line = [], 0, 0, 1
        while pos < len(text):
            m = TOKEN.match(text, pos)
            if not m:
                raise Refused(f"line {line}: cannot read {text[pos]!r}")
            if m.lastindex:
                self.tokens.append((m.group(), line))
            line += m.group().count("\n")
            pos = m.end()
        self.tokens.append(("", line))
        self.depth, self.nodes, self.max_nodes = 0, 0, MAX_NODES if limit else 10**9

    def count(self, n=1):
        self.nodes += n
        if self.nodes > self.max_nodes:
            self.fail("the terms of this text are too large")

    @property
    def token(self):
        return self.tokens[self.at][0]

    @property
    def line(self):
        return self.tokens[self.at][1]

    def fail(self, why):
        raise Refused(f"line {self.line}: {why}")

    def take(self, *wanted):
        t = self.token
        if wanted and t not in wanted:
            self.fail(f"expected {' or '.join(map(repr, wanted))}, found {t or 'the end'!r}")
        self.at += 1
        return t

    def skip(self, t):
        if self.token == t:
            self.at += 1
            return True
        return False

    def name(self):
        t = self.token
        if not re.match(r"[A-Za-z_]", t) or t in RESERVED:
            self.fail(f"expected a name, found {t or 'the end'!r}")
        self.at += 1
        return t

    def number(self):
        if not self.token.isdigit():
            self.fail(f"expected a number, found {self.token or 'the end'!r}")
        if len(self.token) > 400:
            self.fail("this number is too long")
        return int(self.take())

    def names(self):
        self.take("(")
        out = []
        while not self.skip(")"):
            if out:
                self.take(",")
            out.append(self.name())
        if len(set(out)) != len(out):
            self.fail("a variable is listed twice")
        return out

    def term(self):
        self.depth += 1
        if self.depth > 100:
            self.fail("nested too deeply")
        left = self.product()
        while self.token in ("+", "-"):
            left = (self.take(), left, self.product())
        self.depth -= 1
        return left

    def product(self):
        left = self.factor()
        while self.token in ("*", "div", "mod"):
            left = (self.take(), left, self.factor())
        return left

    def factor(self):
        if self.skip("-"):
            self.depth += 1
            if self.depth > 100:
                self.fail("nested too deeply")
            out = ("-", ("n", 0), self.factor())
            self.depth -= 1
            return out
        before = self.nodes
        base = self.atom()
        if self.skip("^"):
            power = self.number()
            if power > 12:
                self.fail("^ takes a fixed exponent up to 12; define a function for other powers")
            self.count(power * (self.nodes - before))
            out = ("n", 1)
            for i in range(power):
                out = base if i == 0 else ("*", out, base)
            return out
        return base

    def atom(self):
        self.count()
        if self.token.isdigit():
            return ("n", self.number())
        if self.skip("("):
            out = self.term()
            self.take(")")
            return out
        name = self.name()
        return ("f", name, self.terms()) if self.token == "(" else ("v", name)

    def terms(self):
        self.take("(")
        out = []
        while not self.skip(")"):
            if out:
                self.take(",")
            out.append(self.term())
        return tuple(out)

    def relation(self):
        left = self.term()
        if self.token not in RELATIONS:
            self.fail(f"expected = <= < >= or >, found {self.token or 'the end'!r}")
        return (self.take(), left, self.term())

    def relations(self):
        out = [self.relation()]
        while self.skip("and"):
            out.append(self.relation())
        return out


def show(t):
    """A term or relation as text that reads back to the same thing."""
    if t[0] == "n":
        return str(t[1])
    if t[0] == "v":
        return t[1]
    if t[0] == "f":
        return f"{t[1]}({', '.join(map(show, t[2]))})"
    left, right = show(t[1]), show(t[2])
    if t[0] not in RELATIONS:
        if t[1][0] in OPERATIONS and t[0] not in ("+", "-"):
            left = f"({left})"
        if t[2][0] in OPERATIONS:
            right = f"({right})"
    return f"{left} {t[0]} {right}"


# ---------------------------------------------------------------- functions

class Function:
    """f(params) = body, or: if test <= 0 then base else body. "group" names the functions defined
    together with it; empty when it does not call itself."""

    def __init__(self, name, params, test, base, body, group):
        self.name, self.params, self.test, self.base, self.body = name, params, test, base, body
        self.group = group
        self.steady = all(c[2][1:] == tuple(("v", p) for p in params[1:])
                          for c in calls(body, group))

    def show(self):
        head = f"{self.name}({', '.join(self.params)})"
        if self.test is None:
            return f"{head} = {show(self.body)}"
        return f"{head} = if {show(self.test)} <= 0 then {show(self.base)} else {show(self.body)}"


def calls(t, names):
    if t[0] == "f":
        if t[1] in names:
            yield t
        for a in t[2]:
            yield from calls(a, names)
    elif t[0] not in ("n", "v"):
        yield from calls(t[1], names)
        yield from calls(t[2], names)


def variables(t):
    if t[0] == "v":
        return {t[1]}
    if t[0] == "n":
        return set()
    return set().union(*map(variables, t[2] if t[0] == "f" else t[1:]))


def read_functions(r):
    """After "def": one function, or several that call each other, joined by "also"."""
    raw = []
    while True:
        line, name, params = r.line, r.name(), r.names()
        r.take("=")
        if r.skip("if"):
            test = r.term()
            r.take("<=")
            if r.token != "0":
                r.fail("a definition compares with 0 only: for x <= 2 write if x - 2 <= 0 then .. else ..")
            r.take("0")
            r.take("then")
            base = r.term()
            r.take("else")
            raw.append((line, name, params, test, base, r.term()))
        else:
            raw.append((line, name, params, None, None, r.term()))
        if not r.skip("also"):
            return raw


def define(raw, functions):
    """Adds the group to "functions" after checking that every function in it is total."""
    group = {d[1] for d in raw}
    if len(raw) > MAX_GROUP:
        raise Refused(f"line {raw[0][0]}: at most {MAX_GROUP} functions can be defined together")
    if len(group) != len(raw):
        raise Refused(f"line {raw[0][0]}: a function is defined twice")
    arity = {d[1]: len(d[2]) for d in raw}
    new = {}
    for line, name, params, test, base, body in raw:
        def bad(why):
            raise Refused(f"line {line}: {name}: {why}")
        if name in functions:
            bad("this name is taken")
        for t in (test, base, body):
            if t is None:
                continue
            if variables(t) - set(params):
                bad(f"unknown variable {min(variables(t) - set(params))}")
            known_functions(t, functions, arity, line)
        recursive = any(True for d in raw for t in d[3:] if t for _ in calls(t, group))
        if recursive:
            if test != ("v", params[0] if params else None):
                bad("a function that calls itself starts: if K <= 0, with K its first variable")
            if any(True for _ in calls(base, group)):
                bad("the part after then must not call the function being defined")
            step = ("-", ("v", params[0]), ("n", 1))
            if any(not c[2] or c[2][0] != step for c in calls(body, group)):
                bad(f"it may call itself only with first argument exactly {params[0]}-1")
        new[name] = Function(name, params, test, base, body, group if recursive else set())
    functions.update(new)


def known_functions(t, functions, extra, line):
    if t[0] == "f":
        n = extra[t[1]] if t[1] in extra else len(functions[t[1]].params) if t[1] in functions else None
        if n is None:
            raise Refused(f"line {line}: unknown function {t[1]}")
        if n != len(t[2]):
            raise Refused(f"line {line}: {t[1]} takes {n} arguments, not {len(t[2])}")
        for a in t[2]:
            known_functions(a, functions, extra, line)
    elif t[0] not in ("n", "v"):
        known_functions(t[1], functions, extra, line)
        known_functions(t[2], functions, extra, line)


def floor_div(a, b):
    return a // b if b else 0


def floor_mod(a, b):
    return a % b if b else a


class Evaluator:
    """Computes terms without unknowns. Raises TooLong when that is out of reach."""

    def __init__(self, functions, limit):
        self.functions, self.work, self.memo, self.depth = functions, Work(limit), {}, 0

    def value(self, t, env):
        op = t[0]
        if op == "n":
            return t[1]
        if op == "v":
            return env[t[1]]
        if op == "f":
            return self.call(t[1], tuple(self.value(a, env) for a in t[2]))
        a, b = self.value(t[1], env), self.value(t[2], env)
        self.work.spend(1 + (a.bit_length() + b.bit_length()) // 500)
        if op == "*" and a.bit_length() + b.bit_length() > 40_000:
            raise TooLong("numbers too large")
        return (a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else
                floor_div(a, b) if op == "div" else floor_mod(a, b))

    def call(self, name, args):
        key = (name, args)
        if key in self.memo:
            return self.memo[key]
        f = self.functions[name]
        self.work.spend()
        if f.group and f.steady and args[0] > 1 and (name, (args[0] - 1,) + args[1:]) not in self.memo:
            if args[0] > self.work.left:
                raise TooLong("too many steps")
            for k in range(1, args[0]):
                self.call(name, (k,) + args[1:])
        self.depth += 1
        if self.depth > 60:
            self.depth = 0
            raise TooLong("too deep")
        env = dict(zip(f.params, args))
        if f.test is not None and self.value(f.test, env) <= 0:
            out = self.value(f.base, env)
        else:
            out = self.value(f.body, env)
        self.depth -= 1
        self.memo[key] = out
        return out

    def holds(self, rel, env):
        a, b = self.value(rel[1], env), self.value(rel[2], env)
        return {"=": a == b, "<=": a <= b, "<": a < b, ">=": a >= b, ">": a > b}[rel[0]]


# ---------------------------------------------------------------- arithmetic
# A polynomial is a dict from monomials to numbers. A monomial is a sorted tuple of atoms; an atom
# is the text of a variable, or of a function, div or mod applied to polynomials in normal form, so
# equal atoms have equal text. () is the constant monomial.

def poly(t, work):
    work.spend()
    op = t[0]
    if op == "n":
        return {(): t[1]} if t[1] else {}
    if op == "v":
        return {(t[1],): 1}
    if op == "f":
        return {(f"{t[1]}({', '.join(poly_text(poly(a, work)) for a in t[2])})",): 1}
    a, b = poly(t[1], work), poly(t[2], work)
    if op == "+":
        return add(a, b, 1)
    if op == "-":
        return add(a, b, -1)
    if op == "*":
        return times(a, b, work)
    if not (a.keys() | b.keys()) - {()}:
        v = (floor_div if op == "div" else floor_mod)(a.get((), 0), b.get((), 0))
        return {(): v} if v else {}
    return {(f"{op}[{poly_text(a)}, {poly_text(b)}]",): 1}


def add(a, b, factor):
    out = dict(a)
    for m, c in b.items():
        c = out.get(m, 0) + factor * c
        if c:
            out[m] = c
        else:
            out.pop(m, None)
    return out


def times(a, b, work):
    work.spend(len(a) * len(b))
    out = {}
    for m, c in a.items():
        for n, d in b.items():
            k = tuple(sorted(m + n))
            if len(k) > 60:
                raise Refused("a product has more than 60 factors")
            v = out.get(k, 0) + c * d
            if v:
                out[k] = v
            else:
                del out[k]
    if len(out) > 3000:
        raise TooLong("an expression has too many terms")
    return out


def poly_text(p):
    if not p:
        return "0"
    out = ""
    for m in sorted(p, key=lambda m: (-len(m), m)):
        c = p[m]
        body = "*".join(m)
        size = "" if abs(c) == 1 and m else str(abs(c))
        out += (" - " if c < 0 else " + ") + size + ("*" if size and m else "") + body
    return out[3:] if out.startswith(" + ") else "-" + out[3:]


class Facts:
    """What is known in a block: equations, solved for one monomial each, and polynomials >= 0."""

    def __init__(self, work):
        self.work, self.solved, self.least, self.false, self.said = work, {}, {}, False, []

    def copy(self):
        c = Facts(self.work)
        self.work.spend(len(self.solved) + len(self.least) + len(self.said))
        c.solved, c.least, c.false = dict(self.solved), dict(self.least), self.false
        c.said = list(self.said)
        return c

    def reduce(self, p):
        """p with the solved monomials replaced. An atom solved by a linear value is replaced inside
        products too; its value holds no solved atom, so this ends."""
        while True:
            for m in p:
                if m in self.solved:
                    part, value = (), self.solved[m]
                    break
                atom = next((a for a in m if (a,) in self.solved and linear(self.solved[(a,)])), None)
                if atom is not None:
                    i = m.index(atom)
                    part, value = m[:i] + m[i + 1:], self.solved[(atom,)]
                    break
            else:
                return p
            self.work.spend(len(p) + len(value))
            c = p[m]
            p = add({k: v for k, v in p.items() if k != m}, times({part: c}, value, self.work), 1)

    def equal(self, p):
        """Adds p = 0."""
        self.work.spend(10 + len(self.solved) + len(self.least))
        p = whole(self.reduce(p))
        g = gcd(*(c for m, c in p.items() if m))
        if not g:
            self.false |= bool(p)
            return
        if p.get((), 0) % g:
            self.false = True
            return
        # A plain variable is solved for last: that would rewrite every product it is part of.
        pivot = min((m for m in p if m),
                    key=lambda m: (len(m) == 1 and m[0].isidentifier(), abs(p[m]), -len(m), m))
        value = {m: Fraction(-c, p[pivot]) for m, c in p.items() if m != pivot}
        if len(pivot) == 1 and linear(value) and any(
                pivot[0] in m and m != pivot for q in (*self.solved.values(), self.solved, *map(dict, self.least)) for m in q):
            # Products already stored hold this atom: put its value into them by adding all again.
            solved, least = self.solved, self.least
            self.solved, self.least = {pivot: value}, {}
            for m, q in sorted(solved.items(), key=lambda e: len(e[0])):
                self.equal(add({m: 1}, q, -1))
            for key, c in least.items():
                self.at_least(dict(key) | {(): c})
            return
        self.solved = {m: self.swap(q, pivot, value) for m, q in self.solved.items()}
        self.solved[pivot] = value
        old, self.least = self.least, {}
        for key, c in old.items():
            q = dict(key)
            q[()] = c
            self.at_least(self.swap(q, pivot, value))

    def swap(self, p, m, value):
        if m not in p:
            return p
        self.work.spend(len(value))
        return add({k: v for k, v in p.items() if k != m}, value, p[m])

    def at_least(self, p):
        """Adds p >= 0, with the constant rounded down as far as whole numbers allow."""
        p = whole(self.reduce(p))
        c = p.pop((), 0)
        if not p:
            self.false |= c < 0
            return
        g = gcd(*p.values())
        key = tuple(sorted((m, v // g) for m, v in p.items()))
        c //= g
        if key in self.least and c >= self.least[key]:
            return
        self.least[key] = c
        other = self.least.get(tuple((m, -v) for m, v in key))
        if other is not None and c + other <= 0:
            if c + other < 0:
                self.false = True
            else:
                self.equal(dict(key) | {(): c})

    def assume(self, rel):
        op, a, b = rel
        a, b = poly(a, self.work), poly(b, self.work)
        self.said.append(rel)       # after poly, which has counted its size
        if op == "=":
            self.equal(add(a, b, -1))
        elif op in ("<=", "<"):
            self.at_least(add(add(b, a, -1), {(): op == "<" and 1 or 0}, -1))
        else:
            self.at_least(add(add(a, b, -1), {(): op == ">" and 1 or 0}, -1))

    def proves(self, rel):
        if self.false:
            return True
        op, a, b = rel
        a, b = poly(a, self.work), poly(b, self.work)
        d = self.reduce(add(b, a, -1) if op in ("<=", "<", "=") else add(a, b, -1))
        if op == "=":
            return not d or (self.refutes(add(d, {(): 1}, -1)) and
                             self.refutes(add({m: -c for m, c in d.items()}, {(): 1}, -1)))
        # The goal d >= 0 (or d >= 1) fails exactly when -d - 1 >= 0 (or -d >= 0).
        return self.refutes(add({m: -c for m, c in d.items()}, {(): 0 if op in ("<", ">") else 1}, -1))

    def refutes(self, p):
        """True if p >= 0 together with the facts is impossible."""
        trial = self.copy()
        trial.at_least(p)
        return trial.false or impossible([dict(k) | {(): c} for k, c in trial.least.items()], self.work)


def linear(p):
    return all(len(m) <= 1 for m in p)


def whole(p):
    """p times the smallest positive number that makes all its coefficients integers."""
    m = 1
    for c in p.values():
        if isinstance(c, Fraction):
            m = m * c.denominator // gcd(m, c.denominator)
    return {k: int(c * m) for k, c in p.items() if c}


def impossible(rows, work):
    """True if some sum of the rows, with weights >= 0, is a negative constant: then not all rows
    can be >= 0. Rows that cannot take part are dropped first; the weights are then sought by the
    simplex method in exact fractions, with Bland's rule, which always ends."""
    while True:
        up, down = set(), set()
        for r in rows:
            for m, c in r.items():
                (up if c > 0 else down).add(m)
        keep = [r for r in rows if all(m in up and m in down for m in r if m)]
        if len(keep) == len(rows):
            break
        rows = keep
    if not any(r.get((), 0) < 0 for r in rows):
        return False
    monomials = sorted({m for r in rows for m in r if m})
    # Equations: for each monomial the weighted sum is 0; for the constant it is -1.
    n = len(rows)
    table = [[Fraction(r.get(m, 0)) for r in rows] + [Fraction(0)] for m in monomials]
    table.append([Fraction(-r.get((), 0)) for r in rows] + [Fraction(1)])
    basis = [n + i for i in range(len(table))]  # one artificial variable for each equation
    cost = [sum(col) for col in zip(*table)]    # what the artificial variables still add up to
    while cost[n] > 0:
        enter = next((j for j in range(n) if cost[j] > 0), None)
        if enter is None:
            return False
        ratios = [(row[n] / row[enter], basis[i], i) for i, row in enumerate(table) if row[enter] > 0]
        if not ratios:
            return False
        i = min(ratios)[2]
        work.spend(3 * len(table) * (n + 1))
        p = table[i][enter]
        table[i] = [v / p for v in table[i]]
        for j, row in enumerate(table):
            if j != i and row[enter]:
                f = row[enter]
                table[j] = [a - f * b for a, b in zip(row, table[i])]
        f = cost[enter]
        cost = [a - f * b for a, b in zip(cost, table[i])]
        basis[i] = enter
    return True


# ---------------------------------------------------------------- statements and proofs

class Statement:
    """For all whole numbers, negative ones too, in place of the variables: if "given", then "then"."""

    def __init__(self, name, params, given, then):
        self.name, self.params, self.given, self.then = name, params, given, then

    def show(self):
        given = " and ".join(map(show, self.given))
        return (f"{self.name}({', '.join(self.params)}): {given + ' => ' if given else ''}"
                f"{' and '.join(map(show, self.then))}")

    def key(self):
        """The same for two statements that differ only in names of variables and of the lemma."""
        swap = {p: ("v", f"_{i}") for i, p in enumerate(self.params)}
        return " and ".join(show(put(r, swap)) for r in self.given) + " => " + \
               " and ".join(show(put(r, swap)) for r in self.then)


def put(t, env):
    """t with terms in place of variables."""
    if t[0] == "v":
        return env.get(t[1], t)
    if t[0] == "n":
        return t
    if t[0] == "f":
        return ("f", t[1], tuple(put(a, env) for a in t[2]))
    return (t[0], put(t[1], env), put(t[2], env))


def read_statement(r):
    name, params = r.name(), r.names()
    r.take(":")
    then, given = r.relations(), []
    if r.skip("=>"):
        given, then = then, r.relations()
    return Statement(name, params, given, then)


def read_steps(r):
    r.take("{")
    r.depth += 1
    if r.depth > 40:
        r.fail("blocks nested too deeply")
    steps = []
    while not r.skip("}"):
        line = r.line
        kind = r.take("use", "unfold", "have", "case", "mul", "same", "euclid", "quot", "eval")
        if kind == "use":
            name = "IH" if r.skip("IH") else r.name()
            step = (name, r.terms())
        elif kind in ("unfold", "eval"):
            t = r.term()
            if t[0] != "f":
                r.fail(f"{kind} needs a function with its arguments, such as f(k, 1)")
            step = (t,)
        elif kind == "have":
            step = (r.relation(), read_steps(r) if r.token == "{" else [])
        elif kind == "case":
            rel = r.relation()
            if rel[0] == "=":
                r.fail("case needs <= < >= or >")
            yes = read_steps(r)
            r.take("else")
            step = (rel, yes, read_steps(r))
        elif kind == "mul":
            rel = r.relation()
            r.take("by")
            other = r.term()
            step = (rel, (r.take(), other, r.term()) if r.token in RELATIONS else other)
        elif kind == "same":
            step = (r.relation(),)
        else:
            a = r.term()
            r.take(",")
            b = r.term()
            if kind == "quot":
                r.take("=")
                step = (a, b, r.term())
            else:
                step = (a, b)
        steps.append((line, kind) + step)
    r.depth -= 1
    return steps


OPPOSITE = {"<=": ">", "<": ">=", ">=": "<", ">": "<="}


class Proof:
    """Checks one lemma. "lemmas" are the statements that may be used."""

    def __init__(self, functions, lemmas, statement, measure, work, first_line):
        self.functions, self.lemmas, self.statement = functions, lemmas, statement
        self.measure, self.work, self.first_line = measure, work, first_line

    def check(self, steps):
        facts = Facts(self.work)
        for rel in self.statement.given:
            facts.assume(rel)
        self.block(steps, facts, self.statement.then, set(self.statement.params), self.first_line)

    def terms(self, step, known):
        """Every term in a step must be about known variables and functions."""
        def walk(x):
            if isinstance(x, tuple) and x and x[0] in ("n", "v", "f", "+", "-", "*", "div", "mod"):
                if variables(x) - known:
                    raise Refused(f"line {step[0]}: unknown variable {min(variables(x) - known)}")
                known_functions(x, self.functions, {}, step[0])
            elif isinstance(x, tuple):
                for y in x:
                    walk(y)
        for x in step[2:]:
            if not isinstance(x, list):
                walk(x)

    def need(self, facts, rel, line, why):
        if not facts.proves(rel):
            known = "\n".join("  " + show(s) for s in facts.said[-40:]) or "  (none)"
            op, a, b = rel
            rest = facts.reduce(add(poly(a, self.work), poly(b, self.work), -1))
            raise Refused(f"line {line}: {why}: {show(rel)}\n"
                          f"It does not follow by linear arithmetic from the facts known here:\n{known}\n"
                          f"With the known equations put in, this is still missing: "
                          f"{poly_text(whole(rest))[:1500]} {op} 0")

    def block(self, steps, facts, goals, known, line):
        for step in steps:
            line, kind = step[:2]
            self.terms(step, known)
            if kind == "case":
                if step is not steps[-1]:
                    raise Refused(f"line {line}: case must be the last step of its block: each branch "
                                  "finishes the goal. To go on afterwards, put it inside: have ... { }")
                rel, yes, no = step[2:]
                for branch, r in ((yes, rel), (no, (OPPOSITE[rel[0]],) + rel[1:])):
                    inner = facts.copy()
                    inner.assume(r)
                    self.block(branch, inner, goals, known, line)
                return
            getattr(self, "do_" + kind)(facts, *((line, known) + step[2:]))
        for rel in goals:
            self.need(facts, rel, line, "the block that ends here does not show")

    def do_use(self, facts, line, known, name, args):
        s = self.statement if name == "IH" else self.lemmas.get(name)
        if s is None:
            raise Refused(f"line {line}: there is no lemma {name} to use here")
        if len(args) != len(s.params):
            raise Refused(f"line {line}: {name} takes {len(s.params)} arguments, not {len(args)}")
        env = dict(zip(s.params, args))
        if name == "IH":
            if self.measure is None:
                raise Refused(f"line {line}: IH needs a lemma that starts with: induct TERM {{")
            smaller = put(self.measure, env)
            self.need(facts, (">=", smaller, ("n", 0)), line, "IH needs a measure that is not negative")
            self.need(facts, ("<", smaller, self.measure), line, "IH needs a smaller measure")
        for rel in s.given:
            self.need(facts, put(rel, env), line, f"{name} may be used only when")
        for rel in s.then:
            facts.assume(put(rel, env))

    def do_unfold(self, facts, line, known, t):
        f = self.functions[t[1]]
        env = dict(zip(f.params, t[2]))
        body = f.body
        if f.test is not None:
            test = put(f.test, env)
            if facts.proves(("<=", test, ("n", 0))):
                body = f.base
            elif not facts.proves((">", test, ("n", 0))):
                raise Refused(f"line {line}: cannot unfold {show(t)[:300]}: it is not known whether "
                              f"{show(test)[:300]} <= 0. Split on that first: case ... {{ }} else {{ }}")
        facts.assume(("=", t, put(body, env)))

    def do_eval(self, facts, line, known, t):
        args = [poly(a, self.work) for a in t[2]]
        if any(a.keys() - {()} for a in args):
            raise Refused(f"line {line}: eval needs plain numbers as arguments")
        limit = min(100_000, self.work.left)
        e = Evaluator(self.functions, limit)
        value = e.call(t[1], tuple(a.get((), 0) for a in args))
        self.work.spend(100 + limit - e.work.left)
        facts.assume(("=", t, ("n", value)))

    def do_have(self, facts, line, known, rel, steps):
        self.block(steps, facts.copy(), [rel], known, line)
        facts.assume(rel)

    def do_mul(self, facts, line, known, rel, other):
        self.need(facts, rel, line, "mul needs")
        op, a, b = rel
        if other[0] not in RELATIONS:
            if op != "=":
                raise Refused(f"line {line}: to multiply an inequality write: mul A <= B by 0 <= C")
            facts.assume(("=", ("*", a, other), ("*", b, other)))
            return
        if op == "=" or other[0] == "=":
            raise Refused(f"line {line}: to multiply an equation write: mul A = B by TERM")
        self.need(facts, other, line, "mul needs")
        gaps = []
        for o, x, y in (rel, other):
            gap = ("-", y, x) if o in ("<=", "<") else ("-", x, y)
            gaps.append(("-", gap, ("n", 1)) if o in ("<", ">") else gap)
        facts.assume((">=", ("*", *gaps), ("n", 0)))

    def do_same(self, facts, line, known, rel):
        op, a, b = rel
        if op != "=" or a[0] != b[0] or a[0] in ("n", "v") or a[0] == "f" and a[1] != b[1]:
            raise Refused(f"line {line}: same needs one function on both sides: same f(a) = f(b)")
        for x, y in zip(a[2], b[2]) if a[0] == "f" else zip(a[1:], b[1:]):
            self.need(facts, ("=", x, y), line, "same needs")
        facts.assume(rel)

    def do_euclid(self, facts, line, known, a, b):
        q, m, zero = ("div", a, b), ("mod", a, b), ("n", 0)
        if facts.proves((">", b, zero)):
            facts.assume((">=", m, zero))
            facts.assume(("<", m, b))
        elif facts.proves(("<", b, zero)):
            facts.assume(("<=", m, zero))
            facts.assume((">", m, b))
        elif facts.proves(("=", b, zero)):
            facts.assume(("=", q, zero))
        else:
            raise Refused(f"line {line}: euclid needs to know whether {show(b)} is above, below or 0")
        facts.assume(("=", a, ("+", ("*", b, q), m)))

    def do_quot(self, facts, line, known, a, b, q):
        self.need(facts, (">", b, ("n", 0)), line, "quot needs")
        self.need(facts, ("<=", ("*", b, q), a), line, "quot needs")
        self.need(facts, ("<", a, ("+", ("*", b, q), b)), line, "quot needs")
        facts.assume(("=", ("div", a, b), q))
        facts.assume(("=", ("mod", a, b), ("-", a, ("*", b, q))))
