"""What a repair is and what it has to show. The same code judges at the site and for "check".

A repair is a list of changes to the old text, a recipe, and examples. It counts if the changed text
builds, the examples come out as said, a good part of the old functions runs in them, nothing crashes
when keys are pressed at random, and little of the old text was touched.
"""

import base64
import difflib
import hashlib
import json
import random
import re

from .build import Refused, build, clean_path, read_recipe
from .kit import KIT
from .machine import play

TOUCHED, ADDED = (40, 0.06), (60, 0.06)     # lines: so many, or this share of the program
LETTERS, QUOTED = 40, 800                   # letters for each line that may be added, and letters in quotes in all
LEAST_REACH, ENOUGH_REACH = 1 / 3, 40       # of the old functions, or so many
MONKEYS, MONKEY_KEYS = 3, 160
WORDS = re.compile(r'"((?:\\.|[^"\\\n])*)"')
SHELVES = ("games", "toys", "words", "numbers", "pictures", "languages", "odd tools")
SCREEN = {"cols": (20, 132), "rows": (10, 50)}


def sha256(text):
    return hashlib.sha256(text if isinstance(text, bytes) else text.encode()).hexdigest()


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def words(d, name, least, most, lines=False):
    v = d.get(name)
    if not isinstance(v, str) or not least <= len(v.strip()) <= most or \
            not all(c.isprintable() or lines and c in "\n\t" for c in v):
        raise Refused(f'"{name}" must be a text of {least} to {most} characters' + ("" if lines else " in one line"))
    if re.search(r"https?://|www\.", v):
        raise Refused(f'"{name}" may not hold links')
    return v.strip()


def only(d, what, allowed, needed=()):
    if not isinstance(d, dict):
        raise Refused(f"{what} must be an object with {', '.join(sorted(allowed))}")
    if set(d) - set(allowed) or set(needed) - set(d):
        raise Refused(f"{what} has {', '.join(sorted(allowed))}; needed: {', '.join(sorted(needed))}. "
                      f"Yours has {', '.join(map(str, d))[:200]}")
    return d


def number(d, name, low, high, default):
    v = d.get(name, default)
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        raise Refused(f'"{name}" must be a whole number from {low} to {high}')
    return v


def read_args(v):
    if not isinstance(v, list) or len(v) > 20 or not all(isinstance(a, str) and len(a) <= 200 and "\0" not in a for a in v):
        raise Refused('"args" is a list of at most 20 texts: what stands after the name of the program')
    return v


def read_example(e, shows=True):
    only(e, "an example", {"args", "keys", "stdin", "shows", "says", "seed", "date"}, {"shows"} if shows else ())
    out = {}
    if e.get("args") is not None:
        out["args"] = read_args(e["args"])
    for name, most in (("keys", 3000), ("stdin", 20000)):
        if e.get(name) is not None:
            if not isinstance(e[name], str) or len(e[name]) > most:
                raise Refused(f'"{name}" of an example is a text of at most {most} characters')
            out[name] = e[name]
    if "keys" in out and "stdin" in out:
        raise Refused("an example has keys, for a program at a terminal, or stdin, for one that reads a file; not both")
    if shows:
        v = e["shows"]
        if not isinstance(v, list) or not 1 <= len(v) <= 12 or not all(isinstance(s, str) and 3 <= len(s.strip()) <= 200 for s in v):
            raise Refused('"shows" is a list of 1 to 12 pieces of lines, each 3 to 200 characters, that must stand on the screen')
        out["shows"] = v
    if e.get("says"):
        out["says"] = words(e, "says", 3, 200)
    out["seed"] = number(e, "seed", 1, 10 ** 6, 1)
    if e.get("date"):
        out["date"] = number(e, "date", -10 ** 9, 4 * 10 ** 8, 0)
    return out


