"""Reads Ethereum code: instructions, chunks, functions. Only reads; nothing here runs a contract.

A chunk is a piece of code between two jump targets or jumps. In it every address of a jump target
is written as "@", so that the same source gives the same chunk wherever the compiler puts it.
"""

import re

NAMES = {0x00: "STOP", 0x01: "ADD", 0x02: "MUL", 0x03: "SUB", 0x04: "DIV", 0x05: "SDIV", 0x06: "MOD",
         0x07: "SMOD", 0x08: "ADDMOD", 0x09: "MULMOD", 0x0a: "EXP", 0x0b: "SIGNEXTEND", 0x10: "LT",
         0x11: "GT", 0x12: "SLT", 0x13: "SGT", 0x14: "EQ", 0x15: "ISZERO", 0x16: "AND", 0x17: "OR",
         0x18: "XOR", 0x19: "NOT", 0x1a: "BYTE", 0x1b: "SHL", 0x1c: "SHR", 0x1d: "SAR", 0x1e: "CLZ",
         0x20: "KECCAK256", 0x30: "ADDRESS", 0x31: "BALANCE", 0x32: "ORIGIN", 0x33: "CALLER",
         0x34: "CALLVALUE", 0x35: "CALLDATALOAD", 0x36: "CALLDATASIZE", 0x37: "CALLDATACOPY",
         0x38: "CODESIZE", 0x39: "CODECOPY", 0x3a: "GASPRICE", 0x3b: "EXTCODESIZE",
         0x3c: "EXTCODECOPY", 0x3d: "RETURNDATASIZE", 0x3e: "RETURNDATACOPY", 0x3f: "EXTCODEHASH",
         0x40: "BLOCKHASH", 0x41: "COINBASE", 0x42: "TIMESTAMP", 0x43: "NUMBER", 0x44: "PREVRANDAO",
         0x45: "GASLIMIT", 0x46: "CHAINID", 0x47: "SELFBALANCE", 0x48: "BASEFEE", 0x49: "BLOBHASH",
         0x4a: "BLOBBASEFEE", 0x50: "POP", 0x51: "MLOAD", 0x52: "MSTORE", 0x53: "MSTORE8",
         0x54: "SLOAD", 0x55: "SSTORE", 0x56: "JUMP", 0x57: "JUMPI", 0x58: "PC", 0x59: "MSIZE",
         0x5a: "GAS", 0x5b: "JUMPDEST", 0x5c: "TLOAD", 0x5d: "TSTORE", 0x5e: "MCOPY", 0x5f: "PUSH0",
         0xf0: "CREATE", 0xf1: "CALL", 0xf2: "CALLCODE", 0xf3: "RETURN", 0xf4: "DELEGATECALL",
         0xf5: "CREATE2", 0xfa: "STATICCALL", 0xfd: "REVERT", 0xfe: "INVALID", 0xff: "SELFDESTRUCT"}
NAMES |= {0x60 + i: f"PUSH{i + 1}" for i in range(32)} | {0x80 + i: f"DUP{i + 1}" for i in range(16)}
NAMES |= {0x90 + i: f"SWAP{i + 1}" for i in range(16)} | {0xa0 + i: f"LOG{i}" for i in range(5)}
POPS_PUSHES = {}
for _ops, _in, _out in (
        ((0x00, 0x5b, 0xfe), 0, 0), ((*range(0x01, 0x08), 0x0a, 0x0b, *range(0x10, 0x15), 0x16, 0x17,
        0x18, 0x1a, 0x1b, 0x1c, 0x1d, 0x20), 2, 1), ((0x08, 0x09, 0xf0), 3, 1),
        ((0x15, 0x19, 0x1e, 0x31, 0x35, 0x3b, 0x3f, 0x40, 0x49, 0x51, 0x54, 0x5c), 1, 1),
        ((0x30, 0x32, 0x33, 0x34, 0x36, 0x38, 0x3a, 0x3d, *range(0x41, 0x49), 0x4a, 0x58, 0x59, 0x5a,
        0x5f), 0, 1), ((0x37, 0x39, 0x3e, 0x5e), 3, 0), ((0x3c,), 4, 0), ((0x50, 0x56, 0xff), 1, 0),
        ((0x52, 0x53, 0x55, 0x57, 0x5d, 0xf3, 0xfd), 2, 0), ((0xf1, 0xf2), 7, 1),
        ((0xf4, 0xfa), 6, 1), ((0xf5,), 4, 1)):
    for _o in _ops:
        POPS_PUSHES[_o] = (_in, _out)
for _i in range(5):
    POPS_PUSHES[0xa0 + _i] = (2 + _i, 0)
ENDS = {0x00, 0x56, 0xf3, 0xfd, 0xfe, 0xff}
METADATA = re.compile(rb"[\xa1-\xa4].{0,60}?\x64solc\x43(...)(?:\x6cexperimental\xf5)?", re.S)


def split_metadata(code):
    """(code without the note the compiler leaves at its end, version in that note or None)."""
    if len(code) < 4:
        return code, None
    n = int.from_bytes(code[-2:], "big")
    note = code[-2 - n:-2] if n + 2 <= len(code) else b""
    m = METADATA.fullmatch(note)
    return (code[:-2 - n], ".".join(map(str, m.group(1)))) if m else (code, None)


def instructions(code):
    """[(position, opcode, argument bytes or None)]"""
    out, i = [], 0
    while i < len(code):
        op = code[i]
        n = op - 0x5f if 0x60 <= op <= 0x7f else 0
        out.append((i, op, code[i + 1:i + 1 + n] if n else None))
        i += 1 + n
    return out


