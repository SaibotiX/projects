"""Behaviour of the service, tried from outside. Needs root/ and bubblewrap: python3 -m unittest discover -s tests"""
import copy
import hashlib
import json
import lzma
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from switchboard import ed25519, pages
from switchboard.judge import Refused, judge
from switchboard.ledger import Ledger, block_hash, canonical, message
from switchboard.pieces import Shelves
from switchboard.site import Site
from switchboard.switches import marked, switches

SAYS = "Guests with the same number stay in the order in which they came."
GUESTS = [{"name": "guests.txt", "text": "ann 33333\nZoe 11111\nbob 33333\nAda 11111\n"}]
STABLE = {"files": GUESTS, "switch": ["-s"], "rest": ["-k2,2n", "guests.txt"], "says": SAYS}
REVERSE = {"files": GUESTS, "switch": ["-r"], "rest": ["guests.txt"], "says": SAYS}
ARGUMENTS = [("sorted", "key"), ("json.dumps", "indent"), ("tempfile.mkdtemp", "prefix"), ("zip", "strict")]
LIST = [("sort", "-s", "", "open"), ("sort", "-r", "", "open"), ("sort", "-c", "", "open"), ("sort", "-R", "", "open"), ("sort", "-k", "KEYDEF", "open"),
        ("ls", "-l", "", "open"), ("ls", "-a", "", "given"), ("date", "-u", "", "open"), ("tar", "-x", "", "open"), ("mktemp", "-d", "", "open"), ("cut", "-f", "LIST", "open")]


def fields(command, name, value, state):
    return {"command": [command], "package": "coreutils", "names": [name], "value": value, "manual": "<b>what it does</b>", "state": state}


def entry(switch, rest, files=GUESTS, **more):
    return {"files": files, "switch": switch, "rest": rest, "says": SAYS, **more}


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        base = self.folder.name
        rows = [fields(*row) for row in LIST]
        python = [fields(call, name, "", "open") | {"kind": "python"} for call, name in ARGUMENTS]
        for shelf, lines in (("commands", rows), ("python", python)):
            os.makedirs(f"{base}/shelves/{shelf}")
            with lzma.open(f"{base}/shelves/{shelf}/list.jsonl.xz", "wt") as out:
                out.writelines(json.dumps(line) + "\n" for line in lines)
            with lzma.open(f"{base}/shelves/{shelf}/manuals.json.xz", "wt") as out:
                out.write(json.dumps({"sort": "NAME\n  sort - sort lines\n\n"}))
            with open(f"{base}/shelves/{shelf}/packages.txt", "w") as out:
                out.write(shelf + "\n")
        self.shelves, self.now = Shelves(base + "/shelves"), 1_800_000_000
        self.site = Site(self.shelves, base + "/data", lambda: self.now)
        self.pieces = self.site.pieces

    def refused(self, words, call, *given):
        with self.assertRaises(Refused) as caught:
            call(*given)
        self.assertIn(words, str(caught.exception))

    def judge(self, piece, given):
        return judge(self.pieces[piece], given)

    def signed(self, secret, piece, given, choice=""):
        key = hashlib.sha256(secret.encode()).digest()
        d = {"piece": piece, "entry": given, "seen": self.site.ledger.head["hash"], "next": choice}
        text = message(self.site.ledger.blocks[0]["hash"], d)
        return d | {"miner": ed25519.public(key).hex(), "sig": ed25519.sign(key, text.encode()).hex()}


