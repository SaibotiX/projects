"""Behaviour of the service on small programs made here. Run: python3 tests/test_runsagain.py"""

import copy
import json
import lzma
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from runsagain import ed25519, pages                                # noqa: E402
from runsagain.build import Refused, build                          # noqa: E402
from runsagain.ledger import Ledger, block_hash, message            # noqa: E402
from runsagain.machine import play                                  # noqa: E402
from runsagain.pieces import Pieces, text_hash                      # noqa: E402
from runsagain.repair import sha256                                 # noqa: E402
from runsagain.site import Site                                     # noqa: E402

# A program of the old kind: a guessing game with a table of words, and one thing nobody can compile.
GUESS = r"""/* guess, by Ada Miller, 1988 */
#include <stdio.h>
#include <sgtty.h>
int tries;
main(argc, argv) char **argv; {
	static int greet();
	char line[80];
	greet();
	while (gets(line)) {
		tries++;
		if (line[0] == 'q') quit();
		else if (line[0] == 'h') help();
		else if (line[0] == '!') deep(atoi(line + 1));
		else judge(atoi(line));
	}
}
greet() { printf("I think of a number.\n"); }
judge(n) { if (n < 42) low(); else if (n > 42) high(); else won(); }
low() { printf("Too small.\n"); }
high() { printf("Too large.\n"); }
won() { printf("Right after %d tries.\n", tries); }
help() { printf("Type a number, or q.\n"); }
deep(n) { char *p = 0; if (n == 7) ((int (*)())p)(); printf("%d\n", n); }
quit() { printf("Goodbye.\n"); exit(0); }
"""
FIX = {"file": "guess.c", "old": "\tstatic int greet();\n", "new": "\tint greet();\n", "why": "static has no place inside a function today"}
ABOUT = {"what": "lets you guess a number", "how": "Type a number and Enter.", "author": "Ada Miller", "year": 1988, "proof": "by Ada Miller, 1988"}
GAME = [{"keys": "12{enter}90{enter}42{enter}", "shows": ["Right after 3 tries."]}, {"keys": "h{enter}q{enter}", "shows": ["Type a number, or q.", "Goodbye."]}]
REPAIR = {"piece": "t/guess", "changes": [FIX], "recipe": {"main": "guess.c"}, "about": ABOUT, "examples": GAME, "as": "kelp"}
READER = r"""/* echo2, by Bo Lind, 1990 */
#include <stdio.h>
#include <lineread.h>
main() { char *s; while (s = lineread("say: ")) show(s); }
show(s) char *s; { printf("you said %s\n", s); }
"""
PART = {"kind": "part", "name": "small-lineread", "says": "Asks for one line with a prompt, as the old lineread library did.",
        "files": {"lineread.h": "char *lineread(const char *);\n",
                  "lineread.c": '#include <stdio.h>\n#include <string.h>\nchar *lineread(const char *p)\n{\n\tstatic char b[200];\n\tprintf("%s", p);\n'
                                '\tif (!fgets(b, 200, stdin))\n\t\treturn 0;\n\tb[strcspn(b, "\\n")] = 0;\n\treturn b;\n}\n'},
        "test": '#include <lineread.h>\n#include <stdio.h>\nint main(void) { printf("ready\\n"); return lineread != 0 ? 0 : 1; }\n', "shows": ["ready"]}


def world(folder, texts):
    """A list of pieces out of {id: (file name, text)}."""
    lines, db = [], sqlite3.connect(folder / "texts.db")
    db.execute("create table texts(id text primary key, text blob)")
    for i, (name, text) in texts.items():
        files = {name: text}
        lines.append({"id": i, "name": i.split("/")[1], "year": 1988, "shelf": "games", "lines": text.count("\n"), "licence": "BSD", "says": "", "collection": "test",
                      "from": "https://example.org", "sha256": text_hash(files), "mine": True})
        stored = {"files": files, "made": [], "script_says": "a.c:1: error: old", "recipe": None, "licence_says": "", "author": ""}
        db.execute("insert into texts values(?,?)", (i, lzma.compress(json.dumps(stored).encode())))
    db.commit()
    db.close()
    (folder / "list.xz").write_bytes(lzma.compress("".join(json.dumps(d) + "\n" for d in lines).encode()))
    return Pieces(folder / "list.xz", folder / "texts.db")


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.now = 1000.0
        self.pieces = world(self.folder, {"t/guess": ("guess.c", GUESS), "t/echo2": ("echo2.c", READER)})
        self.site = Site(self.pieces, self.folder / "data", lambda: self.now)

    def tearDown(self):
        self.site.only.close()
        shutil.rmtree(self.folder)

    def mine(self, who="a", **d):
        return self.site.mine(d | {"secret": who * 16})

    def refused(self, words, call, *a, **k):
        with self.assertRaises(Refused) as r:
            call(*a, **k)
        self.assertIn(words, str(r.exception))

    def points(self, who):
        return self.site.ledger.points.get("site-" + sha256("runsagain miner " + who * 16)[:40], 0)


