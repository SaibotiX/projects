"""Two languages for one thing: the ABNF of Internet standards (RFC 5234, 7405) and the regular
expressions that miners write. Both are read into the same tree, which automata.py works on.

A tree is a tuple:
    ("chars", ((lo, hi), ...))   one character from these code point ranges, sorted and disjoint
    ("empty",)                   the empty text
    ("cat", (t, ...)) / ("alt", (t, ...))
    ("rep", t, least, most)      most is None for no upper bound
    ("ref", name)                a pattern of the library, only in miners' patterns
"""

import re

MAX_COUNT = 1000          # largest number in {m,n} or in an ABNF repetition
MAX_PATTERN = 20_000      # characters of a pattern as written
TOP = 0x10FFFF


class Refused(Exception):
    """The text cannot be used. The message says where and why."""


# ---------------------------------------------------------------- character ranges

def ranges(pairs):
    """Sorted, disjoint, merged ranges."""
    out = []
    for lo, hi in sorted(pairs):
        if out and lo <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return tuple(out)


def complement(rs):
    out, at = [], 0
    for lo, hi in rs:
        if lo > at:
            out.append((at, lo - 1))
        at = hi + 1
    if at <= TOP:
        out.append((at, TOP))
    return tuple(out)


def overlaps(a, b):
    return any(lo <= h and l <= hi for lo, hi in a for l, h in b)


def letter_cases(c):
    """The ranges an ABNF quoted character stands for: both cases of an ASCII letter."""
    if "a" <= c.lower() <= "z" and c.isascii():
        return ranges([(ord(c.lower()), ord(c.lower())), (ord(c.upper()), ord(c.upper()))])
    return ((ord(c), ord(c)),)


def cat(parts):
    parts = tuple(p for p in parts if p != ("empty",))
    return parts[0] if len(parts) == 1 else ("cat", parts) if parts else ("empty",)


def alt(parts):
    parts = tuple(parts)
    return parts[0] if len(parts) == 1 else ("alt", parts)


# ---------------------------------------------------------------- ABNF

CORE = {
    "alpha": "%x41-5A / %x61-7A", "bit": '"0" / "1"', "char": "%x01-7F", "cr": "%x0D",
    "crlf": "CR LF", "ctl": "%x00-1F / %x7F", "digit": "%x30-39", "dquote": "%x22",
    "hexdig": 'DIGIT / "A" / "B" / "C" / "D" / "E" / "F"', "htab": "%x09", "lf": "%x0A",
    "lwsp": "*(WSP / CRLF WSP)", "octet": "%x00-FF", "sp": "%x20", "vchar": "%x21-7E",
    "wsp": "SP / HTAB",
}

ABNF_TOKEN = re.compile(r"""
    (?P<space>[ \t\r\n]+|;[^\n]*)
  | (?P<name>[A-Za-z][A-Za-z0-9-]*)
  | (?P<rep>\d*\*\d*|\d+)
  | (?P<str>(?:%[si])?"[^"\n]*")
  | (?P<num>%[xX][0-9A-Fa-f]+(?:(?:\.[0-9A-Fa-f]+)+|-[0-9A-Fa-f]+)?
           |%[dD]\d+(?:(?:\.\d+)+|-\d+)?
           |%[bB][01]+(?:(?:\.[01]+)+|-[01]+)?)
  | (?P<prose><[^>\n]*>)
  | (?P<op>[/()\[\]])
""", re.X)


def abnf_tokens(text):
    out, pos = [], 0
    while pos < len(text):
        m = ABNF_TOKEN.match(text, pos)
        if not m:
            raise Refused(f"cannot read ABNF at {text[pos:pos + 20]!r}")
        if m.lastgroup != "space":
            out.append((m.lastgroup, m.group()))
        pos = m.end()
    return out


def number_value(tok):
    base = {"x": 16, "d": 10, "b": 2}[tok[1].lower()]
    body = tok[2:]
    if "-" in body:
        lo, hi = (int(v, base) for v in body.split("-"))
        if lo > hi or hi > TOP:
            raise Refused(f"bad range {tok}")
        return ("chars", ((lo, hi),))
    vals = [int(v, base) for v in body.split(".")]
    if max(vals) > TOP:
        raise Refused(f"bad value {tok}")
    return cat(("chars", ((v, v),)) for v in vals)


