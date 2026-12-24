"""Finds the mistakes that turn a right computation into a given wrong output.

A routine is written once, against a Run. Wherever real implementations go wrong it calls pick(),
naming the right way and the wrong ways. A search re-runs it with one, then more of those choices
changed, until it gives the output the agent got. Outputs are hashes, points and scalars, so apart
from one-byte outputs a match is no coincidence.
"""

import time
from collections import namedtuple

from .curve import IDENTITY, G, H, L, add, decode, encode, mul, neg

Mistake = namedtuple("Mistake", "where id note")
Routine = namedtuple("Routine", "function cases gives formula output kind")
Value = namedtuple("Value", "data kind")

_MAX_DEPTH = 3
_REVERSED = "The output is right but its 32 bytes are reversed. Monero writes scalars and points"\
    " little-endian; print the bytes in memory order."


class _Reached(Exception):
    pass


class Run:
    """One execution of a routine, right except for the given {site: mistake id}."""

    def __init__(self, changes=(), stop=None):
        self.changes, self.stop = dict(changes), stop
        self.sites, self.values = {}, {}

    def pick(self, site, right, *wrong):
        """The result of right(), or of the wrong way chosen for this site: (id, note, function)."""
        self.sites[site] = [Mistake(site, name, note) for name, note, _ in wrong]
        chosen = self.changes.get(site)
        for name, _, function in wrong:
            if name == chosen:
                return function()
        return right()

    def note(self, name, data, kind="bytes"):
        """Records an intermediate value, which an agent can submit as a checkpoint."""
        self.values[name] = Value(data, kind)
        if name == self.stop:
            raise _Reached
        return data


def execute(routine, case, changes=(), stop=None):
    """The finished Run, or None if the mistakes make the computation impossible."""
    run = Run(changes, stop)
    try:
        output = routine.function(run, **case)
        if routine.kind in ("point", "scalar"):
            output = run.pick("output bytes", lambda: output,
                              ("reversed", _REVERSED, lambda: output[::-1]))
        run.note("output", output, routine.kind)
    except _Reached:
        pass
    except (ValueError, OverflowError):
        return None
    return run


def diagnose(routine, cases, observed, budget):
    """observed maps "output" and checkpoint names to one value per case, None where not given."""
    right = [execute(routine, case) for case in cases]
    unknown = [name for name in observed if any(name not in run.values for run in right)]
    if unknown:
        raise ValueError(f"no such checkpoint in every case: {', '.join(unknown)}; "
                         f"there are: {', '.join(right[0].values)}")
    verdicts = {name: [None if value is None else value == run.values[name].data
                       for value, run in zip(values, right)]
                for name, values in observed.items()}
    wrong = [name for name in right[0].values if False in verdicts.get(name, ())]
    if not wrong:
        return {"verdict": "correct", "right": verdicts}
    # Every given value up to the first wrong one must be reproduced; what follows it is downstream.
    target = wrong[0]
    order = list(right[0].values)
    names = [name for name in order[:order.index(target) + 1] if name in observed]
    first = verdicts[target].index(False)
    sequence = [first] + [i for i in range(len(cases)) if i != first]

    def explains(changes):
        """Whether the changes give all that was observed, and the run of the first wrong case."""
        start = None
        for i in sequence:
            run = execute(routine, cases[i], changes, target)
            start = start or run
            if run is None or any(observed[n][i] is not None and
                                  (n not in run.values or run.values[n].data != observed[n][i])
                                  for n in names):
                return False, start
        return True, start

    # A decision may arise in some cases only, and the first wrong case need not be one of them.
    everywhere = {site: wrongs for run in right for site, wrongs in run.sites.items()}
    found, searched = _search(explains, everywhere, budget)
    result = {"verdict": "explained" if found else "unexplained", "first_wrong": target,
              "right": verdicts, "searched": searched}
    if found:
        result["explanations"] = [[m._asdict() for m in mistakes] for mistakes in found]
        if target != "output":
            result["explains_the_final_output"] = [
                all((run := execute(routine, case, [m[:2] for m in mistakes])) is not None
                    and value in (None, run.values["output"].data)
                    for case, value in zip(cases, observed["output"])) for mistakes in found]
    else:
        result["clues"] = _clues(observed[target][first], target, first, cases[first], right)
    return result


