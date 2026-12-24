"""Turns old text into a WebAssembly program, in the closed room. The same text gives the same bytes.

A recipe says how: {"main": the file with main(), "with": more folders or files of C, "define": {name:
value}, "include": folders with headers}. Every C file in the folder of "main" and in "with" is
compiled, and the linker takes only those that the program needs.
"""

import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from .kit import KIT, MEANING, TARGET, ZIG
from .room import MEGA, Broken, run

JUMPS = ["-mllvm", "-wasm-enable-sjlj"]
FORGIVE = [f"-Wno-error={w}" for w in ("incompatible-pointer-types", "int-conversion", "return-type", "implicit-int",
                                      "implicit-function-declaration", "incompatible-function-pointer-types", "return-mismatch")]
COUNT = ["-fsanitize-coverage=func,inline-8bit-counters,pc-table"]      # which functions were reached
# Programs write main() with none, two or three arguments, and with or without a result.
START = b"extern int old_main(); extern char **environ, *__progname;"\
    b" int main(int n, char **v) { __progname = v[0]; return old_main(n, v, environ); }\n"\
    b"extern void exit(int); void old_between_exit(int n) { exit(n); }\n"
STACK, MEMORY = 2 * MEGA, 256 * MEGA
MOST_FILES, MOST_TEXT = 400, 8 * MEGA
SEES = {"/zig": ZIG / "zig", "/kit": KIT}
FLAG = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}")


class Refused(Exception):
    """Something sent does not hold; the text says what and what to do."""


def clean_path(path):
    p = PurePosixPath(str(path))
    if p.is_absolute() or ".." in p.parts or not p.parts or len(str(p)) > 200 or not str(p).isprintable():
        raise Refused(f"{str(path)[:80]!r} is not the path of a file of this program")
    return str(p)


def read_recipe(r, files):
    if not isinstance(r, dict) or set(r) - {"main", "with", "without", "define", "include"}:
        raise Refused('recipe is {"main": "file.c", "with": [...], "without": [...], "define": {...}, "include": [...]}; only main is needed')
    main = clean_path(r.get("main"))
    if main not in files or not main.endswith(".c"):
        raise Refused(f"recipe.main: there is no C file {main}")
    more, include, define = r.get("with") or [], r.get("include") or [], r.get("define") or {}
    if not isinstance(more, list) or not isinstance(include, list) or not isinstance(define, dict) or \
            len(more) > 200 or len(include) > 20 or len(define) > 60:
        raise Refused("recipe: with and include are lists of paths, define maps names to values")
    for name, value in define.items():
        if not FLAG.fullmatch(name) or not isinstance(value, str) or len(value) > 200 or not value.isprintable():
            raise Refused(f"recipe.define: {str(name)[:60]!r} must be a name with a short text as value")
    out = {"main": main}
    if more:
        out["with"] = [clean_path(p) if p != "." else "." for p in more]
    if r.get("without"):
        if not isinstance(r["without"], list) or len(r["without"]) > 200:
            raise Refused("recipe: without is a list of files that are not to be compiled")
        out["without"] = [clean_path(p) for p in r["without"]]
    if define:
        out["define"] = dict(sorted(define.items()))
    if include:
        out["include"] = [clean_path(p) if p != "." else "." for p in include]
    return out


def sources(recipe, files):
    """The C files to compile, main first."""
    main = recipe["main"]
    home = str(PurePosixPath(main).parent)
    wanted = [home, *recipe.get("with", [])]
    out = [f for f in sorted(files) if f.endswith(".c") and f != main and f not in recipe.get("without", ()) and
           (f in wanted or str(PurePosixPath(f).parent) in wanted)]
    if len(out) > MOST_FILES:
        raise Refused(f"these are {len(out)} C files, more than {MOST_FILES}")
    return [main, *out]


def plain(text):
    """Messages of the compiler with the paths of the room taken out."""
    return text.decode("utf-8", "replace").replace("/w/", "").replace("/kit/", "<library>/")


