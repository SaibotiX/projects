"""The kit: compiler, headers and library that every program is built with. The same for everybody.

setup() makes the folder kit/ from .tools/zig and runtime/. Its hash is in the first block, so two
sites with the same hash build the same bytes from the same text.
"""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
TOOLS = Path(os.environ.get("RUNSAGAIN_TOOLS", HERE.parent.parent / ".tools"))
ZIG, NODE = TOOLS / "zig", TOOLS / "node" / "node"
CACHE = TOOLS / "cache" / "zig-runsagain"
KIT, RUNTIME = HERE / "kit", HERE / "runtime"
TARGET = ["-target", "wasm32-wasi"]
# Meaning of the C of those days: signed overflow wraps, texts may be changed, and so on.
MEANING = ["-fno-strict-aliasing", "-fwrapv", "-fno-delete-null-pointer-checks", "-fwritable-strings"]


def zig(*command, cwd, more=()):
    """The compiler's own work for the kit: only text of this folder and of zig, so without a room."""
    env = {"PATH": "/usr/bin", "ZIG_GLOBAL_CACHE_DIR": str(CACHE), "ZIG_LOCAL_CACHE_DIR": str(CACHE),
           "TMPDIR": str(cwd), "HOME": str(cwd), "SOURCE_DATE_EPOCH": "0"}
    p = subprocess.run([*more, str(ZIG / "zig"), *map(str, command)], cwd=cwd, env=env, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit("the kit could not be made: " + p.stderr[-3000:])
    return p.stderr


def repack(archive, target, folder):
    """The same library without the paths of this computer, which zig writes into it."""
    folder.mkdir()
    d, at, names = archive.read_bytes(), 8, []
    while at < len(d):
        name, size = d[at:at + 16].rstrip(), int(d[at + 48:at + 58])
        if name not in (b"/", b"//"):
            names.append(f"{len(names):04}.o")
            # zig numbers nameless things by chance; here they are numbered in their order.
            seen = {}
            (folder / names[-1]).write_bytes(re.sub(
                rb"__anon_(\d+)", lambda m: b"__anon_" + str(seen.setdefault(m[1], len(seen))).encode().zfill(len(m[1])), d[at + 60:at + 60 + size]))
        at += 60 + size + size % 2
    zig("ar", "rcsD", target, *names, cwd=folder)


def setup():
    parts, new = ZIG / "lib/libc/include", KIT.with_name("kit.new")
    shutil.rmtree(new, ignore_errors=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # Time in 32 bits, as in all old programs that keep it in a long, and errno as a plain number, as
        # they declare it. The library is built so too.
        plain = {parts / "wasm-wasi-musl/__typedef_time_t.h": ("long long time_t", "long time_t"),
                 parts / "wasm-wasi-musl/bits/alltypes.h": ("_Int64 time_t", "long time_t"),
                 parts / "wasm-wasi-musl/__errno.h": ("_Thread_local int errno", "int errno"),
                 ZIG / "lib/libc/wasi/libc-bottom-half/cloudlibc/src/libc/errno/errno.c": ("thread_local int errno", "int errno")}
        cover = []
        for n, (file, (was, now)) in enumerate(plain.items()):
            text = file.read_text()
            if was not in text:
                raise SystemExit("this version of zig is not the one the kit was made for (0.17.1)")
            (tmp / f"{n}.h").write_text(text.replace(was, now))
            cover += ["--ro-bind", str(tmp / f"{n}.h"), str(file)]
        (tmp / "a.c").write_text("int main(void){return 0;}\n")
        said = zig("cc", *TARGET, "-Os", "a.c", "-o", "a.wasm", "-v", cwd=tmp,
                   more=["/usr/bin/bwrap", "--dev-bind", "/", "/", *cover])
        (new / "lib").mkdir(parents=True)
        for word in said.split("wasm-ld ")[-1].split():
            if word.endswith(".a"):
                repack(tmp / word, new / "lib" / Path(word).name, tmp / Path(word).stem)
            elif word.endswith("crt1-command.o"):
                shutil.copyfile(tmp / word, new / "lib/crt1-command.o")
        # One tree of headers: the oldest names win.
        for source in (parts / "generic-musl", parts / "wasm-wasi-musl"):
            shutil.copytree(source, new / "base", dirs_exist_ok=True)
        for n, file in enumerate(plain):
            if file.suffix == ".h":
                shutil.copyfile(tmp / f"{n}.h", new / "base" / file.relative_to(parts / "wasm-wasi-musl"))
        shutil.copytree(ZIG / "lib/include", new / "compiler", ignore=lambda d, names: [
            x for x in names if x.endswith("intrin.h") or x.startswith(("cuda", "opencl", "hlsl", "ppc", "openmp", "llvm", "riscv", "arm_", "altivec"))])
        shutil.copytree(RUNTIME / "include", new / "old")
        shutil.copyfile(RUNTIME / "words", new / "words")
        where = ["-nostdinc", "-isystem", new / "old", "-isystem", new / "compiler", "-isystem", new / "base"]
        objects = []
        for c in [RUNTIME / x for x in ("old.c", "termcap.c", "names.c", "lexer.c", "words.c", "errors.c", "diary.c", "whoami.c", "net.c", "screen.c", "jump.c")] + sorted((RUNTIME / "pdcurses").glob("*.c")):
            o = f"{c.stem}.o"
            special = ["-mexception-handling", "-mllvm", "-wasm-enable-sjlj"] if c.stem == "jump" else []
            zig("clang", *TARGET, "-O2", "-w", "-DPDC_99", *special, *where, "-I", RUNTIME, "-I", RUNTIME / "pdcurses", "-c", c, "-o", o, cwd=tmp)
            objects.append(o)
        zig("ar", "rcsD", new / "lib/old.a", *objects, cwd=tmp)
    shutil.rmtree(KIT, ignore_errors=True)
    new.rename(KIT)
    return kit_hash()


@cache
def kit_hash():
    """Over every file of the kit and over the machine that runs what is built."""
    if not (KIT / "lib/old.a").exists():
        raise SystemExit("the kit is not there: python3 -m runsagain setup")
    h = hashlib.sha256()
    for root in (KIT, HERE / "web"):
        for f in sorted(p for p in root.rglob("*") if p.is_file() and (root == KIT or p.name in ("machine.js", "terminal.js"))):
            h.update(f"{f.relative_to(HERE)} {hashlib.sha256(f.read_bytes()).hexdigest()}\n".encode())
    h.update(hashlib.sha256((ZIG / "zig").read_bytes()).digest())
    return h.hexdigest()
