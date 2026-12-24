"""The experiment: the same command in the same scene, once with a switch and once without it.

Everything else is equal, so whatever differs is the effect of the switch. This file alone decides
what counts. A change to it can make old blocks invalid."""
import ast
import base64
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import sandbox

MOST_SCENE = 4000           # characters of the whole entry
MOST_SHOWN = 6000           # characters of what each run shows
USAGE = re.compile(r"(?i)\busage:|--help\b.*\bfor\b|\btry\b.*(--help|--usage|-h\b)|(unrecogni[sz]ed|unknown|invalid|illegal|bad|"
                   r"unsupported) (command[- ]line )?(option|switch|flag)|(unrecogni[sz]ed|unknown) argument|(option|switch) .{0,40}(not recogni[sz]ed|"
                   r"unknown|requires an? )|missing (file )?operand|no such option")
# For these the place of a switch among the other words has a meaning, so it need not come first.
IN_ORDER = {"find", "convert", "magick", "mogrify", "montage", "composite", "compare", "identify", "stream"}


class Refused(Exception):
    pass


def need(condition, words):
    if not condition:
        raise Refused(words)


def text_of(data):
    """The bytes as text, or None if nobody could read them."""
    try:
        text = data.decode()
    except UnicodeDecodeError:
        return None
    return None if re.search(r"[^\n\t\r\f\b\x07\x1b\x20-\x7e\x80-\U0010ffff]", text) else text


def look(encoded, size):
    """What a person sees of a file or an output: its text, or a picture, or only its size."""
    data = base64.b64decode(encoded)
    text = text_of(data) if len(data) == size else None
    if text is not None:
        return {"text": text}
    if len(data) == size and re.match(rb"P[1-6]\s|\x89PNG|GIF8|\xff\xd8\xff|RIFF....WEBP", data, re.S):
        return {"picture": encoded}
    return {"bytes": size}


def view(result):
    """A run as a person would see it. Two runs differ if and only if their views differ."""
    files = {}
    for name, entry in result["files"].items():
        seen = {key: entry[key] for key in ("mode", "size", "time", "link") if key in entry}
        for key, plain in (("links", 1), ("blocks", 0)):
            if entry.get(key, plain) != plain:
                seen[key] = entry[key]
        if "data" in entry:
            seen |= look(entry["data"], entry["size"])
        files[name] = seen
    return {"out": look(result["out"], result["out_size"]), "err": look(result["err"], result["err_size"]),
            "exit": result["exit"], "files": files}


def fails(seen):
    return seen["exit"] != 0 and seen["err"] != {"text": ""}


def misused(seen):
    return bool(USAGE.search(seen["err"].get("text", ""))) or (
        seen["exit"] != 0 and bool(USAGE.search(seen["out"].get("text", ""))))


def tells_time(seen):
    """Whether today's date or the present hour stands in what a run shows."""
    now, words = time.time(), json.dumps(seen, ensure_ascii=False)
    marks = {str(int(now))[:7]}
    for moment in (now - 60, now):
        for form in ("%H:%M", "%Y-%m-%d", "%b %e %H", "%b %d %H", "%a %b %e", "%Y%m%d"):
            marks.add(time.strftime(form, time.gmtime(moment)))
    return any(mark in words for mark in marks - {"12:00"})


def effect(one, other):
    """The names of what differs between two views."""
    parts = [key for key in ("out", "err", "exit") if one[key] != other[key]]
    names = sorted(set(one["files"]) | set(other["files"]))
    return parts + ["file " + n for n in names if one["files"].get(n) != other["files"].get(n)]


def words(value, what, most=40):
    need(isinstance(value, list) and len(value) <= most and all(isinstance(w, str) and "\0" not in w for w in value),
         f"{what} must be a list of at most {most} strings")
    return value


def check_scene(entry, more):
    """The part of an entry that both kinds have, as far as it can be judged without running it."""
    need(isinstance(entry, dict), "the entry must be a JSON object")
    known = {"files", "setup", "stdin", "env", "says"} | more
    need(all(isinstance(entry.get(k, []), list) for k in ("files", "setup", "calm")), "files, setup and calm are lists")
    need(not set(entry) - known, f"unknown fields: {sorted(set(entry) - known)}")
    need(len(json.dumps(entry, ensure_ascii=False)) <= MOST_SCENE, f"the entry is longer than {MOST_SCENE} characters")
    for item in entry.get("files", []) + entry.get("calm", []):
        need(isinstance(item, dict) and isinstance(item.get("name"), str), "each file needs a name")
        name = item["name"]
        need(name and not name.startswith("/") and ".." not in name.split("/") and "\0" not in name,
             f"file name {name!r} must be relative and stay inside the scene")
        need(not set(item) - {"name", "text", "base64", "dir", "link", "same", "mode", "time"}, f"unknown field in file {name}")
        need(isinstance(item.get("time", 0), int) and 0 <= item.get("time", 0) < 1.7e9, "time is seconds since 1970, before 1700000000")
        need(re.fullmatch("[0-7]{3,4}", item.get("mode", "644")), "mode is octal, like 755")
    need(len(entry.get("setup", [])) <= 12, "at most 12 setup steps")
    for step in entry.get("setup", []):
        need(words(step, "a setup step"), "a setup step is empty")
    env = entry.get("env", {})
    need(isinstance(env, dict) and all(isinstance(v, str) and re.fullmatch(r"[A-Za-z_]\w*", k) and not k.startswith(("LD_", "FAKETIME"))
                                       for k, v in env.items()), "env is an object of names and strings")
    need(isinstance(entry.get("stdin", ""), str), "stdin is a string")
    says = entry.get("says", "")
    need(isinstance(says, str) and 20 <= len(says) <= 240 and "\n" not in says,
         "says must be one line of 20 to 240 characters: what a person sees here")