def clang(*more):
    return ["/zig", "clang", *TARGET, "-std=gnu89", "-O1", "-flto", "-w", "-fno-inline", *MEANING, *FORGIVE,
            "-mexception-handling", *JUMPS, "-nostdinc", *more]


# Names of the library that old programs give to functions of their own.
OWN = [f"-fno-builtin-{f}" for f in "exit log log2 logb y0 y1 yn j0 j1 jn gamma round trunc rint index rindex remove".split()]


def compile_one(folder, out, n, file, recipe, parts, tables, between=()):
    home = str(PurePosixPath(file).parent)
    where = []
    for d in dict.fromkeys([home, str(PurePosixPath(recipe["main"]).parent), *recipe.get("include", []), "."]):
        where += ["-I", f"/w/{d}" if d != "." else "/w"]
    for d in parts:
        where += ["-I", f"/w/{d}"]
    config = ["-DHAVE_CONFIG_H=1"] if any(p.name == "config.h" for d in where if d != "-I" for p in (folder / d[3:]).glob("config.h")) and \
        "HAVE_CONFIG_H" not in recipe.get("define", {}) else []
    define = config + [f"-D{k}={v}" if v else f"-D{k}=" for k, v in recipe.get("define", {}).items()]
    first, second = f"{n}.ll", f"{n}.o"
    try:
        code, _, err = run(
            clang("-ferror-limit=12", "-fno-color-diagnostics", "-fcommon", *where, *OWN, "-Dmain=old_main", "-Dexit=old_between_exit",
                  *(f"-D{name}=old_between_{name}" for name in between), "-isystem", "/kit/old", "-isystem", "/kit/compiler",
                  "-isystem", "/kit/base", "-include", "/kit/old/old.h", *define, "-Xclang", "-disable-llvm-passes",
                  "-S", "-emit-llvm", f"/w/{file}", "-o", f"/out/{first}"),
            SEES | {"/w": folder}, out)
        if not code:
            # "int x;" in several files means one x, a thing WebAssembly has no word for. Weak is the same here.
            ll = out / first
            text = ll.read_bytes()
            tables[n] = (set(re.findall(rb"^@(\S+) = common ", text, re.M)), set(re.findall(rb"^@(\S+) = (?:hidden |dso_local )*global ", text, re.M)),
                         b"@old_main(" in text)
            ll.write_bytes(re.sub(rb"^(@\S+ = )common ", rb"\1weak ", text, flags=re.M))
            code, _, err = run(clang(*COUNT, "-x", "ir", f"/out/{first}", "-c", "-o", f"/out/{second}"), SEES, out)
            ll.unlink()
    except Broken as e:
        return f"{file}: the compiler was stopped: {e}"
    if code:
        return plain(err)[-6000:] or f"{file}: the compiler broke down"
    return ""


def link(out, others, names, shims=None, needed=()):
    """Makes /out/a.wasm and returns the linker's warnings, or its errors after a "!"."""
    code, _, err = run(clang("-x", "c", "-", "-c", "-o", "/out/start.o"), SEES, out,
                       stdin=START + "".join((shims or {}).values()).encode())
    if code:
        raise SystemExit("the start of a program does not compile: " + err.decode())
    lib = [f"/kit/lib/{x}" for x in ("old.a", "libc.a", "libzigc.a", "libcompiler_rt.a")]
    try:
        code, _, err = run(
            ["/zig", "wasm-ld", "--entry", "_start", "-z", f"stack-size={STACK}", "--stack-first", f"--max-memory={MEMORY}",
             "--export-table", "--build-id=none", "--no-gc-sections", "--error-limit=30", "--lto-O2", "--thinlto-jobs=1",
             "--threads=1", "--allow-multiple-definition", *JUMPS, "-mllvm", "-exception-model=wasm",
             "-o", "/out/a.wasm", "/kit/lib/crt1-command.o", "/out/start.o",
             "/out/0.o", *needed, "--start-lib", *others, "--end-lib", *lib],
            SEES, out, seconds=60, memory=2500 * MEGA)
    except Broken as e:
        raise Refused(f"the linker was stopped: {e}") from None
    text = plain(err)
    for n, f in enumerate(names):
        text = text.replace(f"/out/{n}.o", f)
    text = re.sub(r"<library>/lib/[^\s:]*", "the library", re.sub(r"/out/a\.wasm\.lto[\w.]*", "the program", text))
    text = re.sub(r"^(wasm-ld|zig): ", "", text, flags=re.M).replace("old_main", "main").replace("old_between_", "")
    return "!" + (text or "it broke down. Often a variable of the program has the name of a function or variable of the library") if code else text