def read_run(r):
    only(r, "run", {"args", "cols", "rows", "narrow", "baud", "ask", "buttons"})
    out = {"args": read_args(r.get("args", []))}
    for name, (low, high) in SCREEN.items():
        out[name] = number(r, name, low, high, {"cols": 80, "rows": 24}[name])
    if r.get("narrow"):
        out["narrow"] = number(r, "narrow", 20, out["cols"] - 1, 0)
    if r.get("baud"):
        out["baud"] = number(r, "baud", 300, 38400, 0)
    if r.get("ask"):
        a = only(r["ask"], "run.ask", {"label", "value"}, {"label", "value"})
        out["ask"] = {"label": words(a, "label", 3, 60), "value": words(a, "value", 1, 80)}
    if r.get("buttons"):
        b = r["buttons"]
        if not isinstance(b, list) or len(b) > 12:
            raise Refused('run.buttons is a list of at most 12 {"label": "More rain", "keys": "+"}')
        out["buttons"] = [{"label": words(only(x, "a button", {"label", "keys"}, {"label", "keys"}), "label", 1, 20),
                           "keys": x["keys"] if isinstance(x["keys"], str) and 0 < len(x["keys"]) <= 40 else words(x, "keys", 1, 40)} for x in b]
    return out


def read_about(a, piece):
    only(a, "about", {"what", "story", "how", "author", "year", "proof", "shelf"}, {"what", "how", "author", "year", "proof"})
    out = {"what": words(a, "what", 8, 100), "how": words(a, "how", 8, 700, lines=True),
           "author": words(a, "author", 2, 80), "year": number(a, "year", 1960, 2005, 0), "proof": words(a, "proof", 4, 400, lines=True)}
    if a.get("story"):
        out["story"] = words(a, "story", 10, 500)
    out["shelf"] = a.get("shelf") or piece.about["shelf"]
    if out["shelf"] not in SHELVES:
        raise Refused(f"about.shelf is one of: {', '.join(SHELVES)}")
    flat = squeeze(piece.all_text)
    if squeeze(out["proof"]) not in flat:
        raise Refused("about.proof must be copied word for word from the old text: the place that names the author, and the year if it is there")
    if squeeze(out["author"].split()[-1].strip(".,()")) not in squeeze(out["proof"]):
        raise Refused("about.author must stand in about.proof")
    if str(out["year"]) not in flat and str(out["year"])[2:] not in out["proof"] and out["year"] != piece.about["year"]:
        raise Refused(f"about.year must stand in the old text, or be {piece.about['year']}, the year of its files")
    return out


def squeeze(text):
    try:
        text = text.encode("latin-1").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError):
        pass
    return re.sub(r"[\s*#/\\]+", " ", text).strip().lower()


def read_changes(changes):
    if not isinstance(changes, list) or len(changes) > 200:
        raise Refused('changes is a list of at most 200 {"file", "old", "new", "why"}')
    out = []
    for c in changes:
        only(c, "a change", {"file", "old", "new", "why", "all"}, {"file", "new", "why"})
        if not isinstance(c["new"], str) or not isinstance(c.get("old", ""), str) or not isinstance(c.get("all", False), bool):
            raise Refused("old and new of a change are texts, all is true or false")
        out.append({"file": clean_path(c["file"]), "old": c.get("old", ""), "new": c["new"], "why": words(c, "why", 5, 300)} |
                   ({"all": True} if c.get("all") else {}))
    return out


def latin(s, file):
    """Agents see and send UTF-8; the files are kept byte by byte."""
    try:
        return s.encode("utf-8").decode("latin-1") if any(ord(c) > 255 for c in s) else s
    except UnicodeEncodeError:
        raise Refused(f"{file}: a character that cannot be written") from None


def apply(files, changes):
    """The changed files."""
    files = dict(files)
    for n, c in enumerate(changes, 1):
        name, old, new = c["file"], latin(c["old"], c["file"]), latin(c["new"], c["file"])
        if not old:
            if name in files:
                raise Refused(f"change {n}: {name} is there already; say in old which lines to change")
            if not name.endswith((".c", ".h")):
                raise Refused(f"change {n}: a new file must be a .c or .h file")
            files[name] = new
            continue
        if name not in files:
            raise Refused(f"change {n}: there is no file {name}")
        times = files[name].count(old)
        if times == 0 or times > 1 and not c.get("all"):
            raise Refused(f"change {n}: old stands {times} times in {name}; it must stand there once, "
                          'character by character with its tabs, or add "all": true to change each place')
        files[name] = files[name].replace(old, new)
    return files