class Mining(Base):
    def test_a_repair_runs_and_anybody_can_check_the_ledger(self):
        out = self.mine(**REPAIR)
        self.assertEqual((out["mined"], out["reached"]), (1, 8))
        other = Ledger(self.pieces, self.site.ledger.blocks[0])
        other.add(self.site.ledger.blocks[1])
        self.assertEqual(other.points, self.site.ledger.points)
        self.assertIn("Ada Miller, 1988", pages.who(self.site, self.site.program("t/guess")))

    def test_the_same_text_gives_the_same_bytes(self):
        text = {"guess.c": GUESS.replace("static int greet", "int greet").encode()}
        self.assertEqual(build(text, {"main": "guess.c"})[0], build(text, {"main": "guess.c"})[0])

    def test_a_changed_ledger_is_refused(self):
        self.mine(**REPAIR)
        for change in ({"as": "thief"}, {"time": 5}, {"miner": "site-" + "0" * 40}):
            b = copy.deepcopy(self.site.ledger.blocks[1]) | change
            fresh = Ledger(self.pieces, self.site.ledger.blocks[0])
            self.refused("block 1", fresh.add, b)
            b["hash"] = block_hash(b)
            self.refused("site's signature", fresh.add, b)

    def test_the_site_starts_again_where_it_was(self):
        self.mine(**REPAIR)
        self.site.only.close()
        self.site = Site(self.pieces, self.folder / "data", lambda: self.now)
        self.assertEqual(self.site.program("t/guess")["block"], 1)

    def test_a_visit_earns_what_nobody_reached_and_a_crash_moves_points(self):
        self.mine(**REPAIR)
        before = self.points("a")
        visit = {"kind": "visit", "piece": "t/guess"}
        self.refused("reaches no old function", self.mine, "b", **visit, example={"keys": "12{enter}", "shows": ["Too small."]})
        self.assertEqual(self.mine("b", **visit, example={"keys": "!555{enter}", "shows": ["555"], "says": "goes deep"})["points"], 1)
        self.assertEqual(self.mine("c", **visit, example={"keys": "!7{enter}", "shows": ["nothing"]})["points"], 5)
        self.assertEqual(self.points("a"), before - 5)
        self.refused("crashes on an input", self.mine, "d", **REPAIR)
        mend = {"file": "guess.c", "old": "if (n == 7) ((int (*)())p)();", "new": "", "why": "a jump to nowhere"}
        out = self.mine("d", **REPAIR | {"changes": [FIX, mend]})
        self.assertEqual((out["points"], self.site.ledger.standing["t/guess"]), (5, 4))
        self.assertEqual(sum(self.site.ledger.points.values()), before + 1)

    def test_a_part_is_used_and_its_maker_gets_a_share(self):
        self.assertEqual(self.mine("p", **PART)["mined"], 1)
        body = {"piece": "t/echo2", "changes": [], "recipe": {"main": "echo2.c"}, "about": ABOUT | {"author": "Bo Lind", "year": 1990, "proof": "by Bo Lind, 1990"},
                "examples": [{"keys": "hi{enter}", "shows": ["you said hi"]}, {"keys": "a b{enter}", "shows": ["you said a b"]}]}
        self.refused("lineread.h", self.mine, "a", **body)
        out = self.mine("a", **body, parts=[1])
        self.assertEqual((out["points"], self.points("p")), (18, 4))