def parse_abnf(text):
    """The tree of one rule's right-hand side; rule names stay as ("rule", name)."""
    toks, at = abnf_tokens(text), 0

    def peek():
        return toks[at] if at < len(toks) else ("end", "")

    def alternation():
        nonlocal at
        parts = [concatenation()]
        while peek() == ("op", "/"):
            at += 1
            parts.append(concatenation())
        return alt(parts)

    def concatenation():
        parts = []
        while peek()[0] in ("rep", "name", "str", "num", "prose") or peek()[1] in ("(", "["):
            parts.append(repetition())
        if not parts:
            raise Refused(f"expected an element, found {peek()[1] or 'the end'!r}")
        return cat(parts)

    def repetition():
        nonlocal at
        kind, tok = peek()
        if kind != "rep":
            return element()
        at += 1
        if "*" in tok:
            lo, hi = tok.split("*")
            lo, hi = int(lo or 0), (int(hi) if hi else None)
        else:
            lo = hi = int(tok)
        if lo > MAX_COUNT or (hi is not None and (hi > MAX_COUNT or hi < lo)):
            raise Refused(f"repetition {tok} is out of range")
        return ("rep", element(), lo, hi)

    def element():
        nonlocal at
        kind, tok = peek()
        at += 1
        if kind == "name":
            return ("rule", tok.lower())
        if kind == "str":
            sensitive = tok.startswith("%s")
            body = tok[tok.index('"') + 1:-1]
            return cat(("chars", ((ord(c), ord(c)),) if sensitive else letter_cases(c))
                       for c in body)
        if kind == "num":
            return number_value(tok)
        if kind == "prose":
            raise Refused(f"prose {tok} is not a grammar")
        if tok == "(":
            inner = alternation()
            if peek() != ("op", ")"):
                raise Refused("missing )")
            at += 1
            return inner
        if tok == "[":
            inner = alternation()
            if peek() != ("op", "]"):
                raise Refused("missing ]")
            at += 1
            return ("rep", inner, 0, 1)
        raise Refused(f"unexpected {tok or 'end'!r}")

    tree = alternation()
    if at != len(toks):
        raise Refused(f"unexpected {peek()[1]!r}")
    return tree


def rules_used(tree):
    if tree[0] == "rule":
        return {tree[1]}
    if tree[0] in ("cat", "alt"):
        return set().union(*map(rules_used, tree[1]))
    if tree[0] == "rep":
        return rules_used(tree[1])
    return set()


def inline(name, grammar, stack=()):
    """The rule with every rule it uses written out. grammar maps lower-case names to trees."""
    if name in stack:
        raise Refused(f"{name} is recursive: not a regular language")
    if name not in grammar:
        raise Refused(f"{name} is not defined")

    def walk(t):
        if t[0] == "rule":
            return inline(t[1], grammar, stack + (name,))
        if t[0] in ("cat", "alt"):
            return (cat if t[0] == "cat" else alt)(walk(x) for x in t[1])
        if t[0] == "rep":
            return ("rep", walk(t[1]), t[2], t[3])
        return t
    return walk(grammar[name])


def core_grammar():
    return {n: parse_abnf(t) for n, t in CORE.items()}


# ---------------------------------------------------------------- patterns of miners

ESCAPES = {"t": 9, "n": 10, "r": 13, "f": 12, "v": 11}
PUNCT = set("\\.^$|?*+()[]{}/")
REF = re.compile(r"\(\?&([a-z0-9-]+/[a-z][a-z0-9-]*)\)")