def measure(before, after, old_lines):
    """What was touched and added, in lines that are not empty; refuses text that hides old text."""
    touched = added = letters = 0
    news = []
    for name in after:
        if after[name] == before.get(name):
            continue
        a, b = before.get(name, "").split("\n"), after[name].split("\n")
        for how, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if how != "equal":
                touched += sum(bool(x.strip()) for x in a[i:j])
                fresh = [x for x in b[k:m] if x.strip()]
                added += len(fresh)
                letters += sum(len(x.strip()) for x in fresh)
                news += [(name, x, a[i:j]) for x in fresh]
    for name, line, was in news:
        if len(line) > 200:
            raise Refused(f"{name}: a line of more than 200 characters: nobody reads that")
        if re.match(r"\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b", line) and not (name.endswith(".h") and name not in before) and \
                not any(re.match(r"\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b", x) for x in was):
            raise Refused(f"{name}: {line.strip()[:60]}: text may not be switched off or on with #if. Change the lines themselves")
        bare = WORDS.sub("", line)
        if bare.count("/*") != bare.count("*/") and not any("/*" in x or "*/" in x for x in was):
            raise Refused(f"{name}: {line.strip()[:60]}: a comment must end in its line; say in why what a change is for")
    most_touched = max(TOUCHED[0], int(TOUCHED[1] * old_lines))
    most_added = max(ADDED[0], int(ADDED[1] * old_lines))
    if touched > most_touched or added > most_added:
        raise Refused(f"the changes touch {touched} old lines and add {added}; for this program at most {most_touched} and "
                      f"{most_added} are allowed. Repair the old program, do not write a new one")
    if letters > LETTERS * most_added:
        raise Refused(f"the changes add {letters} letters; at most {LETTERS * most_added} are allowed here")
    fresh = [x for _, x, _ in news]
    quoted = sum(len(w) for x in fresh for w in WORDS.findall(x) if not any(w in b for b in before.values()))
    if quoted > QUOTED:
        raise Refused(f"the changes bring {quoted} letters in quotes that the old text does not have; at most {QUOTED} are allowed. What people "
                      'read is to come from the old text; a list of words is there as "@words" in place')
    return {"touched": touched, "added": added, "letters": letters}, fresh


def flat(s):
    return re.sub(r"[ \t]+", " ", s)


def read_repair(d, piece):
    """The body of a repair in the one form that is hashed, signed and kept."""
    files = piece.files
    changes = read_changes(d.get("changes") or [])
    changed = apply(files, changes)
    place = d.get("place") or {}
    if not isinstance(place, dict) or len(place) > 200 or not all(isinstance(k, str) and isinstance(v, str) for k, v in place.items()):
        raise Refused('place is {"/usr/lib/game/words": "path in the old text"}: files the program finds when it runs')
    for to, what in place.items():
        if not re.fullmatch(r"/[\w./+@%:,-]{1,150}", to) or ".." in to:
            raise Refused(f"place: {to[:80]!r} must be a full path such as /usr/lib/game/words, or /home/you/x for the current folder")
    recipe, first = dict(d.get("recipe") or {}), []
    for step in recipe.pop("first", None) or []:
        only(step, "a step of recipe.first", {"main", "with", "without", "define", "include", "args", "keys", "stdin", "out"}, {"main"})
        r = read_recipe({k: step[k] for k in ("main", "with", "without", "define", "include") if k in step}, changed)
        r["args"] = read_args(step.get("args", []))
        if step.get("keys"):
            r["keys"] = read_example({"keys": step["keys"]}, shows=False)["keys"]
        for name in ("out", "stdin"):
            if step.get(name):
                r[name] = clean_path(step[name])
        first.append(r)
    if len(first) > 4:
        raise Refused("recipe.first has at most 4 steps")
    out = {"piece": piece.id, "changes": changes, "place": dict(sorted(place.items())),
           "recipe": read_recipe(recipe, changed) | ({"first": first} if first else {})}
    parts = d.get("parts") or []
    if not isinstance(parts, list) or len(parts) > 5 or not all(isinstance(p, int) and not isinstance(p, bool) for p in parts):
        raise Refused("parts is a list of numbers of blocks that hold parts")
    out["parts"] = sorted(set(parts))
    return out


