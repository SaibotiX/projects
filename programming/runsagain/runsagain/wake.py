"""The plain script: what can be done to old text without understanding it.

It writes a config.h where the old configure script would have, guesses which files make the program,
and tries. What wakes up this way does not go into the mine. The rest goes in together with what the
script made, so that nobody has to do this part.
"""

import re
import tempfile
from functools import cache
from pathlib import Path, PurePosixPath

from .build import Refused, build, read_recipe
from .kit import KIT
from .machine import LIB, play
from .repair import monkeys, sha256
from .room import Broken, run

ASIDE = re.compile(r"(^|/)(tests?|examples?|samples?|demos?|contrib|win(32|dows)?|msdos|dos|os2|vms|amiga|atari|mac|beos|doc|"
                   r"debian|old|x11|gtk|intl)(/|$)", re.I)
MAIN = re.compile(r"^[ \t]*(?:(?:extern|int|void|static|register)[ \t]+)*main[ \t]*\(", re.M)
YES = {"STDC_HEADERS", "TIME_WITH_SYS_TIME", "HAVE_TERMIOS", "HAVE_CURSES", "HAVE_NCURSES", "HAVE_VPRINTF",
       "HAVE_LIBNCURSES", "HAVE_LIBCURSES", "HAVE_LIBTERMCAP", "HAVE_LIBM", "HAVE_SIGACTION", "HAVE_TERMCAP", "HAVE_COLOR",
       "HAVE_LONG_DOUBLE", "HAVE_ST_BLKSIZE", "HAVE_TM_ZONE", "HAVE_STRUCT_TM_TM_ZONE", "HAVE_ALLOCA"}
VALUE = {"RETSIGTYPE": "void", "SELECT_TYPE_ARG1": "int", "SELECT_TYPE_ARG234": "(fd_set *)", "SELECT_TYPE_ARG5": "(struct timeval *)",
         "SIZEOF_INT": "4", "SIZEOF_LONG": "4", "SIZEOF_SHORT": "2", "SIZEOF_CHAR": "1", "SIZEOF_VOID_P": "4",
         "SIZEOF_CHAR_P": "4", "SIZEOF_LONG_LONG": "8", "SIZEOF_UNSIGNED_INT": "4", "SIZEOF_UNSIGNED_LONG": "4",
         "HAVE_FORK": None, "HAVE_VFORK": None, "HAVE_PIPE": None, "HAVE_SOCKET": None}


@cache
def in_library():
    """Names of the functions and headers of the kit."""
    names = set()
    for a in (KIT / "lib").glob("*.a"):
        d = a.read_bytes()
        if d[8:10] != b"/ ":
            continue
        size = int(d[56:66])
        table = d[68:68 + size]
        count = int.from_bytes(table[:4], "big")
        names |= {x.decode() for x in table[4 + 4 * count:].split(b"\0") if x}
    heads = {str(p.relative_to(KIT / d)) for d in ("old", "base", "compiler") for p in (KIT / d).rglob("*.h")}
    return names, heads


def text_of(body):
    return body.decode("latin-1")


def version_of(files):
    for name in ("configure.in", "configure.ac"):
        for path, body in files.items():
            if PurePosixPath(path).name == name:
                m = re.search(r"AM_INIT_AUTOMAKE\(\[?([^,\])]+)\]?,\s*\[?([^,\])]+)", text_of(body)) or \
                    re.search(r"AC_INIT\(\[?([^,\])]+)\]?,\s*\[?([^,\])]+)", text_of(body))
                if m and "." not in m[1]:
                    return m[1].strip(), m[2].strip()
    return "", ""


def make_config(template, files):
    """config.h.in as configure would have filled it in on this machine."""
    functions, heads = in_library()
    known = {re.sub(r"\W", "_", h).upper() for h in heads}
    package, version = version_of(files)

    def answer(m):
        name = m[1]
        if name in ("PACKAGE", "PACKAGE_NAME", "PACKAGE_TARNAME") and package:
            return f'#define {name} "{package}"'
        if name in ("VERSION", "PACKAGE_VERSION") and version:
            return f'#define {name} "{version}"'
        if name in VALUE:
            return f"#define {name} {VALUE[name]}" if VALUE[name] else f"/* #undef {name} */"
        thing = name[5:] if name.startswith("HAVE_") else ""
        if name in YES or thing.endswith("_H") and thing in known or thing.lower() in functions:
            return f"#define {name} 1"
        return f"/* #undef {name} */"
    return re.sub(r"^[ \t]*#[ \t]*undef[ \t]+(\w+).*$", answer, template, flags=re.M)


def from_grammars(files):
    """C made from .y and .l files, where the old text does not bring it along. Only when a list is
    made: the result becomes part of the piece, so nobody else needs these programs."""
    from .kit import TOOLS
    here, made, bins = TOOLS / "flex", {}, "/t/usr/bin/"
    for path, body in files.items():
        p = PurePosixPath(path)
        if p.suffix not in (".y", ".l") or str(p.with_suffix(".c")) in files or ASIDE.search(path):
            continue
        if any(str(p.with_name(n)) in files for n in (("y.tab.c", p.stem + ".tab.c") if p.suffix == ".y" else ("lex.yy.c",))):
            continue
        show = {"/t": here, LIB: LIB, "/lib/x86_64-linux-gnu": LIB, "/lib64": "/usr/lib64"}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / p.name).write_bytes(body)
            what = [bins + "byacc", "-d", "-b", "/out/y", "/out/" + p.name] if p.suffix == ".y" else \
                [bins + "flex", "-l", "-o", "/out/lex.c", "/out/" + p.name]
            try:
                code, _, _ = run(["/usr/bin/env", "M4=/t/usr/bin/m4", *what], show | {"/usr/bin/env": "/usr/bin/env"}, out)
            except Broken:
                continue
            both = str(p.with_suffix(".l" if p.suffix == ".y" else ".y")) in files     # two texts, one name
            for name, to in (("y.tab.c", "y.tab.c" if both else p.stem + ".c"), ("y.tab.h", "y.tab.h"), ("y.tab.h", p.stem + ".h"),
                             ("lex.c", "lex.yy.c" if both else p.stem + ".c")):
                if not code and (out / name).exists() and str(p.with_name(to)) not in files:
                    made.setdefault(str(p.with_name(to)), (out / name).read_bytes().replace(b"/out/", b""))
    return made