class Cheating(Base):
    def test_a_program_that_only_prints_what_the_manual_shows(self):
        fake = {"file": "guess.c", "old": "\tgreet();\n", "new": '\tputs("Right after 3 tries."); return 0;\n', "why": "makes it work"}
        self.refused("your changes put into the program", self.mine, **REPAIR | {"changes": [FIX, fake]} | {
            "examples": [{"keys": "", "shows": ["Right after 3 tries."]}] * 2})
        hidden = fake | {"new": '\t{ char *s = "Ujhiw#diwhu#6#wulhv1"; while (*s) putchar(*s++ - 3); } return 0;\n'}
        self.refused("reach 1 of the 9 old functions", self.mine, **REPAIR | {"changes": [FIX, hidden], "examples": [{"keys": "", "shows": ["after 3 tries"]}] * 2})

    def test_a_new_program_in_place_of_the_old_one(self):
        new = {"file": "new.c", "new": "int x;\n" * 80, "why": "a better version of it"}
        self.refused("Repair the old program", self.mine, **REPAIR | {"changes": [FIX, new]})

    def test_what_is_difficult_is_switched_off(self):
        off = {"file": "guess.c", "old": "won() {", "new": "#if 0\nwon() {", "why": "not needed at all"}
        self.refused("may not be switched off", self.mine, **REPAIR | {"changes": [FIX, off]})

    def test_what_was_cut_out_is_found_by_a_repair_that_leaves_more(self):
        cuts = [{"file": "guess.c", "old": s, "new": n, "why": "this did not work"} for s, n in (
            ('help() { printf("Type a number, or q.\\n"); }', "help() { }"), ('high() { printf("Too large.\\n"); }', "high() { }"),
            ('low() { printf("Too small.\\n"); }', "low() { }"))]
        lazy = REPAIR | {"changes": [FIX, *cuts], "examples": [GAME[0], {"keys": "h{enter}q{enter}", "shows": ["Goodbye."]}]}
        self.mine("x", **lazy)
        self.assertGreater(self.points("x"), 0)
        self.mine("a", **REPAIR)
        self.assertEqual((self.points("x"), self.site.ledger.standing["t/guess"]), (0, 2))
        self.refused("runs since block 2", self.mine, "x", **lazy)

    def test_examples_that_do_not_come_out(self):
        self.refused("does not show 'Too warm.'", self.mine, **REPAIR | {"examples": [GAME[1], {"keys": "3{enter}", "shows": ["Too warm."]}]})

    def test_a_program_that_crashes_when_somebody_else_types(self):
        trap = {"file": "guess.c", "old": "tries++;", "new": "tries++; if (tries == 6) deep(7);", "why": "counts the tries"}
        self.refused("keys are pressed at random", self.mine, **REPAIR | {"changes": [FIX, trap]})

    def test_a_foreign_block_under_another_name(self):
        secret = bytes([1]) * 32
        own = REPAIR | {"miner": ed25519.public(secret).hex(), "seen": self.site.ledger.head["hash"], "kind": "repair"}
        body = self.site.ledger.read("repair", own)
        text = message(self.site.ledger.blocks[0]["hash"], {"kind": "repair", "body": body, "as": "kelp", "seen": own["seen"], "next": ""})
        sig = ed25519.sign(secret, text.encode()).hex()
        self.refused("signature does not fit", self.site.mine, own | {"sig": sig, "as": "thief"})
        self.refused("signature does not fit", self.site.mine, own | {"sig": sig, "miner": ed25519.public(bytes([2]) * 32).hex()})
        self.site.place({"piece": "t/guess", "commit": sha256(sig)})
        self.assertIn("waiting", self.mine("t", **REPAIR))                 # somebody who saw it on the way comes later
        self.assertEqual(self.site.mine(own | {"sig": sig})["mined"], 1)
        self.assertEqual(self.site.ledger.blocks[1]["miner"], own["miner"])

    def test_text_that_reaches_for_this_computer(self):
        for line in ('#include "/etc/passwd"', '#include "/proc/1/cmdline"', '#include "../../../../etc/passwd"'):
            self.refused("file not found", self.site.attempt, {"piece": "t/guess", "recipe": {"main": "guess.c"},
                                                               "changes": [FIX | {"new": line + "\n\tint greet();\n"}]})
        self.refused("not the path", self.site.attempt, {"piece": "t/guess", "changes": [], "recipe": {"main": "/etc/passwd"}})


class Machine(unittest.TestCase):
    def run_c(self, text, **run):
        return play(build({"a.c": text.encode()}, {"main": "a.c"})[0], {}, [run])[0]

    def test_single_keys_time_and_the_alarm(self):
        o = self.run_c("""#include <stdio.h>
#include <sgtty.h>
#include <signal.h>
int rang; ring() { rang++; signal(SIGALRM, ring); alarm(1); }
main() { struct sgttyb t; int c; gtty(0, &t); t.sg_flags |= CBREAK; t.sg_flags &= ~ECHO; stty(0, &t);
signal(SIGALRM, ring); alarm(1); while ((c = getchar()) != 'q') printf("%c at %d\\n", c, rang); }""", keys="a{wait 2500}bq")
        self.assertEqual(o["screen"], "a at 0\nb at 2")
        self.assertTrue(o["end"].startswith("ended"))

    def test_curses_colours_and_lines(self):
        o = self.run_c("""#include <curses.h>
main() { initscr(); cbreak(); noecho(); keypad(stdscr, TRUE); box(stdscr, 0, 0); mvaddstr(1, 2, "here"); refresh();
mvprintw(2, 2, "%d", getch() == KEY_UP); refresh(); getch(); endwin(); }""", keys="{up}", size=[20, 5])
        self.assertEqual(o["screen"].split("\n")[:3], ["┌" + "─" * 18 + "┐", "│ here" + " " * 13 + "│", "│ 1" + " " * 16 + "│"])

    def test_a_table_that_another_file_fills(self):
        program, _ = build({"a.c": b"#include <stdio.h>\nint table[3]; main() { printf(\"%d here\\n\", table[2]); }", "b.c": b"int table[3] = {1, 2, 3};"}, {"main": "a.c"})
        self.assertEqual(play(program, {}, [{}])[0]["screen"], "3 here")

    def test_one_variable_in_two_files_and_a_long_jump(self):
        program, _ = build({"a.c": b'#include <setjmp.h>\n#include <stdio.h>\nint n; jmp_buf b; main() { if (setjmp(b)) { printf("%d back\\n", n); return 0; } n = 5; far(); }',
                            "b.c": b"#include <setjmp.h>\nint n; extern jmp_buf b; far() { n++; longjmp(b, 1); }"}, {"main": "a.c"})
        self.assertEqual(play(program, {}, [{}])[0]["screen"], "6 back")


if __name__ == "__main__":
    unittest.main()