def read_rest(d, piece):
    e = d.get("examples")
    if not isinstance(e, list) or not 2 <= len(e) <= 8:
        raise Refused("examples: send 2 to 8, each with what must come out")
    examples = []
    for n, x in enumerate(e, 1):
        try:
            examples.append(read_example(x))
        except Refused as why:
            raise Refused(f"example {n}: {why}") from None
    return {"run": read_run(d.get("run") or {}), "about": read_about(d.get("about"), piece), "examples": examples}


def as_bytes(files):
    return {p: b.encode("latin-1") for p, b in files.items()}


def make(piece, own, part_files):
    """Builds the changed program. Returns (program, files it finds, notes, changed files)."""
    changed = apply(piece.files, own["changes"])
    every = as_bytes(changed) | as_bytes(part_files)
    folders = sorted({"/".join(p.split("/")[:2]) for p in part_files})
    recipe = dict(own["recipe"])
    for step in recipe.pop("first", []):
        helper, _ = build(every, {k: v for k, v in step.items() if k in ("main", "with", "without", "define", "include")}, folders)
        if step.get("stdin", "") not in every and "stdin" in step:
            raise Refused(f"recipe.first: there is no file {step['stdin']} for stdin")
        o = play(helper, {"/home/you/" + p: b for p, b in every.items()},
                 [{"args": step["args"], "keys": step.get("keys"), "give": True,
                   "stdin": every[step["stdin"]].decode("latin-1") if "stdin" in step else None}])[0]
        if "crash" in o:
            raise Refused(f"recipe.first: {step['main']} crashed: {o['crash']['why']} in {' < '.join(o['crash']['at'])}")
        for p, b in o["wrote"].items():
            if p.startswith("/home/you/"):
                every[p[len("/home/you/"):]] = base64.b64decode(b)
        if "out" in step:
            every[step["out"]] = o["text"].replace("\r\n", "\n").encode()
    program, notes = build(every, recipe, folders)
    found = {}
    for to, what in own["place"].items():
        if what == "":
            found[to] = b""         # an empty file, such as a table of scores nobody has played for
        elif what == "@words":
            found[to] = (KIT / "words").read_bytes()    # what every Unix had in its dictionary
        elif what not in every and any(p.startswith(what.rstrip("/") + "/") for p in every):
            for p in every:
                if p.startswith(what.rstrip("/") + "/"):
                    found[f"{to}/{p[len(what.rstrip('/')) + 1:]}"] = every[p]
        elif what not in every:
            raise Refused(f"place: there is no file {what}")
        else:
            found[to] = every[what]
    return program, found, notes, changed


def runs_of(name, run, examples):
    """What the machine is asked for, for examples of a program."""
    return [{"name": name, "args": e.get("args", run["args"]), "keys": e.get("keys"), "stdin": e.get("stdin"), "seed": e["seed"],
             "date": e.get("date", 0), "size": [run["cols"], run["rows"]], "baud": run.get("baud", 0)} for e in examples]


def old_functions(piece, names, parts=()):
    """Those of the names that the old text has, without those of parts. Padding with new functions counts for nothing."""
    text = "\n".join(b for p, b in piece.files.items() if p.endswith((".c", ".h", ".y", ".l")))
    known = set(re.findall(r"\b[A-Za-z_]\w*(?=\s*\()", text))
    known -= {f for b in parts for f in re.findall(r"\b[A-Za-z_]\w*(?=\s*\()", b)} if parts else set()
    return sorted({n.split(".")[0] for n in names} & known)


def check_shows(example, outcome):
    screen, text = flat(outcome["screen"]), flat(outcome["text"].replace("\r", ""))
    return [s for s in example["shows"] if flat(s) not in screen and flat(s) not in text]


