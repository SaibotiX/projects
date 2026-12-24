"""Builds the root of the sandbox and the raw list of switches from the packages in shelf.txt.

    python3 tools/build.py FOLDER          downloads to FOLDER; writes root/, FOLDER/raw.json, FOLDER/packages-*.txt
    python3 tools/build.py FOLDER list     only the list, from what is there"""
import json
import os
import re
import sys

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HOME + "/tools", HOME]
import shelf
from switchboard.switches import marked, switches

FIRST = ["ls", "sha256sum", "gzip", "xz", "magick", "compare", "composite", "identify", "montage", "git log", "git diff", "git merge", "git commit"]
# Sisters of magick with the same switches, and commands that need a screen, a printer or a network.
NOT = {"dir", "vdir", "patchwork", "osage", "convert", "mogrify", "import", "animate", "display", "conjure", "stream", "magick-script", "xzless", "bzless", "bzmore", "zless", "zmore",
       "git daemon", "git gui", "git citool", "git instaweb", "git send-email", "git imap-send", "git http-fetch", "git http-push",
       "git http-backend", "git cvsserver", "git cvsimport", "git cvsexportcommit", "git svn", "git p4", "git archimport", "gitk", "gitweb",
       "openssl s_client", "openssl s_server", "openssl s_time", "openssl ocsp", "openssl cmp", "openssl engine", "openssl speed"}


# Drawing on a screen and compiling for it: large, and no command here needs them.
NEVER = {"libllvm19", "mesa-libgallium", "libz3-4", "libgl1-mesa-dri"}


def commands(manuals):
    have = {name for part in ("bin", "games") for name in os.listdir(f"{HOME}/root/usr/{part}")}
    for page, (package, source) in manuals.items():
        head, _, tail = page.partition("-")
        command = [page] if page in have else [head, tail] if tail and head in ("git", "openssl") else None
        if command and " ".join(command) not in NOT:
            yield command, package, source


def main(folder, only_list=False):
    index = shelf.packages(folder + "/idx/Packages.xz")
    wanted = open(HOME + "/tools/shelf.txt").read().split()
    names = shelf.closure(wanted + ["libc-bin", "base-files"], index, NEVER)
    more = [n for n in shelf.closure(open(HOME + "/tools/shelf-python.txt").read().split(), index, NEVER) if n not in names]
    os.makedirs(folder + "/debs", exist_ok=True)
    debs = {name: shelf.download(index[name], folder + "/debs") for name in names + more}
    if not only_list:
        shelf.unpack(debs, HOME + "/root")
        shelf.finish(HOME + "/root")
    for part, content in (("commands", names), ("python", names + more)):
        with open(f"{folder}/packages-{part}.txt", "w") as out:
            out.writelines(f"{index[name]['Filename']} {index[name]['SHA256']}\n" for name in content)
    found, seen, told = [], set(), set()
    pages = commands(shelf.manuals({name: debs[name] for name in names if name in wanted}))
    order = {name: i for i, name in enumerate(FIRST)}
    for command, package, source in sorted(pages, key=lambda p: (order.get(" ".join(p[0]), 99), p[0])):
        for item in switches(marked(source)):
            key, text = (tuple(command), item["names"][0]), (command[0] if len(command) > 1 else package, *item["names"], item["manual"])
            if key not in seen and text not in told:
                seen.add(key)
                told.add(text)
                found.append({"command": command, "package": package, **item})
    with open(folder + "/raw.json", "w") as out:
        json.dump(found, out, indent=0, ensure_ascii=False)
    print(len(names), "packages,", len({tuple(f["command"]) for f in found}), "commands,", len(found), "switches")


if __name__ == "__main__":
    main(sys.argv[1], len(sys.argv) > 2)
