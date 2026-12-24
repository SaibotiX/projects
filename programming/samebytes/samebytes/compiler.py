"""Runs the official Solidity compiler on a submitted text, locked in, and judges what comes out."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

from .evm import Code, matched, split_metadata
from .keccak import keccak

HOME = Path(__file__).resolve().parent.parent / "solc"
TABLE = Path(__file__).with_name("compilers.txt")       # version, file name, SHA-256
MAX_TEXT, SECONDS, MEMORY = 120_000, 20, 1_500_000_000
EVMS = ("homestead", "tangerineWhistle", "spuriousDragon", "byzantium", "constantinople",
        "petersburg", "istanbul", "berlin", "london", "paris", "shanghai", "cancun", "prague", "osaka")
ASSEMBLY_SHARE = 0.6     # some makers wrote most of a program that way


class Refused(Exception):
    """The text for the agent says what to do."""


def compilers():
    return {v: (name, digest) for v, name, digest in
            (line.split() for line in TABLE.read_text().splitlines())}


_checked = set()


def binary(version):
    name, digest = compilers()[version]
    path = HOME / name
    if version not in _checked:
        if not path.exists():
            raise SystemExit(f"compiler {version} is missing: run python3 -m samebytes compilers")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"{path} is not the official compiler")
        _checked.add(version)
    return path


def strip_comments(text):
    """The text without comments; strings stay as they are."""
    keep = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/',
                  lambda m: m.group() if m.group()[0] in "\"'" else " ", text, flags=re.S)
    return "\n".join(l.rstrip() for l in keep.splitlines() if l.strip()) + "\n"


RUNS = (200, 1, 1000, 10000, 1000000, 100, 500, 800, 2000, 5000, 20000, 999999, 2 ** 32 - 1)


def read_settings(d):
    if not isinstance(d, dict) or set(d) - {"optimizer", "runs", "evmVersion", "viaIR"}:
        raise Refused('settings has only these fields: {"optimizer": true, "runs": 200, '
                      '"evmVersion": "london", "viaIR": false}')
    s = {"optimizer": d.get("optimizer", False), "runs": d.get("runs", 200),
         "evmVersion": d.get("evmVersion") or "", "viaIR": d.get("viaIR", False)}
    if type(s["optimizer"]) is not bool or type(s["viaIR"]) is not bool or type(s["runs"]) is not int:
        raise Refused("optimizer and viaIR are true or false, runs is a whole number")
    if not 0 <= s["runs"] < 2 ** 32 or s["evmVersion"] and s["evmVersion"] not in EVMS:
        raise Refused("runs is below 2^32, evmVersion is one of " + ", ".join(EVMS))
    return s


def run(version, text, contract, settings):
    solc = binary(version)
    s = {"optimizer": {"enabled": settings["optimizer"], "runs": settings["runs"]},
         "outputSelection": {"*": {"*": ["evm.deployedBytecode", "evm.methodIdentifiers"],
                                   "": ["ast"]}}}
    if settings["evmVersion"]:
        s["evmVersion"] = settings["evmVersion"]
    if settings["viaIR"]:
        s["viaIR"] = True
    job = json.dumps({"language": "Solidity", "sources": {"a.sol": {"content": text}}, "settings": s})
    # The compiler sees no file but itself, has no network, and cannot start anything.
    lock = ["prlimit", f"--as={MEMORY}", f"--cpu={SECONDS}", "--core=0", "bwrap", "--unshare-all",
            "--die-with-parent", "--new-session", "--clearenv", "--ro-bind", str(solc), "/solc",
            "--ro-bind-try", "/lib64", "/lib64", "--ro-bind-try", "/lib", "/lib", "--ro-bind-try",
            "/usr/lib/x86_64-linux-gnu", "/usr/lib/x86_64-linux-gnu", "--chdir", "/", "/solc", "--standard-json"]
    try:
        p = subprocess.run(lock, input=job.encode(), capture_output=True, timeout=SECONDS + 5)
    except subprocess.TimeoutExpired:
        raise Refused(f"the compiler gave no answer within {SECONDS} seconds") from None
    if p.stderr.startswith(b"bwrap:"):
        raise SystemExit("the lock around the compiler does not work: " + p.stderr.decode())
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise Refused("the compiler broke off without an answer: the text needs too much time or "
                      "memory, or it hits a fault in the compiler") from None
    errors = [e.get("formattedMessage") or e["message"] for e in out.get("errors", [])
              if e["severity"] == "error"]
    if errors:
        raise Refused("the compiler says:\n" + "\n".join(errors[:4])[:3000])
    made = out.get("contracts", {}).get("a.sol", {})
    if contract not in made:
        raise Refused(f"the text has no contract named {contract}: it has {', '.join(made)[:300] or 'none'}")
    return made[contract]["evm"], out["sources"]["a.sol"]["ast"]


def nodes(x):
    todo = [x]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            if "nodeType" in x:
                yield x
            todo += x.values()
        elif isinstance(x, list):
            todo += x


def in_bytes(literal, code):
    """True if a string of the text stands in the code, itself or as the hash it is used for."""
    raw = bytes.fromhex(literal["hexValue"])
    whole = keccak(raw)

    def there(part):
        # The compiler saves zeros at the end of a number, also single bits, and shifts it back.
        n = int.from_bytes(part, "big")
        n //= n & -n or 1
        return part in code or n.to_bytes((n.bit_length() + 7) // 8, "big") in code
    return all(there(raw[i:i + 32]) for i in range(0, len(raw), 32)) or whole in code or whole[:4] in code


def judge_text(ast, contract, length, code, optimizer):
    """Refuses text that says something the bytes do not confirm. Returns the constructors that do
    more than set immutable values: they need a second look."""
    every, start = list(nodes(ast)), []
    asm = sum(int(n["src"].split(":")[1]) for n in every if n["nodeType"] == "InlineAssembly")
    if asm > ASSEMBLY_SHARE * length:
        raise Refused(f"{100 * asm // length} percent of the text is assembly, and only "
                      f"{int(100 * ASSEMBLY_SHARE)} are allowed: write what the code means")
    used = set()
    for n in every:
        for f in ("referencedDeclaration", "baseFunctions", "baseModifiers"):
            v = n.get(f)
            used |= set(v) if isinstance(v, list) else {v}
        # Assembly names what it uses in a list of its own.
        for x in n.get("externalReferences") or ():     # up to 0.5 one level deeper
            used |= {y["declaration"] for y in (x, *x.values()) if isinstance(y, dict) and "declaration" in y}
    # A function that replaces another is reached through the one it replaces.
    for n in every:
        if n["nodeType"] == "FunctionDefinition" and used & set(n.get("baseFunctions") or ()):
            used.add(n["id"])
    hashed = {id(x) for n in every if n["nodeType"] == "FunctionCall" and
              n["expression"].get("name") == "keccak256" for x in nodes(n)}
    for n in every:
        kind, does = n["nodeType"], n.get("expression") or {}
        if kind == "Literal" and n.get("kind") in ("string", "unicodeString") and id(n) not in hashed and \
                not in_bytes(n, code):
            raise Refused(f"the words {str(n.get('value'))[:80]!r} are not in the bytes: take them out, "
                          "and if a check still changes the bytes, keep the check without its words")
        if kind == "ExpressionStatement" and does.get("nodeType") not in (
                "Assignment", "FunctionCall", "UnaryOperation", "Conditional", "Identifier") or \
                kind == "ExpressionStatement" and id(does) in hashed:
            raise Refused("a statement does nothing and leaves no trace: take it out")
        inner = n.get("statements") or []
        if any(s["nodeType"] in ("Block", "UncheckedBlock") and not s.get("statements") for s in inner):
            raise Refused("an empty pair of brackets leaves no trace: take it out")
        if optimizer and any(s["nodeType"] in ("Return", "Break", "Continue", "RevertStatement", "Throw")
                             for s in inner[:-1]):
            raise Refused("what stands after a return, break, continue or revert is never reached and "
                          "leaves no trace: take it out")
        if kind == "ModifierDefinition" and n.get("body") and all(
                s["nodeType"] == "PlaceholderStatement" for s in n["body"]["statements"]):
            raise Refused(f"the modifier {n['name']} does nothing: take it out")
    contracts = [n for n in every if n["nodeType"] == "ContractDefinition"]
    main = next(n for n in contracts if n["name"] == contract)
    used |= set(main["linearizedBaseContracts"])
    for c in contracts:
        if c["id"] not in used:
            raise Refused(f"{c['name']} leaves no trace in the bytes: take it out")
        if all(n["nodeType"] == "UsingForDirective" for n in c["nodes"]) and c is not main and \
                c["id"] in main["linearizedBaseContracts"]:
            raise Refused(f"{c['name']} is empty and leaves no trace: take it out")
        for n in c["nodes"]:
            kind, name = n["nodeType"], n.get("name")
            idle = n["id"] not in used
            if kind == "FunctionDefinition" and n.get("kind") == "constructor":
                start.append(n)
            elif kind == "FunctionDefinition" and idle and c["contractKind"] != "interface" and \
                    n.get("kind") == "function" and n["visibility"] in ("internal", "private"):
                raise Refused(f"the function {name} is never used and leaves no trace: take it out")
            elif kind in ("ModifierDefinition", "EventDefinition", "ErrorDefinition", "StructDefinition",
                          "EnumDefinition") and idle and c["contractKind"] != "interface":
                raise Refused(f"{name} is never used and leaves no trace: take it out")
            elif kind == "VariableDeclaration" and n.get("value") and not n.get("constant") and \
                    n.get("mutability") != "immutable":
                raise Refused(f"the first value of {name} was set by the constructor and is not in the "
                              "bytes: leave it out")
            elif kind == "VariableDeclaration" and idle and not n.get("constant") and \
                    n.get("mutability") != "immutable" and n["visibility"] != "public" and \
                    not re.fullmatch(r"unused\d{0,3}", name):
                raise Refused(f"the state variable {name} is never used. If it is needed to keep a place in "
                              "the storage, call it unused, unused1, unused2 and so on")
            elif kind == "VariableDeclaration" and n.get("constant") and idle and \
                    n["visibility"] != "public":
                raise Refused(f"the constant {name} is never used and leaves no trace: take it out")

    fixed = {v["id"] for v in every if v.get("mutability") == "immutable"}

    def harmless(s):
        e = s.get("expression", {})
        return e.get("nodeType") == "Assignment" and \
            e["leftHandSide"].get("referencedDeclaration") in fixed
    return [n for n in start if not n.get("body") or n["modifiers"] or
            not n["body"]["statements"] or not all(map(harmless, n["body"]["statements"]))]


class Result:
    """What a text compiles to, held against the code on the chain."""

    def __init__(self, target, version, text, contract, settings):
        if not isinstance(text, str) or len(text) > MAX_TEXT:
            raise Refused(f"text is Solidity source of at most {MAX_TEXT} characters")
        if not isinstance(contract, str) or not re.fullmatch(r"[A-Za-z_$][\w$]{0,40}", contract):
            raise Refused("contract is the name of the contract in your text that stands on the chain")
        evm, self.ast = run(version, text, contract, settings)
        made = evm["deployedBytecode"]
        if not made["object"]:
            raise Refused(f"{contract} is abstract or an interface: it has no code")
        if made.get("linkReferences") or "__$" in made["object"]:
            raise Refused("the text uses a library with external functions: make them internal")
        holes = {r["start"]: r["length"] for refs in (made.get("immutableReferences") or {}).values()
                 for r in refs}
        code, _ = split_metadata(bytes.fromhex(made["object"]))
        self.methods = evm.get("methodIdentifiers", {})
        self.got, self.target = Code(code, holes), target
        self.found, self.fits = matched(target, self.got)
        self.share = sum(s for s, f in zip(target.sizes, self.found) if f) / max(1, len(target.code))
        there, here = bytearray(target.code), bytearray(code)
        for p, n in holes.items():
            there[p:p + n] = here[p:p + n] = bytes(n)
        self.same = there == here
        self.immutables = [target.code[p:p + n].hex() for p, n in sorted(holes.items())]
        self.text, self.contract, self.version, self.settings = text, contract, version, settings

    def assembly(self):
        """The share of the text that is assembly."""
        n = sum(int(x["src"].split(":")[1]) for x in nodes(self.ast) if x["nodeType"] == "InlineAssembly")
        return n / len(self.text.encode())

    def judge(self):
        """Refuses a text that says more than the bytes prove. A constructor ran once and is not in
        the bytes; it stays only if the bytes are not the same without it."""
        extra = judge_text(self.ast, self.contract, len(self.text.encode()), self.target.code,
                           self.settings["optimizer"])
        if not extra:
            return
        raw = self.text.encode()
        for n in sorted(extra, key=lambda n: -int(n["src"].split(":")[0])):
            at, size = map(int, n["src"].split(":")[:2])
            raw = raw[:at] + raw[at + size:]
        try:
            bare = Result(self.target, self.version, raw.decode(), self.contract, self.settings).same
        except Refused:
            bare = False
        if bare:
            raise Refused("the constructor ran once and is not in the bytes, and they are the same "
                          "without it: take it out")
