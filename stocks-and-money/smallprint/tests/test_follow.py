"""What happens to a sentence from one yearly report to the next."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from lives import follow
from sentences import sentences

BRIDGE = "We build long bridges over cold rivers in the far north of the country."
STRIKE = "A strike at our only factory could stop the delivery of steel to all our customers."
STRUCK = "A strike at our only factory has stopped the delivery of steel to all our customers."
STAFF = "At the end of the year 4,200 people worked for us in nine countries."
OTHER = "Our ferry line earns most of its money in the summer months from tourists."


def told(*years, whole=None):
    reports = [{"year": 2000 + i, "sentences": list(said), "whole": " ".join(said) + " " + (whole or {}).get(i, "")} for i, said in enumerate(years)]
    out = follow(reports)
    return {out["texts"][life["w"][-1]]: (life["born"], life["last"], len(life["w"])) for life in out["lives"]}, out


class Follow(unittest.TestCase):
    def test_a_sentence_lives_from_its_first_to_its_last_report(self):
        lives, _ = told([BRIDGE, OTHER], [BRIDGE, OTHER], [OTHER])
        self.assertEqual(lives, {BRIDGE: (0, 1, 1), OTHER: (0, 2, 1)})

    def test_new_figures_and_new_words_do_not_end_it(self):
        newer = STAFF.replace("4,200", "3,900")
        lives, out = told([STAFF, STRIKE], [newer, STRUCK])
        self.assertEqual(lives, {newer: (0, 1, 2), STRUCK: (0, 1, 2)})
        self.assertEqual([[out["texts"][w] for w in pair[1:]] for pair in out["true"]], [[STRIKE, STRUCK]])

    def test_words_that_moved_into_the_notes_are_not_gone(self):
        lives, _ = told([BRIDGE, OTHER], [OTHER], whole={1: "Note 4. " + BRIDGE})
        self.assertEqual(lives[BRIDGE][:2], (0, 1))

    def test_an_unlike_sentence_is_a_new_one(self):
        lives, _ = told([BRIDGE], [OTHER])
        self.assertEqual(lives, {BRIDGE: (0, 0, 1), OTHER: (1, 1, 1)})


class Sentences(unittest.TestCase):
    def test_an_old_report_with_tables_page_breaks_and_cut_words(self):
        text = f"""ITEM 1.  BUSINESS

     {BRIDGE.replace("rivers ", "rivers" + chr(10))}  The Company, Inc. sells them to govern-
ments that ask for them.  The governments pay late.

     Sales          1994        1993
     Bridges       1,204         980

ITEM 8.  FINANCIAL STATEMENTS

     These accounts were made in the way that accounts are always made here.
"""
        self.assertEqual(sentences(text.replace("  The gov", "\n\n<PAGE>   4\n\nThe gov"), False), [
            BRIDGE, "The Company, Inc. sells them to governments that ask for them."])

    def test_a_new_report_in_markdown(self):
        text = f"**Item 1A. Risk Factors**\n\n*{STRIKE}* {BRIDGE}\n\n| Sales | 1,204 |\n| --- | --- |\n\n| • | {OTHER} |"
        self.assertEqual(sentences(text, True), [STRIKE, BRIDGE, OTHER])


if __name__ == "__main__":
    unittest.main()