class Code:
    """Code without metadata. "holes" are the places of immutable values: {position: length}."""

    def __init__(self, code, holes=None):
        self.code, holes = code, holes or {}
        self.width = 1 if len(code) < 256 else 2    # bytes in which the compiler writes jump targets
        self.ins = instructions(code)
        self.dests = {p for p, op, _ in self.ins if op == 0x5b}
        self.blocks, now = [], []           # lists of instructions
        for x in self.ins:
            if x[1] == 0x5b and now:
                self.blocks.append(now)
                now = []
            now.append(x)
            if x[1] in ENDS or x[1] == 0x57:
                self.blocks.append(now)
                now = []
        if now:
            self.blocks.append(now)
        self.at = {b[0][0]: k for k, b in enumerate(self.blocks)}
        self.holes = holes
        self.chunks = [self.chunk(b) for b in self.blocks]
        self.sizes = [b[-1][0] + 1 + len(b[-1][2] or b"") - b[0][0] for b in self.blocks]

    def show(self, x):
        p, op, arg = x
        if arg is None:
            return NAMES.get(op, f"0x{op:02x}")
        if p + 1 in self.holes:
            return "PUSH32 <immutable>"
        if len(arg) == self.width and int.from_bytes(arg, "big") in self.dests:
            return f"PUSH{len(arg)} @{int.from_bytes(arg, 'big'):x}"
        return f"{NAMES[op]} 0x{arg.hex()}"

    def chunk(self, block):
        return "\n".join(re.sub(r"@[0-9a-f]+", "@", self.show(x)) for x in block)

    def entries(self):
        """{selector: position where its function starts}, from the chooser at the start."""
        long, short = {}, []
        for k, (p, op, sel) in enumerate(self.ins):
            # "DUP1; PUSH4 selector; EQ; PUSH2 target; JUMPI", some versions with another DUP inside.
            if op not in (0x60, 0x61, 0x62, 0x63):
                continue
            rest = [x for x in self.ins[k + 1:k + 5] if x[1] not in (0x80, 0x81)]
            if len(rest) >= 3 and rest[0][1] == 0x14 and rest[1][1] in (0x60, 0x61) and rest[2][1] == 0x57:
                to = int.from_bytes(rest[1][2], "big")
                if to in self.dests and len(sel) > 2:
                    long.setdefault(sel.hex().rjust(8, "0"), to)
                elif to in self.dests:
                    short.append((p, sel.hex().rjust(8, "0"), to))
        # Selectors with leading zeros look like any small number, but stand before all functions.
        first = min(long.values(), default=0)
        return dict(sorted((long | {s: to for p, s, to in short if p < first}).items(), key=lambda x: x[1]))

    def numbers(self):
        """The numbers that may be hashes of names: of functions and errors, and of events."""
        four = {arg.hex() for _, op, arg in self.ins if op == 0x63} | set(self.entries())
        long = {arg.hex() for _, op, arg in self.ins if op == 0x7f}
        four |= {n[:8] for n in long if n[8:] == "0" * 56}
        return four - {"ffffffff", "4e487b71"}, long

    def reach(self, start, limit=4000):
        """Numbers of the blocks that can run from a position; follows constant jumps only."""
        seen, out, todo = set(), set(), [(self.at.get(start), ())]
        while todo and len(seen) < limit:
            k, stack = todo.pop()
            if k is None or (k, stack[-12:]) in seen:
                continue
            seen.add((k, stack[-12:]))
            out.add(k)
            s, end, to = list(stack), None, None

            def pop():
                return s.pop() if s else None
            for p, op, arg in self.blocks[k]:
                if arg is not None:
                    v = int.from_bytes(arg, "big")
                    s.append(v if v in self.dests else None)
                elif 0x80 <= op <= 0x8f:
                    n = op - 0x7f
                    s.append(s[-n] if len(s) >= n else None)
                elif 0x90 <= op <= 0x9f:
                    n = op - 0x8e
                    s = [None] * (n - len(s)) + s
                    s[-1], s[-n] = s[-n], s[-1]
                else:
                    if op in (0x56, 0x57):
                        to = s[-1] if s else None
                    a, b = POPS_PUSHES.get(op, (0, 0))
                    for _ in range(a):
                        pop()
                    s += [None] * b
                end = op
            st = tuple(s[-60:])
            if end in (0x56, 0x57) and to is not None:
                todo.append((self.at.get(to), st))
            if end not in ENDS and k + 1 < len(self.blocks):
                todo.append((k + 1, st))
        return out

    def listing(self, numbers):
        out, last = [], None
        for k in sorted(numbers):
            if last is not None and k != last + 1:
                out.append("...")
            last = k
            line = f"{self.blocks[k][0][0]:x}: "
            out.append(line + "; ".join(self.show(x) for x in self.blocks[k]))
        return "\n".join(out)


def matched(target, got):
    """([chunk of the target has a like one in the other code], [the same the other way round]),
    each used once. Immutable values are empty in what the compiler gives and filled in on the chain."""
    there, here = [False] * len(target.chunks), [False] * len(got.chunks)
    free = {}
    for k, c in enumerate(target.chunks):
        free.setdefault(c, []).append(k)
    for k, c in enumerate(got.chunks):
        if free.get(c):
            there[free[c].pop()] = here[k] = True
    shapes = {}
    for k, c in enumerate(target.chunks):
        if not there[k]:
            shapes.setdefault(re.sub(r"PUSH32 \S+", "PUSH32", c), []).append(k)
    for k, c in enumerate(got.chunks):
        if not here[k] and "<immutable>" in c:
            like = re.compile(re.escape(c).replace(re.escape("<immutable>"), r"0x\w+"))
            for j in shapes.get(re.sub(r"PUSH32 \S+", "PUSH32", c), []):
                if not there[j] and like.fullmatch(target.chunks[j]):
                    there[j] = here[k] = True
                    break
    return there, here
