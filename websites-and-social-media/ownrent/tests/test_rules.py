"""What must hold whatever the hosts, visitors or the machine do. Needs no chain, no network and no clock."""

import json
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path

from ownrent import page as pages
from ownrent.book import LOST, Book
from ownrent.host import Host
from ownrent.keys import Key, Note, canon, digest
from ownrent.monero import Silence
from ownrent.page import NotAPage
from ownrent.purse import Refused

HOSTS = [Key(f"{i:064x}") for i in range(1, 6)]
PEN, STRANGER = Key("a" * 64), Key("b" * 64)
A, B, C, D, E = (h.id for h in HOSTS)
RENT, FIRST = 300, 20_000


def note(signers, **says):
    made = Note(canon(says), {})
    for key in HOSTS:
        if key.id in signers:
            made.add(key)
    return made


def purse(n, keepers, day=FIRST, signers=None):
    return note(signers or keepers, kind="purse", page="p", n=n, keepers=keepers, address=f"purse{n}", day=day)


def slip(signers, what, n, amounts, txid, through=0, day=FIRST, fee=10, since=0):
    return note(signers, kind="slip", page="p", what=what, purse=n, day=day, since=since, through=through, txid=txid, fee=fee,
                to=[{"who": w, "days": 0, "amount": a} for w, a in amounts.items()])


def have(host, day, by, awake=True):
    return note(by, kind="have", page="p", day=day, host=host, awake=awake, version="v")


def gift(txid, amount, day=FIRST):
    return {"txid": txid, "amount": amount, "day": day, "pid": ""}


def book(purses, slips=(), ins=None, haves=(), day=FIRST + 1, left=None):
    return Book({"rent": RENT, "hosts": [A, B, C, D, E]}, purses, slips, ins or {}, haves, day, 0, left or {})


