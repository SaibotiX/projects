"""Texts that agents send: definitions, lemmas and an answer, checked against what is known so far."""

import hashlib
import re

from .kernel import (Evaluator, Function, Proof, Reader, Refused, Statement, TooLong, Work, define,
                     known_functions, read_functions, read_statement, read_steps, show, variables)

N = ("v", "n")
MAX_LEMMAS = 60


class Library:
    """All functions and proved statements that a text may use, by full name."""

    def __init__(self):
        self.functions, self.lemmas = {}, {}

    def copy(self):
        c = Library()
        c.functions, c.lemmas = dict(self.functions), dict(self.lemmas)
        return c


class Checked:
    """A text that passed. "opens" are the statements it uses but does not prove."""

    def __init__(self):
        self.functions, self.lemmas, self.opens = [], [], []
        self.waiting = []       # lemmas that rest on an open one: not proved until that is
        self.answer = None      # "proof", "counterexample" or None
        self.at = None          # where the two recipes differ
        self.uses = set()       # full names of everything used from the library

    def publish(self, library, prefix, problem):
        """Adds what was proved to the library, under names that start with prefix."""
        local = {f.name: f"{prefix}.{f.name}" for f in self.functions}
        for f in self.functions:
            library.functions[local[f.name]] = Function(
                local[f.name], f.params, *(t and rename(t, local) for t in (f.test, f.base, f.body)),
                {local[g] for g in f.group})
        for s in self.lemmas:
            full = f"{prefix}.{s.name}"
            library.lemmas[full] = Statement(full, s.params, [rename(r, local) for r in s.given],
                                             [rename(r, local) for r in s.then])
        if self.answer == "proof" and not self.opens:
            library.lemmas[prefix + ".goal"] = Statement(prefix + ".goal", *goal(problem)[1:])


def goal(problem):
    return ("goal", ["n"], [(">=", N, ("n", 0))],
            [("=", ("f", problem + ".short", (N,)), ("f", problem + ".fast", (N,)))])


def rename(t, names):
    if t[0] == "f":
        return ("f", names.get(t[1], t[1]), tuple(rename(a, names) for a in t[2]))
    if t[0] in ("n", "v"):
        return t
    return (t[0], rename(t[1], names), rename(t[2], names))


def rename_steps(x, names):
    if isinstance(x, list):
        return [rename_steps(y, names) for y in x]
    if isinstance(x, tuple) and x:
        if x[0] == "f" and len(x) == 3 and isinstance(x[2], tuple):
            return rename(x, names)
        if x[0] in ("n", "v"):
            return x
        return tuple(rename_steps(y, names) for y in x)
    return x


def finishes(text):
    """The id of the unfinished note that a text completes, or None."""
    m = re.match(r"(?:\s|#[^\n]*\n)*finish\s+(n\d+)\b", text)
    return m and m.group(1)


def read(text):
    """The items of a text, in order: (kind, line, ...)."""
    r = Reader(text)
    items = []
    if r.skip("finish"):
        items.append(("finish", r.line, r.name()))
    while r.token:
        line = r.line
        kind = r.take("def", "lemma", "open", "goal", "counterexample")
        if kind == "def":
            items.append((kind, line, read_functions(r)))
        elif kind == "counterexample":
            items.append((kind, line, r.number()))
        else:
            statement = Statement("goal", [], [], []) if kind == "goal" else read_statement(r)
            measure = r.term() if kind != "open" and r.skip("induct") else None
            items.append((kind, line, statement, measure, read_steps(r) if kind != "open" else None))
    return items


def merge(text, texts):
    """The items of a text; if it begins with "finish nX", those of that note with the text's own
    put in where the note's first open lemma stood. "texts" maps note ids to texts."""
    items = read(text)
    if not items or items[0][0] != "finish":
        return items
    line, note = items[0][1:]
    if note not in texts:
        raise Refused(f"line {line}: there is no note {note} for this problem")
    below, mine = merge(texts[note], texts), items[1:]
    named = {i[2].name: i[2] for i in mine if i[0] in ("lemma", "open")}
    out, placed = [], False
    for i in below:
        if i[0] == "open":
            if not placed:
                out += mine
                placed = True
            if i[2].name not in named:
                out.append(i)
            elif named[i[2].name].key() != i[2].key():
                raise Refused(f"{note} leaves this open, and yours differs: {i[2].show()}")
        else:
            out.append(i)
    if not placed:
        raise Refused(f"{note} has nothing open to finish")
    return out


def check(text, problem, library, texts=None):
    """Checks a text for a problem ("A24500"). Raises Refused, or returns what it proves."""
    try:
        return check_items(text, problem, library, texts)
    except RecursionError:
        raise TooLong("a term is too long or nested too deeply") from None