CTYPE = {"i32": "int", "i64": "long long", "f32": "float", "f64": "double", "void": "void"}


def adapters(text):
    """Old programs call srand() as if it gave a number, or leave out an argument that is not looked at.
    On the machines of then that worked; here a call must fit exactly. For functions of the library
    this writes what lies between: {name: C text}."""
    out = {}
    for name, a, x, b, y in re.findall(r"function signature mismatch: (\w+)\n>>> defined as \(([^)]*)\) -> (\w+) in the program\n"
                                       r">>> defined as \(([^)]*)\) -> (\w+) in the library", text):
        has, wants = [t for t in a.split(", ") if t], [t for t in b.split(", ") if t]
        whole = {"i32", "i64"}
        if any(p != q and {p, q} != whole for p, q in zip(has, wants)) or (x != y and "void" not in (x, y) and {x, y} != whole):
            continue
        take = ", ".join(f"{CTYPE[t]} a{i}" for i, t in enumerate(has)) or "void"
        give = ", ".join([f"a{i}" for i in range(min(len(has), len(wants)))] + ["0"] * (len(wants) - len(has)))
        call = f"{name}({give});"
        body = call if "void" in (x, y) else f"return {call}"
        out[name] = (f"extern {CTYPE[y]} {name}({', '.join(CTYPE[t] for t in wants) or 'void'});\n"
                     f"{CTYPE[x]} old_between_{name}({take}) {{ {body}{' return 0;' if x != 'void' and y == 'void' else ''} }}\n")
    return out


def build(files, recipe, parts=(), workers=2):
    """files: {path: bytes}. parts: folders among them with replacement parts. Returns (program, notes),
    where notes are warnings of the linker about calls that will crash."""
    if sum(map(len, files.values())) > MOST_TEXT:
        raise Refused("the text is too large")
    todo = sources(recipe, files)
    extra = [f for f in sorted(files) if f.endswith(".c") and any(f.startswith(p + "/") for p in parts)]
    with tempfile.TemporaryDirectory(prefix="build-") as tmp:
        folder, out = Path(tmp) / "w", Path(tmp) / "out"
        out.mkdir()
        for name, body in files.items():
            p = folder / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body)
        todo += extra

        tables = {}         # file: (variables it leaves empty, those it fills, whether it has a main())

        def compile_all(between=()):
            with ThreadPoolExecutor(workers) as pool:
                said = list(pool.map(lambda x: compile_one(folder, out, x[0], x[1], recipe, parts, tables, between), enumerate(todo)))
            if said[0]:
                raise Refused("the compiler says:\n" + said[0])
            return said, [f"/out/{n}.o" for n in range(1, len(todo)) if not said[n]]
        said, others = compile_all()
        # The linker takes a file for a function it lacks, but not to fill a variable that stands empty
        # elsewhere. Those files are named to it.
        empty = set().union(*(t[0] for t in tables.values()))
        needed = [f"/out/{n}.o" for n, t in sorted(tables.items()) if n and t[1] & empty and not t[2]]
        text = link(out, others, todo, None, needed)
        if text.startswith("!") and needed:
            needed, text = [], link(out, others, todo)
        shims = adapters(text)
        if shims:
            said, others = compile_all(shims)
            text = link(out, others, todo, shims, needed)
        if text.startswith("!"):
            broken = "\n".join(s for s in said if s)
            raise Refused("the linker says:\n" + text[1:4000] + (
                "\nThese files did not compile, and the program may need them:\n" + broken[:6000] if broken else ""))
        return (out / "a.wasm").read_bytes(), [l for l in text.splitlines() if l.strip()][:60]
