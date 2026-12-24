"""The plain program for Python arguments. What it can show is given away and is no work for an agent.

    python3 tools/machine_python.py ARGUMENTS.json OUT.jsonl PROCESSES    ARGUMENTS as printed by arguments.py; goes on where it was stopped"""
import json
import multiprocessing
import os
import random
import subprocess
import sys

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HOME)
from switchboard import judge, sandbox

FIND = open(HOME + "/switchboard/runner.py").read()
FIND = "import builtins, importlib\n" + FIND[FIND.index("def find("):FIND.index("target, owner")]


def work(group):
    script = f"import sys, types\nm = types.ModuleType('runner_find')\nexec({FIND!r}, m.__dict__)\nsys.modules['runner_find'] = m\n" + open(HOME + "/tools/explore.py").read()
    items = [{"call": call, "names": {p["names"][0]: p["value"] for p in pieces}} for call, pieces in group]
    try:
        done = subprocess.run(sandbox.box() + ["/usr/bin/python3", "-B", "-c", script], input=json.dumps(items).encode(), capture_output=True, timeout=300)
    except subprocess.TimeoutExpired as late:
        done = late
    hopes = {}
    for line in (done.stdout or b"").decode("utf-8", "replace").splitlines():
        try:
            call, name, code = json.loads(line)
        except ValueError:
            continue
        hopes.setdefault((call, name), []).append(code)
    out = []
    for (call, name), codes in hopes.items():           # the site's own judge has the last word
        for code in codes[:2]:
            try:
                result = judge.judge({"kind": "python", "command": [call], "names": [name]}, {"code": code, "says": "found by a plain program that tries things"})
            except judge.Refused:
                continue
            out.append({"id": f"{call} {name}", **result})
            break
    shown = {entry["id"] for entry in out}
    return out + [{"id": i} for i in (f"{call} {p['names'][0]}" for call, pieces in group for p in pieces) if i not in shown]


if __name__ == "__main__":
    listed, _ = json.load(open(sys.argv[1]))
    calls = {}
    for piece in listed:
        calls.setdefault(piece["command"][0], []).append(piece)
    done = {json.loads(line)["id"].rsplit(" ", 1)[0] for line in open(sys.argv[2])} if os.path.exists(sys.argv[2]) else set()
    entries = [e for e in calls.items() if e[0] not in done]
    random.Random(1).shuffle(entries)
    groups = [entries[i:i + 8] for i in range(0, len(entries), 8)]
    with multiprocessing.Pool(int(sys.argv[3])) as pool, open(sys.argv[2], "a") as out:
        for results in pool.imap_unordered(work, groups):
            for result in results:
                out.write(json.dumps(result, ensure_ascii=False) + "\n")
            out.flush()