class Experiments(Case):
    def test_a_switch_that_matters_is_shown(self):
        result = self.judge("sort -s", STABLE)
        self.assertEqual(result["effect"], ["out"])
        self.assertEqual(result["with"]["out"]["text"].split()[0], "Zoe")
        self.assertEqual(result["without"]["out"]["text"].split()[0], "Ada")

    def test_no_difference_is_refused(self):
        self.refused("no difference", self.judge, "sort -s", entry(["-s"], ["guests.txt"]))

    def test_an_operand_or_a_second_switch_cannot_pass_as_the_effect(self):
        self.refused("is not a value", self.judge, "sort -s", entry(["-s", "guests.txt"], []))
        self.refused("belongs into rest", self.judge, "sort -s", entry(["-s", "-r"], ["guests.txt"]))
        self.refused("must begin with", self.judge, "sort -s", entry(["-sr"][:0] + ["-r"], ["guests.txt"]))
        self.refused("before is only", self.judge, "sort -s", entry(["-s"], ["guests.txt"], before=["-o"]))
        self.refused("instead is only", self.judge, "sort -s", entry(["-s"], ["guests.txt"], instead=["-r"]))

    def test_bundled_switches_are_not_one_switch(self):
        self.refused("no value", self.judge, "sort -s", entry(["-sr"], ["guests.txt"]))

    def test_a_misunderstood_command_shows_nothing(self):
        self.refused("does not understand", self.judge, "cut -f", entry(["-f1"], ["guests.txt"]))
        self.refused("does not understand", self.judge, "sort -k", entry(["-k", "0x"], ["--nonsense"]))

    def test_chance_and_clock_are_refused(self):
        self.refused("changes from one run", self.judge, "sort -R", entry(["-R"], ["guests.txt"], [{"name": "guests.txt", "text": "\n".join(map(str, range(60)))}]))
        self.refused("", self.judge, "date -u", entry(["-u"], [], [], env={"TZ": "Asia/Tokyo"}))

    def test_failing_counts_only_with_a_calm_scene(self):
        given = entry(["-c"], ["guests.txt"])
        self.refused("add calm", self.judge, "sort -c", given)
        self.assertIn("exit", self.judge("sort -c", given | {"calm": [{"name": "guests.txt", "text": "a\nb\n"}]})["effect"])

    def test_instead_serves_commands_that_need_a_mode(self):
        given = entry(["-x"], ["-f", "a.tar"], setup=[["tar", "cf", "a.tar", "guests.txt"], ["rm", "guests.txt"]])
        self.refused("without the switch", self.judge, "tar -x", given)
        self.assertIn("file guests.txt", self.judge("tar -x", given | {"instead": ["-t"]})["effect"])

    def test_the_box_has_no_network_no_processes_and_no_way_out(self):
        for step in (["sh", "-c", "ls /proc/1"], ["sh", "-c", "ls " + os.path.dirname(os.path.dirname(os.path.abspath(__file__)))],
                     ["bash", "-c", "echo > /dev/tcp/127.0.0.1/22"], ["sh", "-c", "echo x > /usr/bin/sort"]):
            self.refused("setup step", self.judge, "sort -s", STABLE | {"setup": [step]})
        self.refused("must be relative", self.judge, "sort -s", STABLE | {"files": [{"name": "../x", "text": ""}]})


class Arguments(Case):
    def setUp(self):
        super().setUp()
        self.site.extend("python")

    def argue(self, piece, code, **more):
        return self.judge(piece, {"code": code, "says": SAYS, **more})

    def test_an_argument_is_cut_out_by_the_site(self):
        result = self.argue("sorted key", "print(sorted(['b', 'A'], key=str.upper, reverse=True))\nprint(sorted('ba'))\nprint(sorted(['b', 'Z', 'a'], reverse=False))"
                            .replace("['b', 'A']", "['b', 'Z', 'a']"))
        self.assertEqual(result["commands"][1][0].splitlines()[0], "print(sorted(['b', 'Z', 'a'], reverse=True))")
        self.assertEqual(result["effect"], ["out"])

    def test_only_the_argument_may_make_the_difference(self):
        self.refused("does not go to", self.argue, "json.dumps indent", "class json:\n  def dumps(x, indent=0): return indent\nprint(json.dumps(1, indent=5))")
        self.refused("plain value", self.argue, "json.dumps indent", "import json\njson.dumps(1, indent=print('x'))")
        self.refused("own text", self.argue, "json.dumps indent", "import json, sys\nprint(sys._getframe().f_code.co_consts)\njson.dumps(1, indent=2)")
        self.refused("exactly one call", self.argue, "json.dumps indent", "import json\nprint(json.dumps([1], indent=2), json.dumps([2], indent=3))")
        self.refused("no difference", self.argue, "json.dumps indent", "import json\nprint(json.dumps(1, indent=2))")

    def test_an_error_has_to_be_caught_and_chance_is_refused(self):
        self.refused("catch it", self.argue, "zip strict", "print(list(zip([1], [], strict=True)))")
        self.argue("zip strict", "try:\n    print(list(zip([1], [], strict=True)))\nexcept ValueError as problem:\n    print(problem)")
        self.refused("one run to the next", self.argue, "tempfile.mkdtemp prefix", "import tempfile\nprint(tempfile.mkdtemp(prefix='x'))")

    def test_a_shelf_is_added_once_and_checked(self):
        self.refused("adds a shelf", self.site.extend, "python")
        self.site.mine({"piece": "json.dumps indent", "secret": "a secret of some length", "entry": {"code": "import json\nprint(json.dumps([1], indent=2))", "says": SAYS}})
        again = Ledger(self.shelves, self.site.ledger.blocks[0])
        for block in self.site.ledger.blocks[1:]:
            again.add(block)
        self.assertIn("<b>indent=2</b>", pages.page(self.site, "/json.dumps/indent", "h"))