def parse_pattern(text):
    """A miner's regular expression, in the part of the syntax that common engines read alike, but
    for \\UHHHHHHHH, which is Python's; others write such a character as \\x{HHHHHH} or \\u{HHHHHH}. It is matched against the whole text."""
    if len(text) > MAX_PATTERN:
        raise Refused(f"the pattern is longer than {MAX_PATTERN} characters")
    at = 0

    def fail(why):
        raise Refused(f"at character {at + 1}: {why}")

    def peek(k=0):
        return text[at + k] if at + k < len(text) else ""

    def escape(in_class):
        nonlocal at
        at += 1
        c = peek()
        if c == "x":
            h = text[at + 1:at + 3]
            if not re.fullmatch(r"[0-9A-Fa-f]{2}", h):
                fail("\\x takes two hex digits")
            at += 3
            return int(h, 16)
        if c in ("u", "U"):
            n = 4 if c == "u" else 8
            h = text[at + 1:at + 1 + n]
            if not re.fullmatch("[0-9A-Fa-f]{%d}" % n, h) or int(h, 16) > TOP:
                fail(f"\\{c} takes {n} hex digits")
            at += 1 + n
            return int(h, 16)
        if c in ESCAPES:
            at += 1
            return ESCAPES[c]
        if c and (c in PUNCT or c == "-" and in_class):
            at += 1
            return ord(c)
        if c in "dDwWsSbB":
            fail(f"\\{c} means different things in different engines: write a class like [0-9]")
        fail(f"unknown escape \\{c}")

    def char_class():
        nonlocal at
        at += 1
        negate = peek() == "^"
        at += negate
        pairs = []
        while True:
            c = peek()
            if not c:
                fail("missing ]")
            if c == "]":
                at += 1
                break
            if c == "[":
                fail("write [ inside a class as \\[")
            lo = escape(True) if c == "\\" else ord(c)
            if c != "\\":
                at += 1
            if peek() == "-" and peek(1) not in ("]", ""):
                at += 1
                c2 = peek()
                hi = escape(True) if c2 == "\\" else ord(c2)
                if c2 != "\\":
                    at += 1
                if hi < lo:
                    fail("range out of order")
                pairs.append((lo, hi))
            else:
                pairs.append((lo, lo))
        rs = ranges(pairs)
        rs = complement(rs) if negate else rs
        if not rs:
            fail("empty class")
        return ("chars", rs)

    def alternation():
        nonlocal at
        parts = [concatenation()]
        while peek() == "|":
            at += 1
            parts.append(concatenation())
        return alt(parts)

    def concatenation():
        parts = []
        while peek() not in ("", "|", ")"):
            parts.append(quantified())
        return cat(parts)

    def number():
        nonlocal at
        m = re.match(r"\d+", text[at:])
        if not m:
            fail("expected a number")
        at += m.end()
        v = int(m.group())
        if v > MAX_COUNT:
            fail(f"counts go up to {MAX_COUNT}")
        return v

    def quantified():
        nonlocal at
        t = atom()
        if peek() in ("*", "+", "?", "{"):
            c = peek()
            if c == "{":
                if not re.match(r"\{\d+(,\d*)?\}", text[at:]):
                    fail("{ starts a count {m}, {m,} or {m,n}; write a literal { as \\{")
                at += 1
                lo = number()
                hi = lo
                if peek() == ",":
                    at += 1
                    hi = None if peek() == "}" else number()
                at += 1
                if hi is not None and hi < lo:
                    fail("{m,n} needs m <= n")
            else:
                at += 1
                lo, hi = {"*": (0, None), "+": (1, None), "?": (0, 1)}[c]
            if hi == 0:
                fail("a part repeated no times has no place in a pattern")
            if peek() and peek() in "*+?{":
                fail("one repeat after another: engines read that differently. Use (?:...)")
            t = ("rep", t, lo, hi)
        return t

    def atom():
        nonlocal at
        c = peek()
        if c == "(":
            if text.startswith("(?:", at):
                at += 3
            elif text.startswith("(?&", at):
                m = REF.match(text, at)
                if not m:
                    fail("a reference is written (?&name)")
                at = m.end()
                return ("ref", m.group(1))
            elif peek(1) == "?":
                fail("only (...), (?:...) and (?&name) are groups here")
            else:
                at += 1
            inner = alternation()
            if peek() != ")":
                fail("missing )")
            at += 1
            return inner
        if c == "[":
            return char_class()
        if c == "\\":
            v = escape(False)
            return ("chars", ((v, v),))
        if c in "*+?{":
            fail(f"{c} has nothing to repeat")
        if c in "^$":
            fail("no anchors: the pattern is always matched against the whole text")
        if c == ".":
            fail(". means different things in different engines: write a class")
        if c == "]" or c == "}":
            fail(f"write a literal {c} as \\{c}")
        at += 1
        return ("chars", ((ord(c), ord(c)),))

    deep = depth = 0
    for c in text:
        depth += (c == "(") - (c == ")")
        deep = max(deep, depth)
    if deep > 100:
        raise Refused("groups are nested more than 100 deep")
    tree = alternation()
    if at != len(text):
        fail(f"unexpected {peek()!r}")
    return tree


