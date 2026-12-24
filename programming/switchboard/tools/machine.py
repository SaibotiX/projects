"""The plain program: tries each switch on one rich stock scene with many ordinary command lines.

What it can show is given away with the first block and is no work for an agent.
    python3 tools/machine.py RAW.json OUT.jsonl [processes] [packages]"""
import functools
import json
import multiprocessing
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from switchboard import judge, sandbox

TEXT = "banana 10  red\napple 9\tgreen\n\nApple 9\tgreen\ncherry 100 dark red  \nbanana 10  red\nfig -3 1.5e3 caf\xe9\n"
FILES = [
    {"name": "a.txt", "text": TEXT},
    {"name": "b.txt", "text": TEXT.replace("cherry", "Cherry").replace("fig", "kiwi 7\nfig")},
    {"name": "sorted.txt", "text": "a 1\nb 2\nb 2\nc 3\n"},
    {"name": "d/one.txt", "text": "one\n"}, {"name": "d/.hidden", "text": "hidden\n"}, {"name": "d/sub/two.c", "text": "int two;\n"},
    {"name": "e/one.txt", "text": "ONE\n"}, {"name": "link", "link": "a.txt"}, {"name": "empty", "text": ""},
    {"name": "x.c", "text": "#include <stdio.h>\n#define N 3\nstatic int unused;\nint f(int a, int b) { if (a = b) return a / N; }\n"
     "int main(void) { unsigned u = -1; int i; for (i = 0; i < u; i++) f(i, N); printf(\"%d\\n\", u); return 0; }\n"},
    {"name": "x.cpp", "text": "struct A { virtual void f(); int x; };\nint main() { A *a = 0; int y = 3.5; return a == NULL; }\n"},
    {"name": "x.json", "text": '{"b": [1, 2, {"c": null}], "a": "h\xe9llo", "n": 1.50}\n'},
    {"name": "x.xml", "text": '<?xml version="1.0"?>\n<r><a k="1">one</a><b/><a k="2"> two </a><!-- note --></r>\n'},
    {"name": "x.html", "text": "<html><head><title>T</title></head><body><p>Hello <b>you</b><p>more<br></body></html>\n"},
    {"name": "x.csv", "text": "name,n,k\nann,3,x\nbob,1,y\ncid,2,x\n"}, {"name": "x.md", "text": "# Title\n\n* one\n* two\n\n**bold** text\n"},
    {"name": "x.sh", "text": "echo $1 $undefined\nfalse\necho end\n"}, {"name": "x.pl", "text": "my $x; print \"a\" . $x . \"\\n\"; while(<>){print}\n"},
    {"name": "x.py", "text": "import sys\nassert 1 == 2\nprint(sys.argv)\n"}, {"name": "x.awk", "text": "{ print NR, $1 }\n"},
    {"name": "x.dot", "text": "digraph g { a -> b; b -> c; a -> c [label=x]; }\n"}, {"name": "x.m4", "text": "define(`x', `y')x $1\n"},
    {"name": "x.ppm", "text": "P3\n4 3\n255\n" + " ".join(str(i * 37 % 256) for i in range(36)) + "\n"},
    {"name": "x.pgm", "text": "P2\n4 3\n255\n" + " ".join(str(i * 53 % 256) for i in range(12)) + "\n"},
    {"name": "x.pbm", "text": "P1\n4 3\n0 1 0 1\n1 1 0 0\n0 0 0 1\n"},
    {"name": "x.ps", "text": "%!PS\n/Helvetica findfont 20 scalefont setfont 50 50 moveto (Hi) show showpage\n"},
    {"name": "x.sql", "text": "create table t(a,b); insert into t values(1,'x'),(2,null); select * from t;\n"},
    {"name": "x.po", "text": 'msgid ""\nmsgstr "Content-Type: text/plain; charset=UTF-8\\n"\n\n#: x.c:1\nmsgid "one"\nmsgstr "eins"\n\n#, fuzzy\nmsgid "two"\nmsgstr "zwei"\n'},
    {"name": "x.1", "text": ".TH X 1\n.SH NAME\nx \\- a thing\n.SH TEXT\n.B bold\nand more\n"},
    {"name": "Makefile", "text": "all: out\nout: a.txt\n\t@echo making; cp a.txt out\nbad:\n\tfalse\n"},
    {"name": "x.diff", "text": "--- a.txt\n+++ a.txt\n@@ -1,2 +1,2 @@\n-banana 10  red\n+banana 11  red\n apple 9\tgreen\n"}]
