"""The rules, without a chain or a browser."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house import cheque  # noqa: E402
from house.table import GOODS, LETTER, Refused, Table, shuffled, worth  # noqa: E402


def key(n: int) -> str:
    return cheque.enc(cheque.mul(n, cheque.G)).hex()


def table() -> Table:
    t = Table("t", "host")
    for i in range(4):
        t.sit(f"P{i}", key(i + 2), key(i + 20), f"token-{i}".ljust(40, "x"), False, f"{i:032x}")
    t.begin("host")
    t.coins_dealt({}, 0)
    return t


class Rules(unittest.TestCase):
    def test_every_pair_of_a_kind_is_a_point(self):
        self.assertEqual([worth(["tea"] * n + ["salt"]) for n in range(6)], [0, 0, 1, 3, 6, 10])

    def test_the_shuffle_follows_from_the_promised_seed_and_every_seat(self):
        t = table()
        fair = shuffled(t.seed, [s.salt for s in t.seats])
        self.assertEqual([sorted(s.cards) for s in t.seats], [sorted(fair[i * 4:i * 4 + 4]) for i in range(4)])
        self.assertNotEqual(fair, shuffled(t.seed, ["0" * 32] + [s.salt for s in t.seats][1:3] + ["1" * 32]))

    def test_two_refusals_end_a_turn_and_silence_does_too(self):
        t = table()
        offer = {"do": "offer", "to": 1, "gives": [t.seats[0].cards[0]], "wants": [], "cheques": -1}
        for _ in range(2):
            t.act(0, offer, 0)
            t.act(1, {"do": "answer", "yes": False}, 0)
        self.assertEqual(t.turn, 1)
        t.tick(1000)
        self.assertEqual(t.turn, 2)

    def test_cards_change_hands_only_when_the_cheque_was_found_good(self):
        t = table()
        card = t.seats[1].cards[0]
        t.act(0, {"do": "offer", "to": 1, "gives": [], "wants": [card], "cheques": 1}, 0)
        t.act(1, {"do": "answer", "yes": True}, 0)
        t.act(0, {"do": "pay", "numbers": ["ab" * 32], "letters": ["x" * LETTER]}, 0)
        t.act(1, {"do": "take", "good": False}, 0)
        self.assertEqual((len(t.seats[0].cards), t.seats[0].written, t.papers), (4, 0, {}))

    def test_nobody_else_learns_the_fate_of_a_cheque_before_the_end(self):
        t = table()
        t.papers["ab" * 32] = {"payer": 0, "payee": 1, "state": "bounced", "day": 1, "mark": "m"}
        self.assertEqual(t.view(1, 0)["papers"][0]["state"], "bounced")
        self.assertNotIn("state", t.view(0, 0)["papers"][0])
        self.assertIsNone(t.view(0, 0)["fair"])

    def test_impossible_moves_are_refused(self):
        t = table()
        missing = next(g for g in GOODS if g not in t.seats[1].cards)
        for who, move in ((1, {"do": "pass"}), (0, {"do": "offer", "to": 1, "gives": [], "wants": [missing], "cheques": 1}),
                          (0, {"do": "offer", "to": 1, "gives": [], "wants": [t.seats[1].cards[0]], "cheques": 5}),
                          (0, {"do": "say", "to": 1, "letter": "short"}), (0, {"do": "seat_of"}), (0, {"do": "beside", "to": 1, "about": 2})):
            with self.assertRaises(Refused, msg=move):
                t.act(who, move, 0)


if __name__ == "__main__":
    unittest.main()