def prepare(files):
    """Files the script adds: {path: bytes}."""
    made = from_grammars(files)
    for path, body in files.items():
        if re.search(r"config(ure)?\.h\.in$", path) and path[:-3] not in files:
            made[path[:-3]] = make_config(text_of(body), files).encode("latin-1")
    return made


def mains(files, name=""):
    """Files with a main(), the likeliest first."""
    plain = re.sub(r"[^a-z0-9]", "", name.lower())
    out = []
    for path, body in files.items():
        if path.endswith(".c") and MAIN.search(text_of(body)):
            p = PurePosixPath(path)
            stem = re.sub(r"[^a-z0-9]", "", p.stem.lower())
            out.append((bool(ASIDE.search(path)), stem != plain, stem != "main", len(p.parts), stem not in plain, -len(body), path))
    return [x[-1] for x in sorted(out)]


def flags(files, main):
    """-D settings of the Makefile beside the main file, or of the one above."""
    out = {}
    home = PurePosixPath(main).parent
    for folder in (home, home.parent):
        for name in ("Makefile", "makefile", "Makefile.in", "Makefile.am", "GNUmakefile", "Makefile.linux", "Makefile.std", "Makefile.org"):
            body = files.get(str(folder / name))
            if body:
                for line in text_of(body).replace("\\\n", " ").splitlines():
                    if not line.lstrip().startswith("#"):
                        for k, v in re.findall(r"-D(\w+)(?:=((?:\\.|'[^']*'|\"[^\"]*\"|[^\s\"'\\])*))?", line):
                            v = re.sub(r"\\(.)", r"\1", v.replace("'", "")) if v else "1"
                            if "$" not in v and "@" not in v and "`" not in v:
                                out.setdefault(k, v)
                return dict(list(out.items())[:40])
    return out


def guesses(files, name=""):
    """Recipes worth trying, the simplest first."""
    found = mains(files, name)
    if not found:
        return []
    main = found[0]
    home = str(PurePosixPath(main).parent)
    c = sorted({str(PurePosixPath(p).parent) for p in files if p.endswith(".c") and not ASIDE.search(p)} - {home})
    h = sorted({str(PurePosixPath(p).parent) for p in files if p.endswith(".h") and not ASIDE.search(p)} - {home, "."})
    config = {"HAVE_CONFIG_H": "1"} if any(p.endswith("config.h") for p in files) and any(b"HAVE_CONFIG_H" in b for p, b in files.items() if p.endswith(".c")) else {}
    out = [{"main": main} | ({"define": config} if config else {})]
    package, version = version_of(files)
    named = {"PACKAGE": f'"{package}"', "VERSION": f'"{version}"'} if package and not config else {}
    d = config | named | flags(files, main)
    if d:
        out.append({"main": main, "define": d})
    if c or h:
        out.append({"main": main} | ({"with": c[:60]} if c else {}) | ({"include": h[:20]} if h else {}) | ({"define": d} if d else {}))
    return out


def wake(files, name=""):
    """Tries it all. Returns (state, recipe, made files, words): state is "awake", "crashes" or "asleep"."""
    made = prepare(files)
    every, best = files | made, None
    todo = guesses(every, name)
    for n, recipe in enumerate(todo):
        try:
            recipe = read_recipe(recipe, every)
            program, notes = build(every, recipe)
        except Refused as e:
            said = str(e)
            if re.search(r"conflicting types for '(m|c|re)alloc'", said) and "OLD_MALLOC" not in recipe.get("define", {}):
                todo.append(recipe | {"define": recipe.get("define", {}) | {"OLD_MALLOC": "1"}})
            if re.search(r"undeclared identifier|unknown type name", said) and n == len(todo) - 1 and "OLD_INCLUDES" not in recipe.get("define", {}):
                todo.append(recipe | {"define": recipe.get("define", {}) | {"OLD_INCLUDES": "1"}})
            if best is None or said.count(" error: ") <= best[3].count(" error: "):
                best = ("asleep", recipe, made, said)
            continue
        try:
            out = play(program, {}, [{"name": name or "program"}, {"name": name or "program", "keys": "{enter} {enter}q{enter}"}])
        except Refused as e:
            return "crashes", recipe, made, str(e)
        for o in out:
            if "crash" in o:
                return "crashes", recipe, made, "crashed: " + o["crash"]["why"] + "\n  in " + " < ".join(o["crash"]["at"])
        bad = monkeys(program, {}, name or "program", {"args": [], "cols": 80, "rows": 24}, [{"keys": "", "seed": 1}], sha256(program))
        if bad:
            return "crashes", recipe, made, "it builds and starts, but crashes when keys are pressed at random: " + \
                bad[1]["why"] + "\n  in " + " < ".join(bad[1]["at"])
        yes, no = out[1]["reached"]["yes"], out[1]["reached"]["no"]
        return "awake", recipe, made, f"{len(yes)} of {len(yes) + len(no)} functions; {out[1]['end']}\n{out[1]['screen']}"
    return best or ("asleep", None, made, "no file has a main()")