SETUP = [["sh", "-c", "tar cf x.tar a.txt d; gzip -k a.txt; bzip2 -k a.txt; xz -k a.txt; zstd -q a.txt; zip -qrX x.zip a.txt d; "
          "gcc -c x.c -o x.o; ar rc x.a x.o; gcc x.o -o prog; convert x.ppm x.png; convert x.ppm x.gif; convert x.ppm x.jpg; "
          "gs -q -dNOPAUSE -dBATCH -sDEVICE=pdfwrite -sOutputFile=x.pdf x.ps; msgfmt -o x.mo x.po; true"]]
GIT = [["sh", "-c", "git init -q -b main; git add a.txt d x.c; git commit -qm first; git tag v1; git checkout -qb side; echo more >> a.txt; "
        "git commit -qam 'second on side'; git checkout -q main; echo other > new.txt; git add new.txt; git commit -qm third; "
        "echo changed >> x.c; echo staged >> d/one.txt; git add d/one.txt; true"]]
OPERANDS = [["a.txt", "b.txt", "sorted.txt"], ["a.txt", "x.diff"], ["--icsv", "--ojson", "sort", "-f", "name", "x.csv"], ["-o", "new", "x.o"],
            ["sum", "1"], ["add"], ["log"], ["x.ppm", "x.ppm"], ["x.o", "new"], ["e", "d"], [], ["a.txt"], ["a.txt", "b.txt"], ["d"], ["d", "e"], ["a.txt", "new"], ["d", "new"], ["an", "a.txt"], ["an", "a.txt", "b.txt"],
            ["-r", "an", "d", "a.txt"], ["a"], ["3"], ["1", "5"], ["hello", "world"], ["sorted.txt"], ["sorted.txt", "b.txt"], ["."],
            [".", "x.json"], ["{print $1}", "a.txt"], ["s/a/b/", "a.txt"], ["x.awk"], ["-f", "x.awk", "a.txt"], ["a-c", "A-C"], ["echo", "x"],
            ["cat"], ["-c", "echo $0 $1; false; echo $x", "y"], ["-e", "print 1"], ["-"], ["link"], ["empty"], ["%s\\n", "a", "b"],
            ["-cf", "new.tar", "d"], ["-tf", "x.tar"], ["-xf", "x.tar"], ["-S", "x.c", "-o", "-"], ["-c", "x.c"], ["x.c", "-o", "new"], ["-a", "x.o"], ["-d", "x.o"],
            ["new.zip", "a.txt"], ["x.zip"], ["HEAD"], ["main", "side"], ["side"], ["-m", "message"], ["v1"], ["new.git"], [".", "new.git"],
            ["cat", "x.csv"], ["--icsv", "--ojson", "cat", "x.csv"], ["el", "x.xml"], ["sel", "-t", "-v", "//a", "x.xml"], ["-in", "a.txt"], ["10"],
            ["x.gif", "new.gif"], ["x.png", "new.png"], ["x.pdf", "-"], ["x.ppm", "new.ppm"], ["x.ppm", "-resize", "2x2", "ppm:-"]] + [
            [f["name"]] for f in FILES if f["name"].startswith("x.")] + [["x." + e] for e in "tar a o png gif jpg pdf mo zip".split()] + [
            ["a.txt." + e] for e in ("gz", "bz2", "xz", "zst")] + [["prog"], ["-o", "-", "x.po"], ["x.ppm", "x.pgm"]]
STDIN = TEXT
GUESSES = {"num": ["2", "1", "10"], "file": ["a.txt", "new", "b.txt"], "dir": ["d", "new"], "str": ["a", "x", "%s"]}
NONE_SUCH = re.compile(r"(?i)(unrecogni[sz]ed|unknown|invalid|illegal|bad|unsupported|no such) (command[- ]line )?(option|switch|argument|flag)|"
                       r"not (recogni[sz]ed|a valid option|supported)|not valid for")
KINDS = {"num": "n num number count cols width size level bytes lines digits int integer depth jobs limit max min len length float percent factor",
         "file": "file filename path output input script program config log", "dir": "dir directory folder prefix"}


def values(switch):
    """Ways to write the switch, as a program can guess them from the manual."""
    name, value, words = switch["names"][0], switch["value"], switch["manual"]
    if name == "-#":
        return [["-1"], ["-9"]]
    if not value:
        return [[name]]
    bare = re.sub(r"[^a-z]", " ", value.lower()).split()
    kind = next((k for k, names in KINDS.items() if set(bare) & set(names.split())), None)
    named = re.findall(r"['\"\N{LEFT SINGLE QUOTATION MARK}\N{LEFT DOUBLE QUOTATION MARK}]([\w.+-]{1,20})['\"\N{RIGHT SINGLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}]", words)[:6] + [v for v in re.split(r"[|{},<>\[\]=]", value) if re.fullmatch(r"[a-z0-9]{2,12}", v)][:4]
    guesses = named + (GUESSES[kind] if kind else GUESSES["num"][:2] + GUESSES["file"][:2] + GUESSES["str"][:2])
    longest = next((n for n in switch["names"] if n.startswith("--")), None)
    ways = [[name]] if value.startswith("[") else []
    for guess in dict.fromkeys(guesses):
        if value.startswith("["):
            ways.append([longest + "=" + guess] if longest else [name + guess])
        else:
            ways.append([longest + "=" + guess] if longest else [name, guess])
    return ways[:5]