class Mining(Case):
    def test_blocks_are_checked_again_by_anybody(self):
        self.site.mine(self.signed("a", "sort -s", STABLE))
        self.site.mine({"piece": "sort -r", "entry": REVERSE, "secret": "a secret of some length"})
        again = Ledger(self.shelves, self.site.ledger.blocks[0])
        for block in self.site.ledger.blocks[1:]:
            again.add(copy.deepcopy(block))
        self.assertEqual(again.points, self.site.ledger.points)
        self.assertEqual(len(Site(self.shelves, self.site.folder).ledger.blocks), 3)

    def test_theft_is_refused(self):
        good = self.signed("a", "sort -s", STABLE)
        thief = ed25519.public(b"t" * 32).hex()
        self.refused("signature does not fit", self.site.mine, good | {"miner": thief})
        self.site.mine(good)
        self.refused("shown in block 1", self.site.mine, self.signed("t", "sort -s", STABLE))
        self.refused("shown in block 1", self.site.mine, good)
        self.refused("by a plain program", self.site.mine, self.signed("t", "ls -a", STABLE))

    def test_a_place_protects_whoever_signed_first(self):
        good = self.signed("a", "sort -s", STABLE)
        self.site.place({"piece": "sort -s", "commit": hashlib.sha256(good["sig"].encode()).hexdigest()})
        self.refused("before you", self.site.mine, self.signed("t", "sort -s", STABLE))
        self.site.mine(good)
        self.site.place({"piece": "sort -r", "commit": "0" * 64})
        self.now += 121
        self.refused("a short while ago", self.site.place, {"piece": "sort -r", "commit": "1" * 64})
        self.site.mine(self.signed("t", "sort -r", REVERSE))

    def test_a_reused_scene_pays_its_maker_and_nobody_pays_themselves(self):
        self.site.mine(self.signed("a", "sort -s", STABLE))
        self.assertEqual(self.site.mine(self.signed("a", "sort -r", REVERSE))["points"], 100)
        got = self.site.mine(self.signed("b", "sort -k", entry(["-k", "2,2nr"], ["guests.txt"])))
        self.assertEqual((got["points"], got["scene_from_block"]), (90, 1))

    def test_a_changed_ledger_is_noticed(self):
        self.site.mine(self.signed("a", "sort -s", STABLE))
        block = self.site.ledger.blocks[1]
        for change in ({"points": 500}, {"miner": ed25519.public(b"t" * 32).hex()}, {"entry": block["entry"] | {"says": SAYS + "!"}},
                       {"entry": entry(["-s"], ["guests.txt"])}, {"from": 1}):
            false = block | change
            self.refused("block 1", Ledger(self.shelves, self.site.ledger.blocks[0]).add, false)
            false["hash"] = block_hash(false)
            false["site_sig"] = ed25519.sign(self.site.key, false["hash"].encode()).hex()
            self.refused("block 1", Ledger(self.shelves, self.site.ledger.blocks[0]).add, false)

    def test_pages_show_what_agents_wrote_as_text(self):
        nasty = STABLE | {"says": "<script>alert(1)</script> and more words here"}
        self.site.mine({"piece": "sort -s", "entry": nasty, "secret": "a secret of some length"})
        for path in ("/", "/sort", "/sort/-s", "/ledger", "/sort/-r", "/about"):
            page = pages.page(self.site, path, "<i>host")
            self.assertNotIn("<script", page)
            self.assertNotIn("<b>what", page)
        self.assertIn("Zoe 11111", pages.page(self.site, "/sort/-s", "h"))
        self.assertIsNone(pages.page(self.site, "/nothing", "h"))


class Manuals(unittest.TestCase):
    def test_switches_are_read_out_of_a_manual_page(self):
        page = b""".TH X 1
.SH OPTIONS
.TP
\\fB\\-a\\fR, \\fB\\-\\-all\\fR
show everything
.TP
\\fB\\-o\\fIfile\\fR
write there
.TP
\\fB\\-\\-size\\fR=\\fINUM\\fR
at most this
"""
        found = [(s["names"], s["value"], s["manual"]) for s in switches(marked(page))]
        self.assertEqual(found, [(["-a", "--all"], "", "show everything"), (["-o"], "file", "write there"), (["--size"], "NUM", "at most this")])


if __name__ == "__main__":
    unittest.main()
