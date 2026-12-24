"""Downloads small free programs of the Linux archive at ibiblio whose own map entry names a licence.

    python3 tools/get_ibiblio.py FOLDER DEBIAN_FOLDER

The archive has a map entry (.lsm) beside most programs, with author, year and copying policy. Only
entries with a policy that allows changing and passing on are taken. What Debian has is left out.
One connection, one request every two seconds, as the site asks in its robots.txt.
"""

import gzip
import http.client
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

HOST, ROOT = "www.ibiblio.org", "/pub/linux/"
FOLDERS = re.compile(r"(games|utils|science|apps/(editors|math|reminder|misc|doctools|circuits|database|financial|ham)|"
                     r"system/(misc|status|shells))(/|$)")
FREE = re.compile(r"\bL?GPL|GNU (general )?(public|copyleft)|\bBSD\b|public[ -]domain|\bMIT\b|\bX11\b|artistic", re.I)
NOT_FREE = re.compile(r"non.?commercial|shareware|not.{0,20}(sell|sold|modif)|no charge|postcard|personal use|except", re.I)
PACKED = re.compile(r"(\.src|-src)?\.(tar\.gz|tgz|tar\.[Zz]|tar\.bz2)$")
BINARY = re.compile(r"\bbin\b|i[3-6]86|elf|static|a\.out", re.I)


def listing(text):
    where = ""
    for line in text.splitlines():
        if line.startswith("./") and line.endswith(":"):
            where = line[2:-1]
        elif line.startswith("-"):
            f = line.split(None, 8)
            if len(f) == 9:
                year = f[7] if f[7].isdigit() else "9999"
                yield where, f[8], int(f[4]), int(year)


def main(folder, debian):
    folder, link, last = Path(folder), None, 0

    def get(path):
        nonlocal link, last
        for attempt in range(4):
            time.sleep(max(0, 2 - (time.time() - last)))
            last = time.time()
            try:
                link = link or http.client.HTTPSConnection(HOST, timeout=90)
                link.request("GET", ROOT + quote(path), headers={"User-Agent": "Mozilla/5.0"})
                r = link.getresponse()
                body = r.read()
                if r.status == 200:
                    return body
                if r.status in (403, 404):
                    return None
            except (OSError, http.client.HTTPException):
                pass
            link = None
            time.sleep(10)
        return None
    index = folder / "ls-lR.gz"
    if not index.exists():
        index.write_bytes(get("ls-lR.gz"))
    files = {}
    for where, name, size, year in listing(gzip.decompress(index.read_bytes()).decode("latin-1")):
        if FOLDERS.match(where) and year <= 2005:
            files.setdefault(where, {})[name] = (size, year)
    known = {p.name.lower() for p in Path(debian).iterdir()}
    pairs = []
    for where, names in files.items():
        for lsm in names:
            if not lsm.lower().endswith(".lsm"):
                continue
            stem = re.split(r"[-_.]?v?\d|\.lsm|[-_.]src", lsm.lower())[0]
            fit = [n for n in names if PACKED.search(n) and not BINARY.search(n) and stem and
                   n.lower().startswith(stem) and names[n][0] <= 500_000]
            if fit and stem not in known:
                pairs.append((not where.startswith("games"), where, stem, lsm, sorted(fit)[-1]))
    print(len(pairs), "programs with a map entry", flush=True)
    for n, (_, where, stem, lsm, packed) in enumerate(sorted(pairs)):
        target = folder / (where.replace("/", "+") + "+" + stem)
        if (target / "about.json").exists():
            continue
        entry = (get(f"{where}/{lsm}") or b"").decode("latin-1")
        policy = re.search(r"^Copying-policy:(.*(?:\n[ \t].*)*)", entry, re.I | re.M)
        policy = re.sub(r"\s+", " ", policy[1]).strip() if policy else ""
        if not FREE.search(policy) or NOT_FREE.search(policy):
            continue
        body = get(f"{where}/{packed}")
        if body:
            target.mkdir(exist_ok=True)
            (target / packed).write_bytes(body)
            (target / "about.json").write_text(json.dumps(
                {"Package": stem, "Entry": entry, "Policy": policy, "Files": [packed], "Directory": where}))
        if n % 50 == 0:
            print(n, where, stem, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
