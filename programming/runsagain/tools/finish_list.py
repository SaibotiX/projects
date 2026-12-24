"""Makes list.jsonl.xz and texts.db out of what make_list.py tried.

    python3 tools/finish_list.py OUT/tried.db [again | shake]

"again" lets the script try once more what did not wake, after a change of the kit; "shake" what did.
"""

import hashlib
import json
import lzma
import re
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from runsagain.pieces import text_hash  # noqa: E402
from runsagain.wake import wake  # noqa: E402

GONE = re.compile(r"fatal error: '(X11|Xm|Xaw|xview|gtk|gdk|glib|gnome|kde|q\w+\.h|SDL|GL/|vga|allegro|asm|linux|net/|netinet|netdb|arpa|rpc|"
                  r"pthread|sys/(io|perm|kd|vt|soundcard|socket|un|ipc|shm|msg|sem|ptrace|mount|swap)|security|shadow|nlist|kvm|pcap|resolv|"
                  r"svga|libpq|mysql|forms\.h|tcl|tk\.h|motif|dos\.h|conio|windows|gd\.h|png\.h|jpeglib|tiff)", re.I)
SOCKETS = re.compile(r"undefined symbol: (socket|bind|connect|gethostbyname|listen|accept|XOpenDisplay|getservbyname)\b")
LOST = re.compile(r"no such file|cannot open|can't open|could not open|unable to open|can't find|cannot find|not found", re.I)
# These start, but whoever played them found that they need more than the script can do.
PLAYED = {"bsd/backgammon", "bsd/ching", "bsd/factor", "debian/petris", "debian/wwl", "ibiblio/block", "ibiblio/dcalc"}
# Scenes of forced sex: nothing to put before people who only wanted to play.
UNFIT = {"bsd/battlestar"}
WOKEN = {d["piece"] for d in json.loads((HERE / "woken.json").read_text())}      # and these need nothing more
FIRST = {"games": 0, "toys": 0, "pictures": 1, "numbers": 2, "words": 2, "languages": 3, "odd tools": 4}


def from_manual(files):
    """What a program is, from the first lines of its manual page: "rain \\- animated raindrops"."""
    for path in sorted(files):
        if re.search(r"\.[1-8]$", path):
            m = re.search(r"^\.S[Hh] \"?NAME\"?\s*\n(?:\.\w\w \S+\s*\n)?(?:.*?\\?-|\.Nd)\s*(.+)", files[path], re.M)
            if m:
                return re.sub(r"\\f.|\\", "", m[1]).strip().strip('"')[:300]
    return ""


def main(tried, again=""):
    db, count = sqlite3.connect(tried), Counter()
    rows = [(json.loads(a), b) for a, b in db.execute("select about, files from tried order by id")]
    if again:
        def once_more(row):
            a, blob = row
            if (a["state"] == "awake") != (again == "shake") or GONE.search(a["script_says"]):
                return row
            files = {p: b.encode("latin-1") for p, b in json.loads(lzma.decompress(blob)).items()}
            try:
                state, recipe, made, words = wake(files, a["name"])
            except Exception as e:
                return row
            return a | {"state": state, "recipe": recipe, "made": {q: b.decode("latin-1") for q, b in made.items()}, "script_says": words[:8000]}, blob
        with ThreadPoolExecutor(2) as pool:
            rows = list(pool.map(once_more, rows))
        for a, _ in rows:
            db.execute("update tried set about = ? where id = ?", (json.dumps(a), a["id"]))
        db.commit()
    seen, lines = set(), []
    texts = HERE / "texts.db"
    texts.unlink(missing_ok=True)
    out = sqlite3.connect(texts)
    out.execute("create table texts(id text primary key, text blob)")
    for a, blob in rows:
        files = json.loads(lzma.decompress(blob))
        if GONE.search(a["script_says"]) or SOCKETS.search(a["script_says"]):
            count["left out later: asks for a window system, a network or a device after all"] += 1
            continue
        if a["id"] in UNFIT:
            count["left out later: not fit to be shown"] += 1
            continue
        core = hashlib.sha256("".join(sorted(b for p, b in files.items() if p.endswith(".c"))).encode()).hexdigest()
        if core in seen:
            count["left out later: the same text twice"] += 1
            continue
        seen.add(core)
        mine = a["id"] not in WOKEN and (a["state"] != "awake" or a["id"] in PLAYED or bool(LOST.search(a["script_says"])))
        count["asleep, for the mine" if mine and a["state"] != "awake" else "wakes, but misses files or fails when played, for the mine" if mine else "woken by the script"] += 1
        every = files | a["made"]
        line = {"id": a["id"], "name": a["name"], "year": a["year"], "shelf": a["shelf"], "lines": a["lines"], "licence": a["licence"],
                "says": a["says"] or from_manual(files), "collection": a["collection"], "from": a["from"], "sha256": text_hash(every), "mine": mine}
        lines.append(line)
        stored = {"files": every, "made": sorted(a["made"]), "script_says": a["script_says"], "recipe": a["recipe"],
                  "licence_says": a["licence_says"], "author": a["author"]}
        out.execute("insert into texts values(?,?)", (a["id"], lzma.compress(json.dumps(stored).encode())))
    out.commit()
    out.execute("vacuum")
    lines.sort(key=lambda d: (FIRST[d["shelf"]], d["sha256"]))
    (HERE / "list.jsonl.xz").write_bytes(lzma.compress("".join(json.dumps(d, sort_keys=True) + "\n" for d in lines).encode()))
    print(json.dumps(dict(count), indent=1))
    print("for the mine by shelf:", dict(Counter(d["shelf"] for d in lines if d["mine"])))
    print("by collection:", dict(Counter(d["collection"].split()[0] for d in lines if d["mine"])), "lines of C:", sum(d["lines"] for d in lines if d["mine"]))


if __name__ == "__main__":
    main(*sys.argv[1:])