@functools.cache
def made():
    """What the setup makes: once for all commands."""
    return sandbox.run({"files": FILES, "setup": SETUP}, ["true"])["files"]


def ready(scene):
    """The scene with the results of its setup as files, so that it need not be made each time."""
    if scene["setup"] is GIT:
        return scene
    have = {item["name"] for item in FILES}
    files = FILES + [{"name": name, "base64": entry["data"], "mode": "755" if "x" in entry["mode"] else "644"}
                     for name, entry in made().items() if name not in have and "data" in entry and entry["size"] <= 20000]
    return scene | {"files": files, "setup": []}


def command_of(group):
    """Works through all switches of one command; yields one result for each."""
    command = group[0]["command"]
    if command[0] in ("firefox", "fakechroot"):
        return []
    scene = {"files": FILES, "setup": GIT if command[0] == "git" else SETUP, "stdin": STDIN, "patience": 1}
    scene = ready(scene)
    plain = sandbox.run(scene, [command + o for o in OPERANDS])
    if isinstance(plain, dict):
        return [{"command": command, "error": plain["problem"]}]
    works = []
    for operands, result in zip(OPERANDS, plain):
        if "problem" in result:
            continue
        seen = judge.view(result)
        if not judge.misused(seen) and not judge.fails(seen):
            works.append((operands, seen))
    # different kinds of result first: one of each look, then the rest
    looks, first, rest = set(), [], []
    for operands, seen in works:
        key = json.dumps([seen["out"], sorted(seen["files"])])
        (rest if key in looks else first).append((operands, seen))
        looks.add(key)
    works = (first + rest)[:6] or [(o, None) for o in ([], ["a.txt"], ["x.c"])]
    results = []
    every = [[(way, operands, seen) for way in values(switch) for operands, seen in works] for switch in group]
    whole = sandbox.run(scene, [command + way + operands for tries in every for way, operands, _ in tries])
    hopes = []                                  # for each switch the command lines that seem to show it
    for switch, tries in zip(group, every):
        got = whole
        if isinstance(whole, list):
            got, whole = whole[:len(tries)], whole[len(tries):]
        result = {"command": command, "name": switch["names"][0], "state": "none such"}
        results.append(result)
        hopes.append([])
        if isinstance(got, dict):
            result |= {"error": got["problem"], "state": "open"}
            continue
        for (way, operands, seen), one in zip(tries, got):
            if "problem" in one:
                result["state"] = "open"
                continue
            one = judge.view(one)
            if judge.misused(one):
                if not NONE_SUCH.search(one["err"].get("text", "") + one["out"].get("text", "")):
                    result["state"] = "open"
                continue
            result["state"] = "open"
            if seen and not judge.fails(one) and judge.effect(one, seen) and not judge.tells_time(one):
                hopes[-1].append((way, operands, one))
    for turn in range(3):                       # the same again with the clock ahead: is it no accident?
        ask = [(result, hope[turn]) for result, hope in zip(results, hopes) if result["state"] != "shown" and len(hope) > turn]
        again = sandbox.run(scene, [command + way + operands for _, (way, operands, _) in ask], True) if ask else []
        for (result, (way, operands, one)), other in zip(ask, again if isinstance(again, list) else []):
            if "problem" not in other and judge.view(other) == one:
                result |= {"state": "shown", "switch": way, "rest": operands}
    return results


if __name__ == "__main__":
    groups = {}
    for item in json.load(open(sys.argv[1])):
        groups.setdefault(tuple(item["command"]), []).append(item)
    if len(sys.argv) > 4:
        groups = {k: v for k, v in groups.items() if v[0]["package"] in sys.argv[4].split(",")}
    if os.path.exists(sys.argv[2]):                     # goes on where it was stopped
        done = {(tuple(r["command"]), r.get("name")) for r in map(json.loads, open(sys.argv[2]))}
        groups = {k: [i for i in v if (k, i["names"][0]) not in done] for k, v in groups.items()}
    pieces = [g[i:i + 40] for g in groups.values() if g for i in range(0, len(g), 48)]
    random.Random(1).shuffle(pieces)
    made()
    with multiprocessing.Pool(int(sys.argv[3])) as pool, open(sys.argv[2], "a") as out:
        for results in pool.imap_unordered(command_of, pieces):
            for result in results:
                out.write(json.dumps(result) + "\n")
            out.flush()
