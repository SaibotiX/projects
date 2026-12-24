"""Builds list.json, the fixed list of work, from the plain-text RFCs.

    python3 tools/make_list.py RFC_FOLDER list.json
    python3 tools/make_list.py RFC_FOLDER drafts.json DRAFT_FOLDER list.json

The second form makes the next list from Internet-Drafts, the standards that are still being
written, without what the first list has.

A piece is one rule of one RFC whose grammar is complete, with the core rules of RFC 5234 and with
rules of another RFC that is named beside their name; it is not recursive, whose word-for-word translation into a regular expression is unsafe,
and for which tools/machine.py finds no safe pattern of allowed length without thought. Rules that
mean the same are one piece, named after the newest RFC. The ABNF is a Code Component under the
IETF Trust's Legal Provisions, so it may be copied under the Revised BSD License.
"""

import hashlib
import json
import math
import multiprocessing
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from safematch import automata, syntax  # noqa: E402
from safematch.ledger import LIMIT_FACTOR  # noqa: E402
from tools import machine  # noqa: E402

FOOTER = re.compile(r"\[Page \d+\]\s*$")
HEADER = re.compile(r"^RFC \d+ .*\d{4}\s*$")
START = re.compile(r"^( {0,12})([A-Za-z][A-Za-z0-9-]*)[ \t]*(=/?)(?![=>])[ \t]*(.*)$")


def clean(text):
    lines = []
    for line in text.replace("\r", "").split("\n"):
        if "\f" in line:
            line = line.replace("\f", "")
        if FOOTER.search(line) or HEADER.match(line):
            continue
        lines.append(line.rstrip())
    return lines


def strip_comment(line):
    out, quoted = "", False
    for c in line:
        if c == '"':
            quoted = not quoted
        if c == ";" and not quoted:
            break
        out += c
    return out


def definitions(text):
    """(name, kind, right-hand side) for every line that looks like the start of an ABNF rule."""
    lines, out, i = clean(text), [], 0
    while i < len(lines):
        m = START.match(lines[i])
        if not m:
            i += 1
            continue
        indent = len(m.group(1))
        body = [strip_comment(m.group(4))]
        j = i + 1
        while j < len(lines):
            line = lines[j]
            if not line.strip():
                k = j
                while k < len(lines) and not lines[k].strip():
                    k += 1
                if k < len(lines) and len(lines[k]) - len(lines[k].lstrip()) > indent + 1 \
                        and not START.match(lines[k]) and k - j < 6:
                    j = k
                    continue
                break
            if len(line) - len(line.lstrip()) <= indent or START.match(line):
                break
            body.append(strip_comment(line))
            j += 1
        out.append((m.group(2).lower(), m.group(3), " ".join(b.strip() for b in body)))
        i = j
    return out


def grammar_of(text):
    """Rule name -> (tree, source text). A rule defined twice keeps its last definition that can be
    read: RFCs repeat their grammar in a collected appendix, often with list rules (#) written out."""
    found, sources = {}, {}
    for name, kind, rhs in definitions(text):
        rhs = " ".join(rhs.split())
        try:
            tree = syntax.parse_abnf(rhs)
        except syntax.Refused:
            continue
        if kind == "=/":
            if name in found:
                found[name] = syntax.alt((found[name], tree))
                sources[name] += " / " + rhs
            continue
        found[name], sources[name] = tree, rhs
    return found, sources