def monkeys(program, found, name, run, examples, sha):
    """Keys at random. They follow from the hash of the program, so nobody knows them before it is
    built, and everybody who checks presses the same ones. Returns a crash and its keys, or None."""
    used = "".join(e.get("keys", "") for e in examples)
    own = re.findall(r"\{[^}]+\}|[^{}]", used)
    pool = own + list("abcdefghijklmnopqrstuvwxyz0123456789 ?!/-+") + ["{enter}"] * 12 + ["{up}", "{down}", "{left}", "{right}", "{esc}", "{space}", "{backspace}"]
    pool = [k for k in pool if not k.startswith(("{wait", "{ctrl"))]
    for n in range(MONKEYS):
        dice = random.Random(f"{sha} {n}")
        base = examples[n % len(examples)]
        script = "".join(dice.choice(pool) + ("{wait 300}" if dice.random() < 0.15 else "") for _ in range(MONKEY_KEYS))
        e = {"args": base.get("args", run["args"]), "keys": script, "seed": n + 2}
        try:
            o = play(program, found, runs_of(name, run, [e]), seconds=15)[0]
        except Refused:
            continue        # it computes on and on: how long depends on the machine, so that proves nothing
        if "crash" in o:
            return e, o["crash"]
    return None


def judge(piece, own, part_files):
    """Everything a repair has to show, apart from what was before it. Returns the result for the ledger
    and the built program with its files."""
    measured, fresh = measure(piece.files, apply(piece.files, own["changes"]), piece.about["lines"])
    # What an example shows has to be the work of the old text, not words that the sender brought along.
    brought = fresh + [x for b in part_files.values() for x in b.split("\n")]
    brought += [v for r in (own["recipe"], *own["recipe"].get("first", ())) for v in r.get("define", {}).values()]
    said, flood, old = [w for x in brought for w in WORDS.findall(x)], flat("\n".join(brought)), flat(piece.all_text)
    for e in own["examples"]:
        for s in map(flat, e["shows"]):
            own_words = [w for w in map(flat, said) if len(w.strip()) >= 5 and w.strip() in s and w.strip() not in old]
            if own_words or len(s.strip()) >= 5 and s.strip() in flood and s.strip() not in old:
                raise Refused(f"an example shows {(own_words or [s])[0].strip()[:60]!r}, which your changes put into the program. Show what the old text does")
    program, found, notes, _ = make(piece, own, part_files)
    outcomes = play(program, found, runs_of(piece.name, own["run"], own["examples"]))
    reached = set()
    for n, (e, o) in enumerate(zip(own["examples"], outcomes), 1):
        if "crash" in o:
            raise Refused(f"example {n} crashed: {o['crash']['why']} in {' < '.join(o['crash']['at'])}")
        if o["unread"]:
            raise Refused(f"example {n}: the program {o['end']} while {o['unread']} of your keys were not read")
        missing = check_shows(e, o)
        if missing:
            raise Refused(f"example {n} does not show {missing[0]!r}. On the screen stands:\n{o['screen'][:3000]}")
        reached |= set(o["reached"]["yes"])
    if own["run"].get("narrow"):
        o = play(program, found, runs_of(piece.name, own["run"] | {"cols": own["run"]["narrow"]}, own["examples"][:1]))[0]
        if "crash" in o:
            raise Refused(f"example 1 crashes at {own['run']['narrow']} columns: {o['crash']['why']}")
    names = set(outcomes[0]["reached"]["yes"]) | set(outcomes[0]["reached"]["no"])
    lent = [b for p, b in part_files.items() if p.endswith(".h")]
    all_old = old_functions(piece, names, lent)
    reached_old = old_functions(piece, reached, lent)
    if len(reached_old) < LEAST_REACH * len(all_old) and len(reached_old) < ENOUGH_REACH:
        no = [n for n in all_old if n not in reached_old]
        raise Refused(f"your examples reach {len(reached_old)} of the {len(all_old)} old functions; a third or {ENOUGH_REACH} are "
                      f"needed, to show that the program works and not only starts. Not reached: {', '.join(no[:40])}")
    sha = sha256(program)
    bad = monkeys(program, found, piece.name, own["run"], own["examples"], sha)
    if bad:
        raise Refused(f"it crashes when keys are pressed at random: {bad[1]['why']} in {' < '.join(bad[1]['at'])}. "
                      f"Try it: {json.dumps(bad[0])}")
    result = measured | {"program": sha, "size": len(program), "reached": reached_old, "functions": len(all_old),
                         "outputs": [o["output"] for o in outcomes]}
    parts_used = {p.split("/")[1] for p, b in part_files.items() if any(re.search(rf"\b{re.escape(f)}\s*\(", b) for f in reached)}
    return result, program, found, sorted(int(p[1:]) for p in parts_used), notes
