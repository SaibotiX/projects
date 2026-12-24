"""Downloads source packages of old Debian releases, the oldest release that has each one.

    python3 tools/get_debian.py FOLDER [LIMIT]

FOLDER gets Sources-RELEASE.gz and one folder for each package. One connection, with pauses. Every
file is compared with the MD5 sum in the release's own list. Nothing is unpacked here.
"""

import gzip
import hashlib
import http.client
import json
import re
import sys
import time
from pathlib import Path

HOST = "archive.debian.org"
RELEASES = "hamm slink potato woody sarge".split()     # July 1998 to June 2005
LARGEST = 500_000                                      # bytes, packed
SECTIONS = ("games misc text math editors science utils graphics electronics interpreters shells otherosfs "
            "embedded hamradio sound comm news mail devel admin net tex base").split()
# Packages that ask for these to be built cannot run in a terminal, or are not written in C.
OTHER = re.compile(r"\b(x-dev|xlib|libx|xfree|gtk|libgtk|qt|libqt|kde|gnome|libgnome|imlib|svga|libsvga|sdl|libsdl|tk8|"
                   r"tcl|python|perl|java|ruby|ocaml|ghc|apache|mysql|postgres|emacs|php|mesa|motif|lesstif|xaw|"
                   r"guile|gnat|g77|fpc|gpc|libwx|libfltk|allegro|libggi|zope|wine|kernel)", re.I)


def paragraphs(text):
    for part in text.split("\n\n"):
        fields, key = {}, None
        for line in part.splitlines():
            if line[:1] in " \t":
                fields[key] += "\n" + line.strip()
            elif ":" in line:
                key, value = line.split(":", 1)
                fields[key] = value.strip()
        if "Package" in fields:
            yield fields


class Host:
    def __init__(self):
        self.link = None

    def get(self, path):
        for attempt in range(4):
            try:
                self.link = self.link or http.client.HTTPSConnection(HOST, timeout=90)
                self.link.request("GET", path, headers={"User-Agent": "Mozilla/5.0"})
                r = self.link.getresponse()
                body = r.read()
                if r.status == 200:
                    return body
                if r.status in (403, 404):
                    raise FileNotFoundError(path)
            except (OSError, http.client.HTTPException) as e:
                if isinstance(e, FileNotFoundError):
                    raise
            self.link = None
            time.sleep(5 * (attempt + 1))
        raise ConnectionError(path)


def main(folder, limit=10 ** 9):
    host, folder, found = Host(), Path(folder), {}
    for release in RELEASES:
        file = folder / f"Sources-{release}.gz"
        if not file.exists():
            file.write_bytes(host.get(f"/debian/dists/{release}/main/source/Sources.gz"))
        for f in paragraphs(gzip.decompress(file.read_bytes()).decode("utf-8", "replace")):
            f["Release"] = release
            old = found.setdefault(f["Package"], f)
            old["Asks"] = old.get("Asks", "") + " " + f.get("Build-Depends", "")
    chosen = []
    for f in found.values():
        files = [line.split() for line in f["Files"].splitlines() if line.strip()]
        size = sum(int(x[1]) for x in files)
        if f.get("Section") in SECTIONS and size <= LARGEST and not OTHER.search(f["Asks"]):
            chosen.append((SECTIONS.index(f["Section"]), f["Package"], f, files))
    chosen.sort(key=lambda x: x[:2])
    print(len(found), "packages,", len(chosen), "chosen", flush=True)
    for n, (_, name, f, files) in enumerate(chosen[:int(limit)]):
        target = folder / name
        if (target / "about.json").exists():
            continue
        target.mkdir(exist_ok=True)
        try:
            for md5, _, file in files:
                body = host.get(f"/debian/{f['Directory']}/{file}")
                if hashlib.md5(body).hexdigest() != md5:
                    raise ValueError(f"{file} is not what the list says")
                (target / Path(file).name).write_bytes(body)
                time.sleep(0.15)
            keep = ("Package", "Version", "Section", "Release", "Directory", "Maintainer", "Asks")
            (target / "about.json").write_text(json.dumps(
                {k: f.get(k, "") for k in keep} | {"Files": [x[2] for x in files]}))
        except (FileNotFoundError, ConnectionError, ValueError) as e:
            print("left out:", name, repr(e), flush=True)
        if n % 100 == 0:
            print(n, name, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
