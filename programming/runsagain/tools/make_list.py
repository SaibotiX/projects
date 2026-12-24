"""Reads the downloaded archives, checks licences, sorts out what can never run in a browser, lets the
plain script try the rest, and writes texts.db and list.txt.

    python3 tools/make_list.py OUT DEBIAN_FOLDER IBIBLIO_FOLDER BSD_FOLDER

Can be stopped and started again: what was tried is kept in OUT/tried.db.
"""

import gzip
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import tarfile
import io
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from runsagain.wake import ASIDE, mains, wake  # noqa: E402

LARGEST, MOST = 6 << 20, 1200           # bytes and files of one program
HARD = re.compile(rb'^[ \t]*#[ \t]*include[ \t]*[<"](X11/|Xm/|Xaw|gtk|gdk|glade|gnome|q[a-z]+\.h>|kde|SDL|GL/|GLES|vga|vgagl|allegro|'
                  rb'linux/|asm/|machine/|sys/(io|perm|kd|vt|soundcard|socket|un|ipc|shm|msg|sem|ptrace|mount|swap|reboot|statfs|vfs|'
                  rb'conf|dk|user|proc|mman|scsi|cdio|fbio|mtio)[./]|net/|netinet/|netdb|arpa/|rpc|pcap|libnet|resolv|scsi/|pthread|'
                  rb'nlist|kvm|security/|shadow|lastlog|dlfcn|dos\.h|conio\.h|windows\.h|graph\.h|bios\.h)', re.M | re.I)
LICENCES = [
    ("GPL", re.compile(r"GNU\s+(General\s+)?Public\s+Licen[sc]e|\bGPL\b|GNU\s+copyleft", re.I)),
    ("BSD", re.compile(r"Redistribution\s+and\s+use\s+in\s+source\s+and\s+binary\s+forms|\bBSD(-style)?\s+licen[sc]e", re.I)),
    ("MIT", re.compile(r"Permission\s+is\s+hereby\s+granted,?\s+free\s+of\s+charge|to\s+use,\s+copy,\s+modify,?\s+(and|&)\s+distribute"
                       r"|to\s+copy,\s+(modify|use)[^.]{0,80}distribute", re.I)),
    ("public domain", re.compile(r"public\s+domain", re.I)),
    ("Artistic", re.compile(r"Artistic\s+Licen[sc]e|Perl\s+Artistic", re.I)),
]
NO = re.compile(r"(for|any)\s+non-?\s*(commercial|profit)|not\s+be\s+(sold|used\s+for\s+(commercial|profit))|"
                r"(without|no)\s+(commercial|profit)|not[^.]{0,40}for\s+(profit|commercial)|may\s+not\s+be\s+(sold|modified|changed)", re.I)
SHELF = {"games": "games", "interpreters": "languages", "devel": "languages", "math": "numbers", "science": "numbers",
         "electronics": "numbers", "hamradio": "numbers", "text": "words", "editors": "words", "tex": "words", "doc": "words",
         "graphics": "pictures", "misc": "odd tools"}


def plain_name(path):
    return re.sub(r"^\./", "", path)


def unpack(body):
    """Files of a packed archive that nobody else looks at. Raises on anything odd."""
    if body[:2] == b"\x1f\x9d":         # compress, from before gzip
        body = subprocess.run(["/usr/bin/gzip", "-dc"], input=body, capture_output=True, check=True, timeout=30).stdout
    files, all_of_it = {}, 0
    with tarfile.open(fileobj=io.BytesIO(body)) as t:
        for m in t:
            if not m.isfile():
                continue
            all_of_it += m.size
            if all_of_it > LARGEST or len(files) >= MOST:
                raise ValueError("too large")
            files[plain_name(m.name)] = (t.extractfile(m).read(), m.mtime)
    tops = {p.split("/")[0] for p in files}
    if len(tops) == 1 and all("/" in p for p in files):
        files = {p.split("/", 1)[1]: v for p, v in files.items()}
    return files