def refs(tree):
    if tree[0] == "ref":
        return {tree[1]}
    if tree[0] in ("cat", "alt"):
        return set().union(*map(refs, tree[1]))
    if tree[0] == "rep":
        return refs(tree[1])
    return set()


def expand(text, library):
    """The pattern text with each (?&name) replaced by (?:the library's pattern)."""
    def sub(m):
        if m.group(1) not in library:
            raise Refused(f"(?&{m.group(1)}) is not in the library")
        return "(?:" + library[m.group(1)] + ")"
    out = REF.sub(sub, text)
    if len(out) > MAX_PATTERN * 3:
        raise Refused("the pattern is too long once its references are written out")
    return out


# ---------------------------------------------------------------- printing

def char_text(v, in_class):
    c = chr(v)
    if v < 0x20 or v == 0x7F or (0x80 <= v < 0xA0) or 0xD800 <= v <= 0xDFFF:
        return f"\\x{v:02X}" if v < 0x100 else f"\\u{v:04X}"
    if v > 0xFFFF:
        return f"\\U{v:08X}"
    if v > 0x7E:
        return f"\\u{v:04X}"
    if c in ("\\]-^[" if in_class else "\\.^$|?*+()[]{}/"):
        return "\\" + c
    return c


def simplify(t):
    """Nested alternatives flattened and disjoint single characters joined into one class; the
    language and the number of readings stay the same."""
    k = t[0]
    if k == "cat":
        return cat(simplify(x) for x in t[1])
    if k == "rep":
        return ("rep", simplify(t[1]), t[2], t[3])
    if k != "alt":
        return t
    flat = []
    for x in map(simplify, t[1]):
        flat.extend(x[1] if x[0] == "alt" else [x])
    merged, rest = (), []
    for x in flat:
        if x[0] == "chars" and not overlaps(merged, x[1]):
            merged = ranges(merged + x[1])
        else:
            rest.append(x)
    return alt(([("chars", merged)] if merged else []) + rest)


def show(t):
    """A tree as a pattern that parse_pattern reads back to the same language."""
    return _show(simplify(t))


def _show(t):
    show = _show
    k = t[0]
    if k == "chars":
        rs = t[1]
        if len(rs) == 1 and rs[0][0] == rs[0][1]:
            return char_text(rs[0][0], False)
        body = "".join(char_text(lo, True) if lo == hi else
                       char_text(lo, True) + ("" if hi == lo + 1 else "-") + char_text(hi, True)
                       for lo, hi in rs)
        return f"[{body}]"
    if k == "empty":
        return "(?:)"
    if k == "ref":
        return f"(?&{t[1]})"
    if k == "cat":
        return "".join(f"(?:{show(x)})" if x[0] == "alt" else show(x) for x in t[1])
    if k == "alt":
        return "|".join(show(x) for x in t[1])
    inner = show(t[1])
    if t[1][0] in ("cat", "alt", "rep", "empty"):
        inner = f"(?:{inner})"
    lo, hi = t[2], t[3]
    q = ("*" if (lo, hi) == (0, None) else "+" if (lo, hi) == (1, None) else
         "?" if (lo, hi) == (0, 1) else f"{{{lo}}}" if lo == hi else
         f"{{{lo},}}" if hi is None else f"{{{lo},{hi}}}")
    return inner + q
