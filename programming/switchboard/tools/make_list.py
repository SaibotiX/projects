"""Makes a shelf out of a raw list and what a plain program could show of it.

    python3 tools/make_list.py commands FOLDER MACHINE.jsonl
    python3 tools/make_list.py python FOLDER MODULE...        reads FOLDER/args_MODULE.json, FOLDER/mp_MODULE.jsonl"""
import hashlib
import json
import lzma
import os
import re
import shutil
import sys

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HOME + "/tools", HOME]
import build
import machine
import shelf
from switchboard import judge, sandbox
from switchboard.switches import render


ANYWAY = re.compile(r"^-+(h|help|help-all|usage|version|v?ersion|copyright|license)$|^-\\?$")      # says something about the program itself
KNOWN = "json re csv datetime collections itertools random textwrap pathlib shutil string math statistics pandas numpy".split()


def shelve(shelf, listed, given, manuals, folder):
    """Writes the four files of a shelf."""
    os.makedirs(f"{HOME}/shelves/{shelf}", exist_ok=True)
    for name, lines in (("list.jsonl", (json.dumps(i, sort_keys=True, ensure_ascii=False) + "\n" for i in listed)),
                        ("given.jsonl", (json.dumps(i, sort_keys=True, ensure_ascii=False) + "\n" for i in given)),
                        ("manuals.json", [json.dumps(manuals, ensure_ascii=False)])):
        with lzma.open(f"{HOME}/shelves/{shelf}/{name}.xz", "wt") as out:
            out.writelines(lines)
    shutil.copyfile(folder + f"/packages-{shelf}.txt", f"{HOME}/shelves/{shelf}/packages.txt")
    print(shelf, len({tuple(i["command"]) for i in listed}), "commands,", len(listed), "pieces,", sum(i["state"] == "open" for i in listed), "open")


def python(folder, *modules):
    listed, given, texts, seen = [], {}, {}, {}
    for module in modules:
        pieces, words = json.load(open(f"{folder}/args_{module}.json"))
        texts |= words
        for entry in map(json.loads, open(f"{folder}/mp_{module}.jsonl")):
            seen[entry["id"]] = entry
        listed += [p for p in pieces if f"{p['command'][0]} {p['names'][0]}" in seen]
    taken = {i["command"][0] for i in json.load(open(folder + "/raw.json"))}
    for piece in listed:
        call = piece["command"][0]
        entry = seen[f"{call} {piece['names'][0]}"]
        if call in taken:                                       # sum and zip are commands as well
            texts["builtins." + call] = texts[call]
            piece["command"] = ["builtins." + call]
            entry["id"] = f"builtins.{entry['id']}"
        piece["state"] = "given" if "with" in entry else "open"
        if "with" in entry:
            given[entry["id"]] = entry

    def order(piece):
        call = piece["command"][0]
        module = call.split(".")[0] if "." in call else ""
        tier = 0 if not module or module not in {p["package"] for p in listed} else 1 if module in KNOWN and call.count(".") < 3 else 2
        return tier, hashlib.sha256(call.encode()).hexdigest()
    names = {p["command"][0] for p in listed}
    shelve("python", sorted(listed, key=order), given.values(), {c: t for c, t in texts.items() if c in names}, folder)


def show(command, found):
    """The two runs of each switch the plain program showed, with the files that differ; small ones only."""
    scene = {"files": machine.FILES, "setup": machine.GIT if command[0] == "git" else machine.SETUP, "stdin": machine.STDIN}
    argvs = [command + r["switch"] + r["rest"] for r in found] + [command + r["rest"] for r in found]
    got = sandbox.run(scene, argvs)
    for i, result in enumerate(found):
        if isinstance(got, dict) or "problem" in got[i] or "problem" in got[i + len(found)]:
            continue
        one, other = judge.view(got[i]), judge.view(got[i + len(found)])
        effect = judge.effect(one, other)
        if not effect or judge.misused(one):
            continue
        for seen, there in ((one, other), (other, one)):
            seen["kept"] = {n: e for n, e in seen["files"].items() if there["files"].get(n) != e}
        for seen in (one, other):
            seen["files"] = seen.pop("kept")
        if max(len(json.dumps(s, ensure_ascii=False)) for s in (one, other)) <= judge.MOST_SHOWN:
            yield {"id": " ".join(command) + " " + result["name"], "with": one, "without": other, "effect": effect,
                   "commands": [argvs[i], argvs[i + len(found)]], "mark": [len(command), len(command) + len(result["switch"])]}


def commands(folder, results):
    raw = json.load(open(folder + "/raw.json"))
    state = {}
    for line in open(results):
        result = json.loads(line)
        if "name" in result:
            state[" ".join(result["command"]), result["name"]] = result
    groups = {}
    for item in raw:
        groups.setdefault(" ".join(item["command"]), []).append(item)
    rank = {name: i for i, name in enumerate(shelf.ranking(folder + "/idx/popcon.gz"))}
    order = sorted(groups, key=lambda c: (rank.get(groups[c][0]["package"], 10 ** 9), hashlib.sha256(c.encode()).hexdigest()))
    listed, given, counts = [], [], {}
    for command in order:
        found = [state[command, item["names"][0]] for item in groups[command] if state.get((command, item["names"][0]), {}).get("state") == "shown"]
        shown = {entry["id"]: entry for entry in (show(groups[command][0]["command"], found) if found else ())}
        given += shown.values()
        for item in groups[command]:
            name = item["names"][0]
            tried = state.get((command, name), {}).get("state")
            if tried in (None, "none such") or (tried == "open" and ANYWAY.search(name)):
                counts[f"left out, {tried}"] = counts.get(f"left out, {tried}", 0) + 1
                continue
            item["state"] = "given" if f"{command} {name}" in shown else "open"
            counts[item["state"]] = counts.get(item["state"], 0) + 1
            listed.append(item)
    index = shelf.packages(folder + "/idx/Packages.xz")
    pages = shelf.manuals({name: shelf.download(index[name], folder + "/debs") for name in {item["package"] for item in listed}})
    keep = {" ".join(item["command"]) for item in listed}
    shelve("commands", listed, given, {" ".join(c): render(s) for c, _, s in build.commands(pages) if " ".join(c) in keep}, folder)
    print(counts)


if __name__ == "__main__":
    {"commands": commands, "python": python}[sys.argv[1]](*sys.argv[2:])