class Standards:
    """The grammars of all RFCs. A rule is known by (RFC number, name)."""

    def __init__(self, grammars):
        self.of = grammars      # number -> {"rules": {name: (tree, text)}, "imports": {name: RFCs}}
        self.core = syntax.core_grammar()
        self.trees = {}

    def find(self, number, name):
        """Where a name used in an RFC is defined: there, in the core rules, or in the one RFC that
        it is said to come from. None when that is not certain."""
        if number and name in self.of[number]["rules"]:
            return number, name
        if name in self.core:
            return 0, name
        found = {}
        for other in self.of[number]["imports"].get(name, ()):
            if name not in self.of[other]["rules"]:
                continue
            try:
                found.setdefault(self.tree((other, name)), []).append(other)
            except syntax.Refused:
                pass
        return (max(next(iter(found.values()))), name) if len(found) == 1 else None

    def tree(self, rule, stack=()):
        if rule in stack:
            raise syntax.Refused("recursive: not a regular language")
        if rule not in self.trees:
            try:
                self.trees[rule] = self.build(rule, stack + (rule,))
            except syntax.Refused as e:
                if stack:
                    raise
                self.trees[rule] = e
        if isinstance(self.trees[rule], syntax.Refused):
            raise self.trees[rule]
        return self.trees[rule]

    def build(self, rule, stack):
        number, name = rule
        if len(stack) > 60:
            raise syntax.Refused("nested too deeply")

        def walk(t):
            if t[0] == "rule":
                at = self.find(number, t[1])
                if not at:
                    raise syntax.Refused(f"{t[1]} is not defined")
                return self.tree(at, stack)
            if t[0] in ("cat", "alt"):
                return (syntax.cat if t[0] == "cat" else syntax.alt)(walk(x) for x in t[1])
            return ("rep", walk(t[1]), t[2], t[3]) if t[0] == "rep" else t
        return walk(self.core[name] if not number else self.of[number]["rules"][name][0])

    def text(self, rule):
        """The rule and all it uses, as ABNF. A rule taken from another RFC carries its number."""
        home, seen, todo, out = rule[0], {rule}, [rule], []

        def label(r):
            return r[1] if r[0] in (home, 0) else f"rfc{r[0]}-{r[1]}"
        while todo:
            r = todo.pop(0)
            rhs = ""
            for m in syntax.ABNF_TOKEN.finditer(self.of[r[0]]["rules"][r[1]][1]):
                if m.lastgroup == "name":
                    to = self.find(r[0], m.group().lower())
                    rhs += label(to) if to != (0, m.group().lower()) else m.group()
                    if to[0] and to not in seen:
                        seen.add(to)
                        todo.append(to)
                else:
                    rhs += m.group()
            out.append(f"{label(r)} = {rhs}")
        return "\n".join(out)


def read(path):
    """(number, SHA-256, rules, imports) of one RFC, or None when it has no grammar."""
    with open(path, "rb") as fh:
        raw = fh.read()
    text = raw.decode("utf-8", "replace")
    if not re.search(r"RFC ?(5234|4234|2234|7405)|\bABNF\b", text):
        return None
    grammar, sources = grammar_of(text)
    if not grammar:
        return None
    file = os.path.basename(path)[:-4]
    number = int(file[3:]) if file.startswith("rfc") else file
    missing = set().union(*map(syntax.rules_used, grammar.values())) - set(grammar)
    imports, lines = {}, clean(text)
    for i, line in enumerate(lines):
        words = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9-]*", line)} & missing
        if words:       # an RFC named within two lines of the name
            near = " ".join(lines[max(i - 2, 0):i + 3])
            cited = {int(n) for n in re.findall(r"RFC[ -]?(\d{3,5})", near)} - {number}
            for w in words:
                imports.setdefault(w, set()).update(cited)
    rules = {n: (grammar[n], sources[n]) for n in grammar}
    return number, hashlib.sha256(raw).hexdigest(), rules, imports


KINDS = ("safe_as_written", "safe_by_machine", "too_large", "candidates")


def study(tree):
    """One complete rule: (kind, facts for the list)."""
    literal = syntax.show(tree)
    try:
        if automata.readings(automata.Automaton(tree, True))[0] <= automata.WAYS:
            return "safe_as_written", None
    except syntax.Refused as e:
        if "empty text" not in str(e):
            return "too_large", None
    normal = machine.star_normal_form(tree)
    limit = math.floor(LIMIT_FACTOR * len(literal))
    easy = attack = None
    try:
        if automata.readings(automata.Automaton(normal, True))[0] <= automata.WAYS \
                and len(syntax.show(normal)) <= limit:
            easy = syntax.show(normal)
    except syntax.Refused:
        pass
    try:    # the rule must be small enough that a check of a pattern for it finishes
        automata.difference(automata.Automaton(normal, False), automata.Automaton(tree, False))
        dfa = machine.Dfa(tree)
    except syntax.Refused:
        return "too_large", None
    easy = easy or machine.by_machine(dfa, limit)
    if not easy:
        try:
            attack = machine.blow_up(automata.Automaton(normal, True))
        except syntax.Refused:
            pass
    facts = {"literal": literal, "same": dfa.fingerprint(), "states": len(dfa.edges),
             "attack": attack}
    return ("safe_by_machine", facts | {"pattern": easy, "by": "machine"}) if easy else ("candidates", facts)