class TheBook(unittest.TestCase):
    def test_rent_goes_only_to_hosts_that_another_host_saw_answering(self):
        haves = [have(A, FIRST, {B}), have(B, FIRST, {B}), have(C, FIRST, {A, B}), have(D, FIRST, {A})]
        now = book([purse(1, [A, B, C])], ins={1: [gift("g", 3000)]}, haves=haves)
        self.assertEqual(now.owed(), {A: 100, C: 100})  # B only praised itself, D is no keeper
        self.assertEqual(now.days_left(), (3000 - 200) // RENT)

    def test_a_sleeping_page_earns_its_hosts_nothing(self):
        self.assertEqual(book([purse(1, [A, B, C])], haves=[have(A, FIRST, {B}, awake=False)]).owed(), {})

    def test_the_book_adds_up_and_change_is_not_a_gift(self):
        ins = {1: [gift("g", 3000), gift("pay", 2690)]}
        paid = slip({A, B}, "rent", 1, {A: 100, B: 100, C: 100}, "pay", through=FIRST)
        totals = book([purse(1, [A, B, C])], [paid], ins).totals()
        self.assertEqual((totals["in"], totals["paid"], totals["fees"]), (3000, 300, 10))
        self.assertEqual(totals["left"], 2690)

    def test_a_payment_that_one_host_claims_alone_does_not_count(self):
        now = book([purse(1, [A, B, C])], [slip({A}, "rent", 1, {A: 999}, "x", through=FIRST)], {1: [gift("g", 3000)]})
        self.assertEqual(now.totals()["left"], 3000)

    def test_a_day_is_paid_once(self):
        haves = [have(h, d, {A, B, C} - {h}) for h in (A, B, C) for d in (FIRST, FIRST + 1)]
        paid = slip({A, B}, "rent", 1, {A: 100, B: 100, C: 100}, "pay", through=FIRST)
        self.assertEqual(book([purse(1, [A, B, C])], [paid], haves=haves, day=FIRST + 2).owed(), {A: 100, B: 100, C: 100})

    def test_a_purse_needs_all_its_keepers_and_two_of_the_old_ones(self):
        first = purse(1, [A, B, C])
        self.assertEqual(book([first, purse(2, [A, B, D], signers={A, B})]).purse.says["n"], 1)
        self.assertEqual(book([first, purse(2, [A, B, D])]).purse.says["n"], 2)
        fresh = [have(B, FIRST, {A})]
        self.assertEqual(book([first, purse(2, [A, D, E], FIRST + 1)], haves=fresh).purse.says["n"], 1)
        self.assertEqual(book([first, purse(2, [A, D, E], FIRST + LOST)], haves=fresh, day=FIRST + LOST).purse.says["n"], 2)

    def test_coins_that_two_lost_hosts_hold_are_locked_not_gone(self):
        now = book([purse(1, [A, B, C]), purse(2, [A, D, E], FIRST + LOST)], ins={1: [gift("g", 3000)], 2: [gift("h", 600)]},
                   day=FIRST + LOST)
        self.assertEqual((now.totals()["left"], now.totals()["locked"], now.days_left()), (3600, 3000, 2))

    def test_new_gifts_do_not_pay_for_the_days_of_a_locked_purse(self):
        new, day = FIRST + LOST, FIRST + LOST + 2
        haves = [have(A, FIRST, {B}), have(A, new + 1, {D})]
        purses = [purse(1, [A, B, C]), purse(2, [A, D, E], new)]
        ins = {1: [gift("g", 3000)], 2: [gift("h", 600)]}
        self.assertEqual(book(purses, (), ins, haves, day).owed(), {A: 100})
        back = slip({A, B}, "move", 1, {"2": 2990}, "back")
        self.assertEqual(book(purses, [back], ins | {2: ins[2] + [gift("back", 2990)]}, haves, day).owed(), {A: 200})
        paid = slip({A, D}, "rent", 2, {A: 100}, "new", since=new + 1, through=new + 1)
        self.assertEqual(book(purses, [back, paid], ins, haves, day).owed(), {A: 100})  # the older day is still open

    def test_coins_between_two_purses_do_not_put_the_page_to_sleep(self):
        moved = slip({A, B}, "move", 1, {"2": 2990}, "move")
        now = book([purse(1, [A, B, C]), purse(2, [A, B, D])], [moved], {1: [gift("g", 3000)]})
        self.assertEqual(now.days_left(), 2990 // RENT)

    def test_a_host_that_was_off_itself_does_not_take_the_others_for_gone(self):
        self.assertEqual(book([purse(1, [A, B, C])], haves=[have(B, FIRST, {A})], day=FIRST + 30).missing(B), 0)
        watched = [have(A, FIRST + d, {C}) for d in range(1, 4)]
        self.assertEqual(book([purse(1, [A, B, C])], haves=watched, day=FIRST + 4).missing(B), 3)


def parcel(title="Springs", text="km 4 | Tap", pen=PEN, **changes):
    body = json.dumps({"page": "", "n": 1, "before": "", "title": title, "text": text, "pictures": []} | changes)
    terms = json.dumps({"pens": [PEN.id], "hosts": [A, B, C, D], "rent": RENT, "heir": None, "made": 1, "first": digest(body)})
    return terms, body, pen.id, pen.sign(body)


class ThePage(unittest.TestCase):
    def test_only_a_pen_makes_a_version(self):
        terms, body, *_ = parcel()
        address, agreed = pages.terms(terms)
        self.assertEqual(pages.version(address, agreed, body, PEN.id, PEN.sign(body))["title"], "Springs")
        for by, sig in ((STRANGER.id, STRANGER.sign(body)), (PEN.id, STRANGER.sign(body)), (PEN.id, PEN.sign(body + " "))):
            with self.assertRaises(NotAPage):
                pages.version(address, agreed, body, by, sig)

    def test_a_version_of_one_page_is_none_of_another(self):
        address, agreed = pages.terms(parcel()[0])
        other = json.dumps({"page": "f" * 64, "n": 2, "before": "", "title": "Springs", "text": "x", "pictures": []})
        with self.assertRaises(NotAPage):
            pages.version(address, agreed, other, PEN.id, PEN.sign(other))

    def test_what_a_page_says_never_becomes_code(self):
        shown = pages.plain({"title": "<script>a</script>", "text": "# <img src=x>\n<b> | \"onload\"\n[picture 1]",
                             "pictures": [{"alt": '"><script>', "type": "image/png", "data": '"><script>'}]})
        self.assertNotIn("<script", shown)
        self.assertNotIn("<img src=x", shown)
        self.assertNotIn("<b>", shown)

    def test_a_picture_that_is_none_is_refused(self):
        with self.assertRaises(NotAPage):
            terms, body, pen, sig = parcel(pictures=[{"alt": "", "type": "image/png", "data": "PHN2Zz4="}])
            pages.version(*pages.terms(terms), body, pen, sig)

    def test_words_with_links_or_numbers_are_refused(self):
        self.assertEqual(pages.word("  the beech\nis dry "), "the beech is dry")
        for text in ("see http://a", "www.a", "mail me@a.org", "buy at shop.example", "call 0151 234 567 89", "x" * 81, "4" * 95):
            with self.assertRaises(NotAPage, msg=text):
                pages.word(text)


class FakeWallet:
    """Answers as monero-wallet-rpc does, and remembers what was sent."""

    def __init__(self, payment):
        self.payment, self.sent, self.fails = payment, [], None

    def __call__(self, method, **_):
        if method == "describe_transfer":
            return {"desc": [self.payment]}
        if method == "sign_multisig":
            return {"tx_hash_list": ["tx1"], "tx_data_hex": "signed"}
        if method == "submit_multisig":
            if self.fails:
                raise self.fails
            self.sent.append(1)
        return {}


class TheSecondSignature(unittest.TestCase):
    """The whole safety of the purse against one dishonest host lies in what its partner refuses to sign."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        home = Path(self.folder.name)
        (home / "clock").write_text("0")
        (home / "host.json").write_text(json.dumps({
            "name": "B", "port": 1, "url": "http://b", "peers": ["http://a", "http://c", "http://d"], "pay_to": "to-B", "rent": 1,
            "promise": 365, "contact": "", "node": "x:1", "tools": "", "wallet_ports": [], "clock": str(home / "clock")}))
        (home / "key").write_text(f"{2:064x}")
        self.host = Host(home)
        self.host._reserve = 50
        self.today = self.host.today()
        for key, name in ((HOSTS[0], "a"), (HOSTS[2], "c"), (HOSTS[3], "d")):
            self.host.take_note(Note.write(key, kind="card", page="", day=self.today, host=key.id, name=name, url=f"http://{name}",
                                           pay_to=f"to-{name.upper()}", promise=1, contact="", rent=1, at=1).wire())
        terms, body, pen, sig = parcel()
        self.page = self.host.receive(body, pen, sig, terms)
        self.keep(kind="purse", signers={A, B, C}, n=1, run="r", keepers=[A, B, C], address="purse1", view="v", day=self.today - 9)
        self.host.store.run("insert into purse values(?,1,'w','purse1')", self.page)
        self.host.store.income(self.page, 1, [gift("g", 9000)])
        for host in (A, B, C):
            self.keep(kind="have", signers={A, B, C} - {host}, day=self.today - 1, host=host, awake=True, version="v")

        self.wallet = FakeWallet({"recipients": [{"address": f"to-{h}", "amount": 100} for h in "ABC"], "change_amount": 1,
                                  "change_address": "purse1", "fee": 40, "unlock_time": 0})

        @contextmanager
        def use(*_, **__):
            yield self.wallet
        self.host.purses._wallets = type("W", (), {"use": staticmethod(use)})()

    def keep(self, signers, **says):
        self.assertTrue(self.host.take_note(note(signers, page=self.page, **says).wire()), says["kind"])

    def second(self, what="rent"):
        return self.host.purses.answer("second", {"page": self.page, "n": 1, "what": what, "through": self.today - 1,
                                                  "txset": "x", "short": False})

    def test_an_honest_payment_is_signed_once(self):
        self.assertEqual({t["who"]: t["amount"] for t in json.loads(self.second()["body"])["to"]}, {A: 100, B: 100, C: 100})
        with self.assertRaises(Refused):
            self.second()
        self.assertEqual(len(self.wallet.sent), 1)

    def test_anything_else_is_refused(self):
        honest = self.wallet.payment
        for change in ({"recipients": honest["recipients"][:2] + [{"address": "thief", "amount": 100}]},
                       {"recipients": [{**honest["recipients"][0], "amount": 101}] + honest["recipients"][1:]},
                       {"recipients": honest["recipients"] + [{"address": "thief", "amount": 1}]},
                       {"change_address": "thief"}, {"fee": 201}, {"unlock_time": 1}):
            self.wallet.payment = honest | change
            with self.assertRaises(Refused, msg=change):
                self.second()
        for what in ("move", "will", "theft"):
            self.wallet.payment = honest
            with self.assertRaises(Refused, msg=what):
                self.second(what)
        self.assertEqual(self.wallet.sent, [])

    def test_when_nobody_knows_whether_it_was_sent_nothing_is_paid_again(self):
        self.wallet.fails = Silence("the wallet died")
        with self.assertRaises(Silence):
            self.second()
        self.wallet.fails = None
        with self.assertRaises(Refused):
            self.second()

    def test_notes_count_only_from_those_who_may_say_them(self):
        forged = note({E}, kind="have", page=self.page, day=self.today, host=A, awake=True, version="v")
        self.assertFalse(self.host.take_note(forged.wire()))  # E is no host of this page
        broken = note({A}, kind="leave", page=self.page, day=self.today, host=C, reason="")
        self.assertFalse(self.host.take_note(broken.wire()))  # A cannot leave for C
        true = note({C}, kind="leave", page=self.page, day=self.today, host=C, reason="")
        self.assertFalse(self.host.take_note({"body": true.body, "sigs": {C: "00" * 64}}))
        self.assertTrue(self.host.take_note(true.wire()))

    def test_a_question_meant_for_another_host_or_an_old_one_is_not_answered(self):
        for to, age in ((C, 0), (B, 3600)):
            text = canon({"to": to, "at": int(time.time()) - age, "path": "hello", "body": {"day": self.today, "ask": {}}})
            with self.assertRaises(Refused):
                self.host.peer(A, text, HOSTS[0].sign(text))

    def test_dropping_deletes_the_text_and_leaves_the_rest(self):
        self.host.spread = lambda notes: None
        self.host.drop(self.page, "not mine to show")
        self.assertEqual(self.host.versions(self.page), [])
        self.assertNotIn(b"km 4 | Tap", (Path(self.folder.name) / "host.db").read_bytes())
        self.assertEqual(self.host.purses.mine(self.page), [1])


if __name__ == "__main__":
    unittest.main()