def check_shape(piece, entry):
    """Everything about a switch that can be said without running it."""
    check_scene(entry, {"before", "switch", "rest", "instead", "calm"})
    before, rest = words(entry.get("before", []), "before"), words(entry.get("rest", []), "rest")
    need(not before or piece["command"][0] in IN_ORDER, "the switch comes first; before is only for commands whose words have an order")
    need("--" not in before, "after -- a word is no switch")
    switch = words(entry.get("switch"), "switch", 4)
    need(switch, "switch is empty")
    first, name = switch[0], next((n for n in piece["names"] if switch[0] == n or switch[0].startswith(n + "=")
                                   or (len(n) == 2 and not switch[0].startswith("--") and switch[0].startswith(n))), None)
    if piece["names"][0] == "-#" and re.fullmatch("-[0-9]", first):
        name = first
    need(name, f"switch must begin with one of {piece['names']}")
    valued = len(switch) > 1 or first != name
    need(not valued or first.startswith(name + "=") or piece["value"] or len(switch) > 1,
         f"the manual gives {name} no value")
    need(len(switch) == 1 or not piece["value"].startswith("["), f"write the value as part of the word: {name}VALUE or {name}=VALUE")
    need(all(not w.startswith("-") or re.fullmatch(r"-\d.*|-", w) for w in switch[1:]), "a value that begins with - belongs into rest")
    instead = words(entry.get("instead", []), "instead", 3)
    need(not instead or (instead[0].startswith("-") and instead[0] not in piece["names"]), "instead must be another switch")
    return before, switch, instead, rest


VALUE = (ast.Constant, ast.Name, ast.Attribute, ast.Tuple, ast.List, ast.Dict, ast.Set, ast.Lambda, ast.UnaryOp, ast.BinOp, ast.Slice, ast.Subscript,
         ast.expr_context, ast.operator, ast.unaryop)
PEEK = re.compile(r"_getframe|currentframe|\b[fg]i?_code\b|__code__|orig_argv|__switch__|get_objects|get_referrers|code\.json|settrace|setprofile")


def cut(piece, code):
    """(program with a guarded call, the same without the argument, plain text without it, place of the argument)"""
    name, call = piece["names"][0], piece["command"][0]
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError) as problem:
        raise Refused(f"the code is no Python program: {problem}") from None
    need(not PEEK.search(code), "the code may not look at its own text or at the interpreter from inside")
    found = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and any(k.arg == name for k in node.keywords)
             and (node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")) == call.rsplit(".", 1)[-1]]
    need(len(found) == 1, f"the code must hold exactly one call of {call} with {name}=..., written with these names; there are {len(found)}")
    node = found[0]
    word = next(k for k in node.keywords if k.arg == name)
    for part in ast.walk(word.value):
        inner = isinstance(word.value, ast.Lambda)
        need(inner or isinstance(part, VALUE), f"write {name}= with a plain value or a name; compute it in a line before, so that both runs do it")
    raw = code.encode()
    starts = [0]
    for line in raw.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))

    def begin(x):
        return starts[x.lineno - 1] + x.col_offset

    def end(x):
        return starts[x.end_lineno - 1] + x.end_col_offset
    others = sorted((x for x in [*node.args, *node.keywords] if x is not word), key=begin)
    earlier, later = [x for x in others if begin(x) < begin(word)], [x for x in others if begin(x) > begin(word)]
    first, last = (end(earlier[-1]), end(word)) if earlier else (begin(word), begin(later[0]) if later else end(word))

    def guard(text):
        return text[:begin(node.func)] + b"__switch__(" + text[begin(node.func):end(node.func)] + b")" + text[end(node.func):]
    without = raw[:first] + raw[last:]
    try:
        plain = ast.dump(ast.parse(without))
    except SyntaxError:
        plain = ""
    node.keywords.remove(word)
    need(plain == ast.dump(tree), "the argument cannot be cut out cleanly; write the call without extra brackets around its arguments")
    return guard(raw).decode(), guard(without).decode(), without.decode(), [len(raw[:begin(word)].decode()), len(raw[:end(word)].decode())]