def start(grammars):
    global standards
    standards = Standards(grammars)


def scan(number):
    """What one RFC contributes."""
    stats = dict.fromkeys(("rules", "complete") + KINDS, 0)
    known, found = {}, []
    for name in sorted(standards.of[number]["rules"]):
        stats["rules"] += 1
        try:
            tree = standards.tree((number, name))
        except syntax.Refused:
            continue
        if tree[0] == "chars" or tree == ("empty",):
            continue
        stats["complete"] += 1
        if tree not in known:
            known[tree] = study(tree)
        kind, facts = known[tree]
        stats[kind] += 1
        if facts:
            found.append(facts | {"id": f"{number}/{name}", "rfc": number, "rule": name,
                                  "abnf": standards.text((number, name))})
    return number, stats, found


def main(folder, target, drafts=None, earlier=None, workers=3):
    names = sorted((f for f in os.listdir(folder) if re.fullmatch(r"rfc\d+\.txt", f)),
                   key=lambda f: -int(f[3:-4]))       # newest first: a rule is asked where it is current
    stats = dict.fromkeys(("rfcs_read", "rfcs_with_rules", "rules", "complete") + KINDS, 0)
    stats["rfcs_read"] = len(names)
    grammars, files, first, pieces, known = {}, {}, {}, [], []
    paths = [os.path.join(folder, f) for f in names]
    if drafts:
        paths += [os.path.join(drafts, f) for f in sorted(os.listdir(drafts))]
        with open(earlier, encoding="utf-8") as fh:
            old = json.load(fh)
        for p in old["pieces"] + old["known"]:
            first[machine.Dfa(syntax.parse_pattern(p["literal"])).fingerprint()] = {"also": []}
    with multiprocessing.Pool(workers) as pool:
        for r in pool.imap(read, paths, chunksize=20):
            if r:
                grammars[r[0]] = {"rules": r[2], "imports": r[3]}
                files[f"rfc{r[0]}" if isinstance(r[0], int) else r[0]] = r[1]
    for g in grammars.values():
        g["imports"] = {n: sorted(c & grammars.keys()) for n, c in g["imports"].items()}
    wanted = [n for n in grammars if isinstance(n, int) != bool(drafts)]
    stats["rfcs_read"] = len(paths) - len(names) if drafts else len(names)
    stats["rfcs_with_rules"] = len(wanted)
    with multiprocessing.Pool(workers, start, (grammars,)) as pool:
        for number, counts, found in pool.imap(scan, wanted):
            print(number, counts, file=sys.stderr, flush=True)
            for k, v in counts.items():
                stats[k] += v
            for p in found:
                same = p.pop("same")
                if same in first:          # the same language under another name or in an older RFC
                    first[same]["also"].append(p["id"])
                    continue
                first[same] = p | {"also": []}
                (known if "pattern" in p else pieces).append(first[same])
    stats["pieces"], stats["different_by_machine"] = len(pieces), len(known)
    stats["pieces_doubling"] = sum(1 for p in pieces if p["attack"])
    with open(target, "w", encoding="utf-8") as fh:
        json.dump({"about": __doc__.split("\n\n", 2)[2].strip(), "ways": automata.WAYS,
                   "limit_factor": LIMIT_FACTOR, "core": syntax.CORE, "source_sha256": files,
                   "stats": stats, "pieces": pieces, "known": known}, fh, indent=0,
                  sort_keys=True)
    print(json.dumps(stats))


if __name__ == "__main__":
    main(*sys.argv[1:])
