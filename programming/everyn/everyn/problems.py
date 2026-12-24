"""The fixed list of problems: two recipes for each number sequence, and the functions they use."""

import hashlib

from .kernel import Reader, define, read_functions
from .solution import Library


class Problem:
    def __init__(self, number, short, fast, title):
        self.number, self.short, self.fast, self.title = number, short, fast, title

    @property
    def oeis(self):
        return "A" + self.number[1:].zfill(6)


class Problems(Library):
    """Read from a text: definitions first, then lines "NUMBER | SHORT | FAST | TITLE"."""

    def __init__(self, path):
        super().__init__()
        with open(path, "rb") as f:
            data = f.read()
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.problems, self.order = {}, []
        definitions, _, lines = data.decode().partition("\n\n")
        reader = Reader.of_list(definitions)
        while reader.token:
            reader.take("def")
            define(read_functions(reader), self.functions)
        for line in lines.splitlines():
            if not line:
                continue
            number, short, fast, title = line.split(" | ", 3)
            for name, recipe in (("short", short), ("fast", fast)):
                define(read_functions(Reader(f"{number}.{name}(n) = {recipe}")), self.functions)
            self.problems[number] = Problem(number, short, fast, title)
            self.order.append(number)