def judge(piece, entry):
    """{with, without, effect, commands} or Refused, with a reason that helps."""
    return judge_argument(piece, entry) if piece.get("kind") == "python" else judge_switch(piece, entry)


def judge_argument(piece, entry):
    """The same Python program once with one argument of one call and once without it."""
    check_scene(entry, {"code"})
    need(isinstance(entry.get("code"), str), "code must be the text of a Python program")
    with_, without, plain, mark = cut(piece, entry["code"])
    scene = entry | {"code": piece["command"][0]}

    def see(code, later=False):
        result = sandbox.run(scene, [code], later)
        need("problem" not in result, result.get("problem"))
        seen = view(result)
        words = seen["err"].get("text", "")
        need(not (seen["exit"] == 97 and "SWITCHBOARD" in words), words.replace("SWITCHBOARD: ", ""))
        need(not seen["exit"], ("with" if code == with_ else "without") + " the argument the program ends with an error. If that is the effect, "
             "catch it and print it. It said: " + words[-400:])
        return seen
    one, other = both(lambda: see(with_), lambda: see(without))
    result = conclude(one, other, lambda: both(lambda: see(with_, True), lambda: see(without, True)))
    return result | {"commands": [[entry["code"]], [plain]], "mark": mark, "instead": []}


def both(one, other):
    """Two runs at the same time."""
    with ThreadPoolExecutor(1) as beside:
        second = beside.submit(other)
        return one(), second.result()


def conclude(one, other, again):
    """What both kinds of experiment have in common: it differs, is small enough and stays the same."""
    differs = effect(one, other)
    if not differs:
        raise Refused("no difference: both runs show the same. " + brief(one))
    small = [seen | {"files": {n: e for n, e in seen["files"].items() if there["files"].get(n) != e}} for seen, there in ((one, other), (other, one))]
    for seen in small:
        size = len(json.dumps({k: v for k, v in seen.items() if k != "files"} | {"f": [{k: v for k, v in e.items() if k != "picture"} for e in seen["files"].values()]}, ensure_ascii=False))
        need(size <= MOST_SHOWN or "picture" in seen["out"], f"too much to look at: output and changed files of a run have {size} characters, the most is {MOST_SHOWN}")
        need(not tells_time(seen), "a run shows today's date or time, so nobody could repeat it. Use fixed dates")
    need(again() == (one, other), "the result changes from one run to the next, by chance or by the clock")
    return {"with": small[0], "without": small[1], "effect": differs}


def judge_switch(piece, entry):
    """The same command once with a switch and once without it."""
    before, switch, instead, rest = check_shape(piece, entry)
    base = piece["command"] + before
    with_, plain, without = base + switch + rest, base + rest, base + instead + rest

    def see(argv, scene=entry, later=False):
        result = sandbox.run(scene, argv, later)
        need("problem" not in result, result.get("problem"))
        return view(result)

    one, other = both(lambda: see(with_), lambda: see(without))
    need(not misused(one), "with the switch the command does not understand its words: " + one["err"].get("text", "")[:300])
    if instead:
        bare = see(plain)
        need(misused(bare) or fails(bare), "instead is only for a command that cannot run without such a switch; leave it out here")
    need(not misused(other), "without the switch the command does not understand its words, so nothing is compared; "
         "name another switch in instead. It said: " + (other["err"].get("text", "") or other["out"].get("text", ""))[:200])
    if len(switch) > 1 and not piece["value"]:
        need(see(base + switch[:1] + rest + switch[1:]) != one, f"{switch[1]} is not a value of {switch[0]}; put it into rest")
    result = conclude(one, other, lambda: both(lambda: see(with_, later=True), lambda: see(without, later=True)))
    if fails(one):
        need(entry.get("calm"), "with the switch the command fails. If that is its effect, add calm: files in which the same command "
             "succeeds, so that it is no mistake in the words. It said: " + one["err"].get("text", "")[:300])
        names = {item["name"] for item in entry["calm"]}
        quiet = entry | {"files": [f for f in entry.get("files", []) if f["name"] not in names] + entry["calm"]}
        need(not see(with_, quiet)["exit"], "in the calm scene the command with the switch fails too")
    return result | {"commands": [with_, without], "mark": [len(base), len(base) + len(switch)],
                     "instead": list(range(len(base), len(base) + len(instead)))}


def brief(seen, most=600):
    """A run in a few lines, for an agent that wants to know what happened."""
    seen = {"files": {}} | seen
    lines = [f"exit {seen['exit']}"]
    for key, label in (("out", "printed"), ("err", "errors")):
        if seen[key] != {"text": ""}:
            lines.append(f"{label}: " + (seen[key]["text"] if "text" in seen[key] else json.dumps(seen[key]))[:most])
    for name, entry in list(seen["files"].items())[:12]:
        lines.append(f"file {name}: " + json.dumps({k: v[:300] if isinstance(v, str) else v for k, v in entry.items() if k != "picture"}, ensure_ascii=False))
    return "; ".join(lines)