def _search(explains, everywhere, budget):
    deadline = time.monotonic() + budget
    searched, seen = {}, set()
    level = [((), everywhere)]
    for depth in range(1, _MAX_DEPTH + 1):
        candidates = []
        for mistakes, sites in level:
            taken = {m.where for m in mistakes}
            for site, wrongs in sites.items():
                for mistake in wrongs if site not in taken else ():
                    key = frozenset(m[:2] for m in mistakes + (mistake,))
                    if key not in seen:
                        seen.add(key)
                        candidates.append(mistakes + (mistake,))
        found, level, done = [], [], 0
        for mistakes in candidates:
            if depth > 1 and time.monotonic() > deadline:
                break
            matches, run = explains([m[:2] for m in mistakes])
            done += 1
            if matches:
                found.append(mistakes)
                # A second explanation of the same size is worth a short look, not the full budget.
                deadline = min(deadline, time.monotonic() + budget / 5)
            elif run is not None:
                level.append((mistakes, everywhere | run.sites))
        searched[f"{depth} at once"] = f"{done} of {len(candidates)}"
        if found or done < len(candidates):
            return found, searched
    return [], searched


def _clues(value, target, index, case, right):
    """Facts about a wrong value that no known mistake explains."""
    if isinstance(value, str):
        return []
    expected, kind = right[index].values[target]
    clues = []
    if len(value) != len(expected):
        clues.append(f"{len(value)} bytes long; {len(expected)} are right")
    for name, known in list(right[index].values.items()) + list(case.items()):
        known = known.data if isinstance(known, Value) else known
        if name != target and known == value:
            clues.append(f"equal to the right value of '{name}'")
    if len(value) == len(expected) > 32:
        words = [n for n in range(0, len(value), 32) if value[n:n + 32] == expected[n:n + 32]]
        clues.append(f"right 32-byte parts start at byte: {words or 'none'}")
    for i, run in enumerate(right):
        if i != index and run.values[target].data == value:
            clues.append(f"the right value for case {i + 1}, not for case {index + 1}")
    if len(value) == 32 == len(expected) and kind == "scalar":
        clues += _scalar_clues(int.from_bytes(value, "little"), int.from_bytes(expected, "little"))
    if len(value) == 32 == len(expected) and kind == "point":
        clues += _point_clues(value, decode(expected), case, right[index].values)
    return clues


_FACTORS = [2, 4, 8, 16, 64] + [pow(n, -1, L) for n in (2, 4, 8, 64)]
_FACTOR_NAMES = ["2", "4", "8", "16", "64", "1/2", "1/4", "1/8", "1/64"]


def _scalar_clues(value, expected):
    clues = [] if value < L else ["not reduced: it is l or more"]
    if value % L == expected:
        clues.append("congruent to the right scalar modulo l")
    if (value + expected) % L == 0:
        clues.append("the negative of the right scalar")
    for factor, name in zip(_FACTORS, _FACTOR_NAMES):
        if value % L == expected * factor % L:
            clues.append(f"{name} times the right scalar")
    return clues


def _point_clues(value, expected, case, values):
    try:
        point = decode(value)
    except ValueError:
        return ["not a valid point: a hash, a scalar, or bytes in the wrong order"]
    clues = [] if mul(L, point) == IDENTITY else ["a point outside the prime-order subgroup: a"
                                                   " factor 8 is missing after decoding or hashing"]
    if point == neg(expected):
        clues.append("the negative of the right point: a sign bit or a subtraction is wrong")
    for factor, name in zip(_FACTORS, _FACTOR_NAMES):
        if point == mul(factor, expected):
            clues.append(f"{name} times the right point")
    known = {"G": G, "H": H}
    for name, data in list(case.items()) + [(n, v.data) for n, v in values.items()]:
        if isinstance(data, bytes) and len(data) == 32 and data != encode(expected):
            try:
                known[name] = decode(data)
            except ValueError:
                continue
    difference = add(point, neg(expected))
    for name, other in known.items():
        for factor in (1, 8):
            for sign, multiple in (("plus", mul(factor, other)), ("minus", neg(mul(factor, other)))):
                if difference == multiple:
                    clues.append(f"the right point {sign} {factor} times '{name}'")
    return clues