def check_items(text, problem, library, texts):
    work, out = Work(), Checked()
    lib = library.copy()
    alias = {"short": problem + ".short", "fast": problem + ".fast"}
    items = merge(text, texts or {})
    wrong = []
    if not items:
        raise Refused("the text is empty")
    if sum(i[0] in ("lemma", "open") for i in items) > MAX_LEMMAS:
        raise Refused(f"more than {MAX_LEMMAS} lemmas")
    for item in items:
        kind, line = item[:2]
        if out.answer:
            raise Refused(f"line {line}: nothing may follow the goal")
        if kind == "def":
            raw = [d[:3] + tuple(t and rename(t, alias) for t in d[3:]) for d in item[2]]
            for d in raw:
                if "." in d[1] or d[1] in alias:
                    raise Refused(f"line {line}: {d[1]} cannot be used as a new name")
            define(raw, lib.functions)
            out.functions += [lib.functions[d[1]] for d in raw]
            out.uses |= {w for w in names_in(raw) if "." in w}
        elif kind == "counterexample":
            n = item[2]
            try:
                e = Evaluator(lib.functions, 3_000_000)
                a, b = (e.call(alias[s], (n,)) for s in ("short", "fast"))
            except TooLong:
                raise Refused(f"line {line}: the recipes cannot be computed at {n} within the limit")
            if a == b:
                raise Refused(f"line {line}: at {n} both recipes give the same number")
            out.answer, out.at = "counterexample", n
        elif kind == "finish":
            raise Refused(f"line {line}: finish must come first")
        else:
            statement, measure, steps = item[2:]
            if kind == "goal":
                statement = Statement(*goal(problem))
            else:
                if "." in statement.name or statement.name in lib.lemmas or statement.name == "goal":
                    raise Refused(f"line {line}: the name {statement.name} is taken or not allowed")
                statement.given = [rename(r, alias) for r in statement.given]
                statement.then = [rename(r, alias) for r in statement.then]
            for rel in statement.given + statement.then + ([measure] if measure else []):
                measure = measure and rename(measure, alias)
                if variables(rel) - set(statement.params):
                    raise Refused(f"line {line}: unknown variable {min(variables(rel) - set(statement.params))}")
                known_functions(rename(rel, alias), lib.functions, {}, line)
            try_numbers(statement, lib.functions, line)
            if kind == "open":
                out.opens.append(statement)
            else:
                steps = rename_steps(steps, alias)
                try:
                    Proof(lib.functions, lib.lemmas, statement, measure, work, line).check(steps)
                except TooLong:
                    raise
                except Refused as e:
                    # Go on as if it were proved, to name mistakes further down in one go.
                    wrong.append(f"{statement.name}: {e}")
                words = names_in((statement.given, statement.then, steps))
                out.uses |= {w for w in words if "." in w}
            if kind == "goal":
                out.answer = "proof"
            else:
                lib.lemmas[statement.name] = statement
            if kind == "lemma":
                unproved = {s.name for s in out.opens + out.waiting}
                (out.waiting if words & unproved else out.lemmas).append(statement)
    if wrong:
        raise Refused("\n\n".join(wrong[:4]))
    return out


def names_in(x):
    if isinstance(x, (list, tuple)):
        return set().union(*map(names_in, x))
    return {x} if isinstance(x, str) else set()


def try_numbers(statement, functions, line, tries=300, wanted=40):
    """Refuses a statement that is false for some small numbers. The proof alone decides what is
    true; this names a mistake early, and stands guard should the checker itself ever be wrong."""
    seed = int.from_bytes(hashlib.sha256(statement.show().encode()).digest()[:8])
    budget = 60_000
    for i in range(tries):
        env = {}
        for p in statement.params:
            seed = (seed * 6364136223846793005 + 1442695040888963407) % 2**64
            env[p] = (seed >> 33) % (4 + i // 12) - (i % 4 == 3) * 3
        e = Evaluator(functions, 4_000)
        try:
            if not all(e.holds(r, env) for r in statement.given):
                continue
            for r in statement.then:
                if not e.holds(r, env):
                    at = ", ".join(f"{k} = {v}" for k, v in env.items())
                    raise Refused(f"line {line}: {statement.name} is false for {at}: {show(r)} says "
                                  f"{str(e.value(r[1], env))[:80]} {r[0]} {str(e.value(r[2], env))[:80]}")
        except TooLong:
            pass
        budget -= 4_000 - max(e.work.left, 0)
        wanted -= 1
        if budget < 0 or not wanted:
            return
