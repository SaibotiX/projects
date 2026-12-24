"""The plain machine: closes the sums of a statement without understanding a word of it.

It walks down the amounts with a stack. A line that equals the sum of the lines just above it (with
any signs, on an income statement) takes their place. What this solves is given away on the first
day and is not work for miners.
"""

import re
from collections import Counter

from missingyears.accounts import (NET, SAYS_UNIT, SHARE, UNITS, Refused, allowed, can_head, judge, tied,
                                   years_on)
from missingyears.reading import entries, is_amount_line, label_of, words
from missingyears.statements import is_title


def columns_of(rows):
    n = Counter(min(len(e), 6) for _, e in rows)
    return max((c, k) for k, c in n.items())[1]


def table(lines):
    """[(line, values)] with the entries put into columns by their right edges."""
    rows = [(i, entries(l)) for i, l in enumerate(lines) if is_amount_line(l)]
    if not rows:
        return 0, []
    k = columns_of(rows)
    full = [e[-k:] for _, e in rows if len(e) >= k]
    edges = [sorted(r[c].end for r in full)[len(full) // 2] for c in range(k)]
    out = []
    for i, e in rows:
        if len(e) >= k:
            v = e[-k:]
            out.append((i, tuple(x.value for x in v), max(x.places for x in v)))
        else:
            v = [0] * k
            for x in e:
                v[min(range(k), key=lambda c: abs(edges[c] - x.end))] = x.value
            out.append((i, tuple(v), max(x.places for x in e)))
    return k, out


def near(a, b, n):
    return all(abs(x - y) <= 1 + n // 6 for x, y in zip(a, b))


def add(rows, signs=None):
    signs = signs or [1] * len(rows)
    return tuple(sum(s * v for s, v in zip(signs, c)) for c in zip(*rows))


def step(stack, value, signed):
    """The entries on top of the stack that make up this value: [(line, sign)], or None."""
    n = len(stack)
    if not any(value):
        return None
    for m in range(2, n + 1):
        if near(add([s[1] for s in stack[-m:]]), value, m):
            return [(s[0], 1) for s in stack[-m:]]
    if signed and n > 1:
        sums = [(stack[-1][1], ((stack[-1][0], 1),)), (tuple(-x for x in stack[-1][1]), ((stack[-1][0], -1),))]
        for line, row in reversed(stack[max(0, n - 11):-1]):
            grown = []
            for total, parts in sums:
                for sign in (1, -1):
                    new = tuple(t + sign * v for t, v in zip(total, row))
                    grown.append((new, ((line, sign),) + parts))
                    if near(new, value, 0):
                        return list(grown[-1][1])
            sums = grown
    if n and near(stack[-1][1], value, 0):
        return [(stack[-1][0], 1)]
    return None


def less(stack, value, lines):
    """Like step, with every line that says "less" taken away, or the last line from the one before."""
    if len(stack) > 1 and any(value) and any(stack[-1][1]) and near(add([v for _, v in stack[-2:]], (1, -1)), value, 0):
        return [(stack[-2][0], 1), (stack[-1][0], -1)]
    for m in range(2, len(stack) + 1):
        signs = [-1 if re.match(r"\W*less\b", label_of(lines, i + 1), re.I) else 1 for i, _ in stack[-m:]]
        if -1 in signs and near(add([v for _, v in stack[-m:]], signs), value, m):
            return list(zip((i for i, _ in stack[-m:]), signs))
    return None


def solve(kind, lines, heading=1):
    """{"columns": k, "sums": {line: [(line, sign)]}, "last": line}, "last" being None if the sums do
    not close to the end; None if there are no amounts."""
    k, rows = table(lines)
    rows = [r for r in rows if r[0] + 1 > heading]
    if not rows:
        return None
    stack, sums, done = [], {}, None
    usual = Counter(p for _, _, p in rows).most_common(1)[0][0]
    for i, v, places in rows:
        w = words(lines[i])
        if kind == "income" and (places > usual or SHARE.search(w) and not NET.search(w)):
            continue
        parts = step(stack, v, kind == "income") or less(stack, v, lines)
        if parts:
            del stack[-len(parts):]
            sums[i] = parts
        stack.append((i, v))
        if parts and len(stack) == 2 and kind == "balance" and near(stack[0][1], stack[1][1], 0) and i > rows[len(rows) // 2][0]:
            done = i
            break
        if parts and len(stack) == 1 and kind in ("income", "cash") and len(sums) >= 2:
            if kind == "income" and NET.search(label := label_of(lines, i + 1)) and \
                    not re.search(r"\bbefore\b", label, re.I):
                done = i
                break
            if kind == "cash" and re.search(r"\bend\b|ending", " ".join(words(l) for l in lines[max(0, i - 1):i + 1]), re.I):
                done = i
    if kind == "note" and sums:
        used = {n for t, parts in sums.items() for n in [t] + [p for p, _ in parts]}
        plain = [i for i, v, p in rows if any(v) and not SHARE.search(words(lines[i]))]
        done = max(used) if used >= set(plain) else None
    return {"columns": k, "sums": sums, "last": done}


def unit_line(lines):
    for i, s in enumerate(lines, 1):
        if SAYS_UNIT.search(s) and not is_amount_line(s):
            unit = "millions" if re.search("million", s, re.I) else "thousands"
            if UNITS[unit][1].search(s):
                return f"unit {unit} @{i}"
    return "unit dollars"


def columns_line(lines, k, first):
    """The nearest line above line "first" on which k years in falling or rising order are printed,
    or the k nearest lines with one year each."""
    barred, single = "|" in lines[first - 1], []
    for i in range(first - 1, 0, -1):
        if not can_head(lines[i - 1], barred, k) or is_amount_line(lines[i - 1]):
            continue
        printed = [y for y, _ in years_on(lines[i - 1])]
        years = printed[-k:]
        if len(years) == k and all(abs(a - b) == 1 for a, b in zip(years, years[1:])):
            return "columns " + " ".join(f"{y}@{i}" for y in years)
        if len(printed) == 1:
            single.insert(0, (i, printed[0]))
            if len(single) == k and all(abs(a - b) == 1 for (_, a), (_, b) in zip(single, single[1:])):
                return "columns " + " ".join(f"{y}@{j}" for j, y in single)
    return None


def across(piece):
    """How many lines have a last amount that is the sum of the two or more before it."""
    found = [[e.value for e in entries(s)] for s in piece["lines"] if is_amount_line(s)]
    return sum(len(v) > 2 and v[-1] != 0 and sum(map(bool, v[:-1])) > 1 and abs(sum(v[:-1]) - v[-1]) <= allowed(len(v))
               for v in found), len(found)


def closes(piece):
    """(how many real sums the machine closes, which part of the lines with amounts they use)"""
    found = solve(piece["kind"], piece["lines"], piece["heading"])
    if not found:
        return 0, 0.0
    _, rows = table(piece["lines"])
    amount = {i: v for i, v, _ in rows if i + 1 > piece["heading"] and not SHARE.search(words(piece["lines"][i]))}
    real = {t: q for t, q in found["sums"].items() if len(q) > 1 and all(any(amount.get(p, ())) for p, _ in q[:2])}
    used = {n for t, q in real.items() for n in [t] + [p for p, _ in q]}
    return len(real), len(used & amount.keys()) / max(1, len(amount)) if len(used) >= 4 else 0.0


def title_line(lines, below):
    """The nearest line above that reads like a title."""
    for i in range(below - 1, 0, -1):
        w = words(lines[i - 1])
        if len(w) >= 6 and is_title(w) and not is_amount_line(lines[i - 1]) and not SAYS_UNIT.search(w) and \
                not re.search(r"(19|20)\d\d|ended|december|june", w, re.I):
            return i
    return None


def reading(piece, main=()):
    """A whole reading that the judge accepts, or None. "main" are (piece, accounts) of the main
    statements of the same report, to which the totals of a note are tied."""
    kind, lines = piece["kind"], piece["lines"]
    found = solve(kind, lines, piece["heading"])
    if not found or found["last"] is None:
        return None
    k, sums, last = found["columns"], found["sums"], found["last"]
    head = columns_line(lines, k, min(n for t, q in sums.items() for n in [t] + [p for p, _ in q]) + 1)
    if not head:
        return None
    out = [unit_line(lines), head]
    if kind == "note" and out[0] == "unit dollars":
        out[0] = "unit unsaid"
    _, rows = table(lines)
    used = {i for t, parts in sums.items() for i in [t] + [p for p, _ in parts]}
    for i, v, _ in rows:
        e = entries(lines[i])
        if i in used and len(e) < k:
            order = []
            for value in v:
                order.append(next((j for j, x in enumerate(e, 1) if x.value == value and j not in order), None))
            if [o for o in order if o] != list(range(1, len(e) + 1)):
                return None
            out.append(f"take {i + 1} = " + " ".join(str(o or "-") for o in order))
    for t, parts in sums.items():
        out.append(f"{t + 1} = " + " ".join(("- " if s < 0 else "+ ") + str(p + 1) for p, s in parts).removeprefix("+ "))
    if kind == "balance":
        parts_of = {p for q in sums.values() for p, _ in q}
        tops = [t for t in sorted(sums) if t != last and same_values(rows, t, last) and t not in parts_of]
        if not tops:
            return None
        out.append(f"balance {tops[0] + 1} = {last + 1}")
    elif kind == "note":
        out.append(f"title {title_line(lines, int(head.split('@')[1].split()[0])) or '-'}")
    else:
        out.append(f"{'net' if kind == 'income' else 'end'} {last + 1}")
    first = min(used)
    for i, v, places in rows:
        if i not in used:
            why = ("outside" if i + 1 < piece["heading"] or i > last or kind == "note" and i < first else
                   "share" if places or SHARE.search(words(lines[i])) else "other")
            out.append(f"skip {i + 1} {why}")
    text = "\n".join(out)
    try:
        accounts = judge(piece, text)
        if kind == "note":
            text = "\n".join([text] + ties(accounts, main))
            judge(piece, text.replace("= #", "= p"))      # make_shelf.py gives the numbers
    except Refused:
        return None
    return text


def ties(accounts, main):
    """Totals of a note that stand in a main statement of the same report, for all common years."""
    out, taken = [], set()
    for r in accounts.rows:
        if not r.parts or len(out) == 3:
            continue
        for number, a in main:
            hit = next((m for m in a.rows if (number, m.line) not in taken and tied(accounts, r, a, m) >= 1
                        and max(abs(v or 0) for v in r.values) >= 1000), None)
            if hit:
                out.append(f"tie {r.line} = {number} {hit.line}")
                taken.add((number, hit.line))
                break
    return out


def same_values(rows, a, b):
    v = {i: x for i, x, _ in rows}
    return v[a] == v[b]
