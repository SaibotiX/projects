"""The plain program for Python arguments, the part that runs inside the sandbox.

For each function it takes the examples of the documentation, adds or drops the argument, and also guesses
calls with ordinary values. Reads [{call, names: {argument: default}}] and prints programs that seem to show one."""
import ast
import contextlib
import doctest
import importlib
import inspect
import io
import itertools
import json
import os
import re
import select
import signal
import sys
import warnings

warnings.simplefilter("ignore")
sys.path.insert(0, "/")
BLOB = {"str": ["'b,a c'", "'%d'", "'a'", "'utf-8'", "'a.txt'"], "list": ["[3, 1, 2, 2]", "['b', 'A', 'c']", "[[1, 2], [3, 4]]"],
        "other": ["{'b': 1, 'a': [2]}", "b'ab c'", "3", "2.5", "lambda x: x", "(1, 2)"]}
POOL = BLOB["str"] + BLOB["list"] + BLOB["other"]
NUMPY = ["np.array([3, 1, 2, 2])", "np.array([[1, 2, 5], [3, 4, 0]])", "np.array([1.5, np.nan, -2])", "2", "[0, 1]", "np.array([True, False, True, True])", "'a'"]
PANDAS = ["pd.DataFrame({'k': ['a', 'b', 'a'], 'n': [3, None, 1]})", "pd.Series([3, 1, None, 1])", "'k'", "['x', 'y', 'x']", "1", "'2020-01-31'"]


def guesses(default, doc):
    named = re.findall(r"['\"`{](\w[\w-]{0,15})['\"`},]", doc)[:6]
    kinds = {"True": ["False"], "False": ["True"]}
    if default in kinds:
        return kinds[default]
    if re.fullmatch(r"-?\d+", default):
        return [str(int(default) + 1), "2", "0", "-1"]
    return [repr(n) for n in named] + ["True", "2", "1", "0", "'a'", "'x'", "[1]", "str", "len", "{'a': 1}", "'utf-8'", "int", "float", "False"]


def examples(doc):
    """[(lines before, expression or statement)]"""
    before, out = [], []
    try:
        found = doctest.DocTestParser().get_examples(doc)
    except ValueError:
        return []
    for item in found:
        out.append(("".join(before), item.source))
        before.append(item.source)
    return out[:25]


def calls(source, last):
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None, []
    return tree, [n for n in ast.walk(tree) if isinstance(n, ast.Call) and (n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")) == last]


def printed(source):
    """The last statement, printing its value if it has one."""
    tree = ast.parse(source)
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        text = ast.unparse(tree.body[-1])
        tree.body.pop()
        return ast.unparse(tree) + ("\n" if tree.body else "") + (text if text.startswith("print(") else f"print({text})")
    names = [t.id for t in getattr(tree.body[-1], "targets", []) if isinstance(t, ast.Name)] if tree.body else []
    return ast.unparse(tree) + (f"\nprint({names[0]})" if names else "")


def result(code):
    out = io.StringIO()
    signal.setitimer(signal.ITIMER_REAL, 1.0)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(code, "p", "exec"), {"__name__": "__main__"})
        return out.getvalue()[:5000]
    except BaseException:
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def candidates(call, names, thing, doc):
    """(argument, program with it, program without it), the likely ones first."""
    module, last = call.split(".")[0], call.rsplit(".", 1)[-1]
    head = {"numpy": "import numpy as np\n", "pandas": "import numpy as np\nimport pandas as pd\n"}.get(module, "")
    pool = {"numpy": NUMPY, "pandas": PANDAS}.get(module, POOL)
    if not head and module in sys.modules and not hasattr(__import__("builtins"), module):
        full = call.rsplit(".", 1)[0]
        head = f"import {module}\n" + (f"import {full}\n" if full in sys.modules else "") + (f"from {full} import *\n" if full in sys.modules else "")
    for before, source in examples(doc):
        tree, found = calls(source, last)
        for index, node in enumerate(found):
            for name, default in names.items():
                have = [k for k in node.keywords if k.arg == name]
                values = [None] if have else guesses(default, doc)[:8]
                for value in values:
                    copy = ast.parse(source)
                    spot = [n for n in ast.walk(copy) if isinstance(n, ast.Call) and ast.dump(n) == ast.dump(node)][:1]
                    if not spot:
                        continue
                    if value is not None:
                        spot[0].keywords.insert(0, ast.keyword(name, ast.parse(value, mode="eval").body))
                    with_ = ast.unparse(copy)
                    spot[0].keywords = [k for k in spot[0].keywords if k.arg != name]
                    yield name, head + before + printed(with_), head + before + printed(ast.unparse(copy))
    short = {"numpy": "np", "pandas": "pd"}.get(module, module)
    path = short + call[len(module):]
    try:
        needed = [p for p in inspect.signature(thing).parameters.values() if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    except (ValueError, TypeError):
        needed = []
    method = bool(needed) and needed[0].name in ("self", "$self")
    owners = pool
    if method and pool is POOL:                             # objects of the class, made with nothing or one ordinary value
        made = path.rsplit(".", 1)[0]
        tries = [f"{made}({value})" for value in ["", *pool]]
        owners = ([t for t in tries if result(f"{head}{t}") is not None] or [None])[:5]
        if made in ("str", "bytes", "list", "dict", "int", "float", "set", "tuple", "bytearray", "frozenset"):
            owners = pool
    if owners != [None] and len(needed) <= 2 + method:
        small = pool if len(needed) <= 2 else pool[::2]
        for given in itertools.product(*([owners] if method else []), *[small] * (len(needed) - method)):
            if method:
                target, words = f"({given[0]}).{last}", list(given[1:])
            else:
                target, words = path, list(given)
            plain = f"{head}print({target}({', '.join(words)}))"
            if result(plain) is None:
                continue
            for name, default in names.items():
                for value in guesses(default, doc)[:8]:
                    yield name, f"{head}print({target}({', '.join(words + [name + '=' + value])}))", plain


def explore(item, out):
    from runner_find import find
    thing, _ = find(item["call"])
    doc, found = inspect.getdoc(thing) or "", {}
    for name, with_, without in candidates(item["call"], item["names"], thing, doc):
        if len(found.get(name, [])) >= 3:
            continue
        one = result(with_)
        if one is None:
            continue
        other = result(without)
        if other is not None and one != other and " at 0x" not in one + other:
            found.setdefault(name, []).append(with_)
            out.write(json.dumps([item["call"], name, with_]) + "\n")
            out.flush()


def main():
    def ring(*_):
        raise TimeoutError
    signal.signal(signal.SIGALRM, ring)
    items = json.load(sys.stdin)
    for name in {i["call"].split(".")[0] for i in items}:
        with contextlib.suppress(ImportError):
            importlib.import_module(name)
    real = os.fdopen(os.dup(1), "w")
    for item in items:                                  # each in a process of its own: some calls end the process
        child = os.fork()
        if not child:
            os.dup2(os.open("/dev/null", os.O_RDWR), 0)
            os.setpgid(0, 0)
            try:
                explore(item, real)
            finally:
                os._exit(0)
        for _ in range(120):
            if os.waitpid(child, os.WNOHANG)[0]:
                break
            select.select([], [], [], 0.1)
        else:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)


main()
