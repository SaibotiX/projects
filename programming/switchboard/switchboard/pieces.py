"""The predefined work. A shelf is a fixed list of switches or arguments; its hash stands in the ledger.

shelves/NAME/list.jsonl.xz     one piece a line, in the order in which their commands are opened
shelves/NAME/packages.txt      the exact versions of the programs it was made from
shelves/NAME/given.jsonl.xz    what a plain program could show already
shelves/NAME/manuals.json.xz   the whole manual of each command"""
import hashlib
import json
import lzma
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Shelf:
    def __init__(self, folder):
        self.folder, self.name = folder, os.path.basename(folder)
        raw = lzma.open(folder + "/list.jsonl.xz").read()
        self.packages = open(folder + "/packages.txt").read()
        self.sha256 = hashlib.sha256(raw + self.packages.encode()).hexdigest()
        self.pieces, self.commands = {}, {}
        for line in raw.decode().splitlines():
            piece = json.loads(line)
            command = " ".join(piece["command"])
            piece |= {"id": command + " " + piece["names"][0], "shelf": self.name}
            self.pieces[piece["id"]] = piece
            self.commands.setdefault(command, []).append(piece["id"])
        self.manuals = self.shown = None

    def manual(self, command):
        if self.manuals is None:
            self.manuals = json.loads(lzma.open(self.folder + "/manuals.json.xz").read())
        return self.manuals.get(command)

    def given(self, name):
        """What the plain program found: {commands, with, without, effect}, or None."""
        if self.shown is None:
            path = self.folder + "/given.jsonl.xz"
            entries = map(json.loads, lzma.open(path, "rt")) if os.path.exists(path) else ()
            self.shown = {entry["id"]: entry for entry in entries}
        return self.shown.get(name)


class Shelves(dict):
    """All shelves this copy of the program has, by their hash."""

    def __init__(self, folder=HERE + "/shelves"):
        for name in sorted(os.listdir(folder)):
            if os.path.exists(f"{folder}/{name}/list.jsonl.xz"):
                shelf = Shelf(f"{folder}/{name}")
                self[shelf.sha256] = shelf

    def named(self, name):
        return next((shelf for shelf in self.values() if shelf.name == name), None)


class Pieces:
    """The pieces of the shelves that stand in one ledger."""

    def __init__(self):
        self.shelves, self.all, self.commands = {}, {}, {}

    def put(self, shelf):
        self.shelves[shelf.name] = shelf
        self.all |= shelf.pieces
        self.commands |= shelf.commands

    def __contains__(self, name):
        return name in self.all

    def __getitem__(self, name):
        return self.all[name]

    def shelf(self, command):
        return self.shelves[self.all[self.commands[command][0]]["shelf"]]

    def work(self, command):
        return [name for name in self.commands[command] if self.all[name]["state"] == "open"]

    def manual(self, command):
        return self.shelf(command).manual(command) if command in self.commands else None

    def given(self, name):
        return self.shelves[self.all[name]["shelf"]].given(name)
