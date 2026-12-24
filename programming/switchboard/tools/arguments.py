"""Lists the optional arguments of the public functions of some Python modules, from their own words.

Runs inside the sandbox: python3 - MODULE... < arguments.py"""
import builtins
import importlib
import inspect
import io
import json
import pkgutil
import re
import sys
import warnings

warnings.simplefilter("ignore")
SKIP = re.compile(r"^_|^(test|idlelib|tkinter|turtle|turtledemo|lib2to3|ensurepip|venv|pydoc_data|antigravity|this|curses|sitecustomize|usercustomize|"
                  r"asyncio|multiprocessing|concurrent|socket|socketserver|ssl|smtplib|imaplib|poplib|ftplib|telnetlib|nntplib|http|xmlrpc|webbrowser|"
                  r"winreg|winsound|msvcrt|msilib|ossaudiodev|syslog|readline|rlcompleter|pty|tty|termios|cmd|pdb|bdb|profile|cProfile|pstats|"
                  r"signal|select|selectors|subprocess|threading|sched|queue|faulthandler|resource|mmap|ctypes|dbm|encodings|site|sysconfig|zipapp|"
                  r"distutils|urllib\.request|urllib\.robotparser|logging\.config|unittest|doctest|getpass|crypt|nis|spwd|grp|pwd|fcntl|posix|imp|importlib|runpy|code|codeop|logging\.handlers|wsgiref|_.*)($|\.)")


def modules(name):
    if name != "stdlib":
        return [name]
    found = ["builtins"]
    for top in sorted(sys.stdlib_module_names):
        if SKIP.match(top):
            continue
        found.append(top)
        try:
            thing = importlib.import_module(top)
        except Exception:
            found.pop()
            continue
        for sub in pkgutil.iter_modules(getattr(thing, "__path__", [])):
            full = f"{top}.{sub.name}"
            if not sub.name.startswith("_") and sub.name not in ("tests", "test") and not SKIP.match(full):
                found.append(full)
    return found


def about(doc, name):
    """What the documentation says about one argument."""
    lines = doc.splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"\s*(?:[\w*]+, )*\*{{0,2}}{re.escape(name)}\b[\w, *]*\s*(:|--|$)", line) and len(line.split()) < 25:
            depth, words = len(line) - len(line.lstrip()), [line.strip()]
            for more in lines[i + 1:]:
                if not more.strip():
                    break
                if len(more) - len(more.lstrip()) <= depth:
                    break
                words.append(more.strip())
            if len(words) > 1 or len(line.split()) > 3:
                return " ".join(words)[:600]
    text = re.sub(r"\s+", " ", doc.split(">>>")[0])
    told = [s for s in re.split(r"(?<=[.!?]) ", text) if re.search(rf"\b{re.escape(name)}\b", s)]
    return " ".join(told or [text])[:600].strip()


def show(value):
    text = repr(value)
    return "" if " at 0x" in text or len(text) > 60 else text


def main(names):
    seen, out = set(), []

    def take(path, thing, shell):
        if id(thing) in seen:
            return
        seen.add(id(thing))
        try:
            signature = inspect.signature(shell)
        except (ValueError, TypeError):
            return
        doc = inspect.getdoc(thing) or ""
        for p in signature.parameters.values():
            if p.default is p.empty or p.kind is p.POSITIONAL_ONLY or p.name.startswith("_"):
                continue
            out.append({"kind": "python", "command": [path], "package": path.split(".")[0], "names": [p.name], "value": show(p.default),
                        "manual": about(doc, p.name) or "No word about it in the documentation."})
        if out and out[-1]["command"] == [path]:
            texts[path] = f"{path}{signature}\n\n{doc}"[:60000]
    texts = {}
    for name in [m for given in names for m in modules(given)]:
        try:
            module = importlib.import_module(name)
        except Exception:
            continue
        top = name.split(".")[0]
        public = getattr(module, "__all__", None) or [n for n in vars(module) if not n.startswith("_")]
        prefix = "" if module is builtins else name + "."
        order = sorted(public, key=lambda n: ({"DataFrame": 0, "Series": 1}.get(n, 2), n))
        for key in order:
            try:
                thing = getattr(module, key)
            except Exception:
                continue
            home = getattr(thing, "__module__", None) or top
            if not callable(thing) or home.split(".")[0].lstrip("_") not in (top.lstrip("_"), "builtins", "io", "functools"):
                continue
            if isinstance(thing, type) and issubclass(thing, BaseException):
                continue
            take(prefix + key, thing, thing)
            if isinstance(thing, type) and len(thing.__mro__) > 0:
                for method in sorted(dir(thing)):
                    raw = inspect.getattr_static(thing, method, None)
                    if method.startswith("_") or raw is None or isinstance(raw, (property, type)):
                        continue
                    plain = raw.__func__ if isinstance(raw, (classmethod, staticmethod)) else raw
                    if callable(plain):
                        take(f"{prefix}{key}.{method}", plain, getattr(thing, method))
    json.dump([out, texts], sys.stdout, ensure_ascii=False)


main(sys.argv[1:])