def text(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def patch_part(diff, name):
    """A file that the Debian patch adds, out of the patch."""
    m = re.search(r"^\+\+\+ [^\n]*/debian/" + re.escape(name) + r"\b[^\n]*\n(@@[^\n]*\n(?:\+[^\n]*\n)+)", diff, re.M)
    return "\n".join(line[1:] for line in m[1].splitlines()[1:]) if m else ""


def licence_of(words):
    return next((name for name, r in LICENCES if r.search(words)), "")


def year_of(files):
    """The year of the first copyright in the C text, or of the newest C file."""
    said = [int(y) for p, (b, _) in files.items() if p.endswith((".c", ".h")) or "read" in p.lower()
            for y in re.findall(rb"(?:copyright|\(c\))[^\n]{0,30}?\b(19[6-9]\d|200[0-5])\b", b, re.I)]
    import datetime
    dates = [datetime.datetime.fromtimestamp(t, datetime.UTC).year for p, (_, t) in files.items() if p.endswith(".c") and t > 0]
    dates = [d for d in dates if 1970 < d <= 2005]
    return min(said) if said else max(dates, default=0)


def debian(folder):
    for d in sorted(p for p in Path(folder).iterdir() if (p / "about.json").exists()):
        a = json.loads((d / "about.json").read_text())
        packed = [f for f in a["Files"] if re.search(r"\.tar\.(gz|bz2)$", f)]
        if not packed:
            continue
        body = (d / Path(packed[0]).name).read_bytes()
        diff = next((gzip.decompress((d / Path(f).name).read_bytes()).decode("latin-1") for f in a["Files"] if f.endswith(".diff.gz")), "")
        yield {"id": "debian/" + a["Package"], "name": a["Package"], "body": body, "diff": diff,
               "section": a["Section"].split("/")[-1], "from": f"https://archive.debian.org/debian/{a['Directory']}/{packed[0]}",
               "collection": f"Debian {a['Release']}"}


def ibiblio(folder):
    for d in sorted(p for p in Path(folder).iterdir() if (p / "about.json").exists()):
        a = json.loads((d / "about.json").read_text())
        where = a["Directory"]
        section = ("games" if where.startswith("games") else "math" if "math" in where or "science" in where else
                   "editors" if "editors" in where or "text" in where else "misc")
        def field(name):
            m = re.search(rf"^{name}:(.*(?:\n[ \t]+.*)*)", a["Entry"], re.I | re.M)
            return re.sub(r"\s+", " ", m[1]).strip() if m else ""
        yield {"id": "ibiblio/" + a["Package"], "name": a["Package"], "body": (d / a["Files"][0]).read_bytes(), "diff": "",
               "section": section, "from": f"https://www.ibiblio.org/pub/linux/{where}/{a['Files'][0]}", "policy": a["Policy"],
               "says": field("Description")[:400], "author": field("Author")[:120], "collection": "ibiblio Linux archive"}


def berkeley(folder):
    """The last release of Berkeley Unix: each folder is a program, with the licence in every file."""
    root = Path(folder) / "usr/src"
    for part, section in (("games", "games"), ("usr.bin", "misc")):
        for d in sorted(p for p in (root / part).iterdir() if p.is_dir()):
            files = {str(p.relative_to(d)): (p.read_bytes(), 0) for p in sorted(d.rglob("*")) if p.is_file()}
            c = [b for p, (b, _) in files.items() if p.endswith(".c")]
            if sum(len(b) for b, _ in files.values()) > LARGEST or not c:
                continue
            free = sum(b"Redistribution and use in source and binary forms" in b for b in c)
            page = next((text(b) for p, (b, _) in files.items() if re.search(r"\.[16]$", p)), "")
            says = re.search(r"^\.Nd (.*)", page, re.M)
            yield {"id": "bsd/" + d.name, "name": d.name, "files": files, "diff": "", "section": section,
                   "from": f"https://github.com/sergev/4.4BSD-Lite2/tree/50587b00e922225c62f1706266587f435898126d/usr/src/{part}/{d.name}",
                   "collection": "4.4BSD-Lite2", "licence": "BSD" if free == len(c) else "",
                   "says": says[1].strip().strip('"') if says else ""}


def look(p, count):
    """A record for the list, or None with the reason counted."""
    count["programs looked at"] += 1
    try:
        files = p.pop("files", None) or unpack(p["body"])
    except (tarfile.TarError, ValueError, OSError, EOFError, subprocess.SubprocessError):
        count["left out: too large or not readable"] += 1
        return None
    p.pop("body", None)
    diff = p.pop("diff")
    c, other = [f for f in files if f.endswith(".c")], [f for f in files if re.search(r"\.(cc|cpp|cxx|C|c\+\+|py|pl|pm|java|ml|hs|el|adb|f|pas|p|sh|tcl|rb)$", f)]
    if len(c) < max(1, len(other) / 2):
        count["left out: not written in C"] += 1
        return None
    size = {q: len(b) for q, (b, _) in files.items()}
    found = mains({q: b for q, (b, _) in files.items()}, p["name"])
    if not found:
        count["left out: a library, no program"] += 1
        return None
    heads = "\n".join(text(b[:6000]) for q, (b, _) in files.items() if q.endswith((".c", ".h")))
    papers = "\n".join(text(b[:40000]) for q, (b, _) in files.items() if re.search(r"copy|licen|read|gpl|\.1$|\.6$", q, re.I))
    words = patch_part(diff, "copyright")
    if "licence" not in p:
        native = next((text(b) for q, (b, _) in files.items() if q == "debian/copyright"), "")
        words = words or native
        p["licence"] = licence_of(words) if p["id"].startswith("debian") else licence_of(p["policy"]) and licence_of(heads + papers)
        if NO.search(words if p["id"].startswith("debian") else heads + papers) and p["licence"] != "GPL":
            p["licence"] = ""
    if not p["licence"]:
        count["left out: licence not clear"] += 1
        return None
    home = PurePosixPath(found[0]).parent
    near = [q for q in c if PurePosixPath(q).parent == home]
    hard = [q for q in near if HARD.search(files[q][0])]
    own = [q for q in files if q.endswith(".h") and PurePosixPath(q).parent == home and HARD.search(files[q][0])]
    if HARD.search(files[found[0]][0]) and len(hard) * 4 > len(near) or len(hard) * 3 > len(near) or own and len(hard) * 5 > len(near):
        count["left out: needs a network, a window system, a device or parts of Linux"] += 1
        return None
    p["year"] = year_of(files)
    p["licence_says"] = re.sub(r"[ \t]+\n", "\n", words).strip()[:3000]
    if not p.get("says"):
        m = re.search(r"^Description: (.*)\n((?: .*\n)*)", patch_part(diff, "control") + "\n", re.M) or \
            re.search(r"^Description: (.*)\n((?: .*\n)*)", text(files.get("debian/control", (b"", 0))[0]), re.M)
        p["says"] = re.sub(r"\s+", " ", m[1] + ". " + m[2]).strip()[:400] if m else ""
    if not p.get("author"):
        m = re.search(r"(?:upstream )?authors?(?:\(s\))?:?\s+(?:is\s+)?(\S.*)", words, re.I)
        p["author"] = re.sub(r"\s+", " ", m[1]).strip()[:120] if m else ""
    # The program itself, without what another system or the packager added.
    keep = {q: b for q, (b, _) in files.items() if not q.startswith("debian/") and
            not re.search(r"\.(o|a|so|exe|obj|gif|jpe?g|png|ps|pdf|dvi|gz|zip|Z|bz2|wav|au)$|(^|/)(CVS|RCS)/|configure$|config\.(guess|sub)$|aclocal\.m4$|texinfo\.tex$|ltmain\.sh$", q)}
    for q, b in keep.items():
        if q.endswith((".c", ".h")):
            keep[q] = b.replace(b"\r\n", b"\n").rstrip(b"\x1a")
    p["files"], p["main_guess"] = keep, found[0]
    p["lines"] = sum(b.count(b"\n") for q, b in keep.items() if q.endswith((".c", ".h", ".y")) and not ASIDE.search(q))
    p["shelf"] = SHELF.get(p["section"], "odd tools")
    if re.search(r"screen ?saver|\bfun\b|\btoy\b|amus|joke|animat|ascii art|banner|silly|christmas|\brain\b|worms", p["says"], re.I) and p["shelf"] != "games":
        p["shelf"] = "toys"
    return p


def main(out, deb, ib, bsd):
    out = Path(out)
    db = sqlite3.connect(out / "tried.db", check_same_thread=False)
    db.execute("create table if not exists tried(id text primary key, about text, files blob)")
    count, todo = Counter(), []
    done = {r[0] for r in db.execute("select id from tried")}

    def attempt(p):
        files = {q: b for q, b in p["files"].items()}
        try:
            state, recipe, made, words = wake(files, p["name"])
        except Exception as e:      # one odd archive must not stop the rest
            state, recipe, made, words = "asleep", None, {}, f"the script failed: {e!r}"[:300]
        return p | {"state": state, "recipe": recipe, "made": {q: b.decode("latin-1") for q, b in made.items()}, "script_says": words[:8000]}
    import lzma
    with ThreadPoolExecutor(int(sys.argv[5]) if len(sys.argv) > 5 else 1) as pool:
        def flush():
            for r in pool.map(attempt, todo):
                blob = lzma.compress(json.dumps({q: b.decode("latin-1") for q, b in r.pop("files").items()}).encode())
                db.execute("insert or replace into tried values(?,?,?)", (r["id"], json.dumps(r), blob))
                db.commit()
            todo.clear()
        for source in (berkeley(bsd), ibiblio(ib), debian(deb)):
            for p in source:
                if p["id"] in done:
                    count["done before"] += 1
                    continue
                r = look(p, count)
                if r:
                    count["can run in a browser: " + p["collection"].split()[0]] += 1
                    todo.append(r)
                if len(todo) >= 16:
                    flush()
                    print(dict(count), flush=True)
        flush()
    print(json.dumps(dict(count), indent=1))
    print(Counter(json.loads(r[0])["state"] for r in db.execute("select about from tried")))


if __name__ == "__main__":
    main(*sys.argv[1:5])
