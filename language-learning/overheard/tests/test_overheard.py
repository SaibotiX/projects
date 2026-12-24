"""Behaviour through the doors a miner has: work, say, heard, key, and the check of the ledger."""

import copy
import hashlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
from overheard import ed25519, lexicon, pages, site as site_module, tongue  # noqa: E402
from overheard.ledger import Ledger, Refused, body_hash, canonical  # noqa: E402
from overheard.site import Site  # noqa: E402

A, B, C, D, E, F = (f"secret of miner {x} for tests" for x in "ABCDEF")
SPANISH = [
    "Hola, buenos días. ¿Tienes un momento para hablar conmigo? Esta mañana me ha pasado algo muy extraño en casa.",
    "Buenos días. Claro que sí, siéntate aquí. ¿Qué te ha pasado? Pareces un poco cansado hoy.",
    "No he dormido bien porque el perro de mi vecino no dejó de ladrar en toda la noche.",
    "Pobre de ti. A mí también me despierta a veces. Quizá deberías hablar con su dueño esta tarde.",
    "Ya lo hice, pero dice que su perro es muy tranquilo. Creo que no me escucha cuando hablo.",
    "Entonces vamos a tomar algo y me lo cuentas todo desde el principio, sin prisa y con calma.",
]


def aloud(site, talk):
    """Two lines that name every part of the answer."""
    t = site.talks[talk]
    words = [t["_options"][slot][code][0] for slot, code in t["_s"]["truth"].items()]
    words = [{"panader": "panadería", "bibliotec": "biblioteca", "pastel": "pastel", "huevo": "huevos", "flor": "flores"}.get(w, w) for w in words]
    return [f"Entonces quedamos así: {', '.join(words[:3])}. ¿Lo he entendido bien?",
            f"Sí, eso es, {', '.join(words[3:]) or 'muy bien'}. Muchas gracias por tu ayuda y hasta pronto."]


class Overheard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        small = mock.patch("overheard.ledger.SEEDS", 64)       # the full tree of secret numbers takes a second
        small.start()
        self.addCleanup(small.stop)
        self.site = Site(folder.name, one_house=True)

    def work(self, who, **more):
        return self.site.work({"secret": who, "wait": 0, **more})

    def say(self, who, talk, line, **more):
        t = self.site.talks[talk]
        if not t["ab"[len(t["turns"]) % 2]]:
            self.assertEqual(self.work(who, lang="es")["talk"], talk)
        return self.site.say({"secret": who, "talk": talk, "line": line, "wait": 0, **more})

    def begin(self):
        return self.work(A, lang="es")["talk"]

    def truth(self, talk):
        return self.site.talks[talk]["_s"]["truth"]

    def finished(self, lines=SPANISH):
        talk = self.begin()
        for i, line in enumerate(lines + aloud(self.site, talk)):
            more = {"answer": self.truth(talk)} if i >= len(lines) else {}
            said = self.say((A, B)[i % 2], talk, line, **more)
        return talk, said

    def right(self, who, talk):
        t = self.site.talks[talk]
        return self.site.ledger.understood(t["_s"], self.site.seeds.seed(talk), self.site.miner({"secret": who}), t["turns"], "es", t["opened"])

    def listen(self, who, talk, **change):
        self.assertEqual(self.work(who)["piece"], "listen")
        return self.site.heard({"secret": who, "talk": talk, "answer": {**self.right(who, talk), **change}})

    def block(self):
        talk, _ = self.finished()
        self.listen(C, talk)
        return self.listen(D, talk)

    def refused(self, part, call, *args, **more):
        with self.assertRaises(Refused) as caught:
            call(*args, **more)
        self.assertIn(part, str(caught.exception))

    def copy_of(self, rows):
        ledger = Ledger(rows[0])
        for row in rows[1:]:
            ledger.add(row)
        return ledger

    def test_a_talk_understood_by_two_strangers_becomes_a_block_that_anyone_can_check(self):
        self.assertEqual(self.block()["block"], 1)
        rows = [json.loads(x) for x in (Path(self.folder) / "ledger.jsonl").read_text(encoding="utf-8").splitlines()]
        copied = self.copy_of(rows)
        self.assertEqual(copied.head["hash"], self.site.ledger.head["hash"])
        self.assertEqual(copied.towns["es"].talks, 1)
        self.assertEqual(self.work(A)["you"]["shares"], 1)

    def test_speakers_do_not_see_the_other_half_or_the_answer(self):
        first = self.work(A, lang="es")
        self.say(A, first["talk"], SPANISH[0])
        second = self.work(B, lang="es")
        self.assertEqual(second["talk"], first["talk"])
        self.assertNotEqual(first["sheet"]["only you know"], second["sheet"]["only you know"])
        self.assertNotIn("truth", json.dumps(first))
        self.assertNotIn(self.site.seeds.seed(first["talk"]), json.dumps(first))

    def test_what_is_agreed_changes_the_town_and_leads_to_the_next_talk(self):
        self.block()
        town, scene = self.site.ledger.towns["es"], self.site.ledger.scenes[1]
        self.assertTrue(town.quests)
        following = town.situation("any seed", [])
        self.assertTrue(following["quest"].startswith("1."))
        if scene["kind"] == "trace":
            self.assertEqual((following["a"], following["b"]), (scene["a"], scene["truth"]["who"]))

    def test_one_miner_cannot_be_both_speakers_or_listen_to_its_own_talk(self):
        talk, _ = self.finished()
        for who in (A, B):
            piece = self.work(who)
            self.assertFalse(piece["piece"] == "listen" and piece["talk"] == talk)
            self.refused("not given to you", self.site.heard, {"secret": who, "talk": talk, "answer": self.truth(talk)})
        forged = copy.deepcopy(self.make_block())
        forged["heard"][1] = forged["heard"][0]
        self.refused("different miners", self.site.ledger.judge, forged)

    def make_block(self):
        self.listen(C, next(iter(self.site.talks)))
        with mock.patch.object(self.site.ledger, "add"), mock.patch.object(self.site, "_write") as written:
            self.listen(D, next(n for n, t in self.site.talks.items() if t["stage"] == "listen"))
        return written.call_args[0][0]

    def test_secrets_from_one_address_never_share_a_talk(self):
        self.site.one_house = False
        def ask(who, address):
            return self.site.work({"secret": who, "lang": "es", "wait": 0}, address)
        talk = ask(A, "10.0.0.1")["talk"]
        self.site.say({"secret": A, "talk": talk, "line": SPANISH[0], "wait": 0}, "10.0.0.1")
        self.assertNotEqual(ask(C, "10.0.0.1").get("talk"), talk)
        self.assertEqual(ask(B, "10.0.0.2")["talk"], talk)
        for i, line in enumerate(SPANISH[1:] + aloud(self.site, talk)):
            answer = {"answer": self.truth(talk)} if i >= 5 else {}
            self.site.say({"secret": (B, A)[i % 2], "talk": talk, "line": line, "wait": 0, **answer})
        self.assertEqual(self.site.talks[talk]["stage"], "listen")
        for address in ("10.0.0.1", "10.0.0.2"):
            self.assertNotEqual(ask(D, address).get("talk"), talk)
        self.assertEqual((ask(E, "10.0.0.3")["piece"], ask(E, "10.0.0.3")["talk"]), ("listen", talk))

    def test_a_wrong_answer_is_not_accepted_and_three_end_the_talk(self):
        talk = self.begin()
        self.say(A, talk, SPANISH[0])
        options = self.site.talks[talk]["_options"]
        wrong = {slot: next(c for c in options[slot] if c != code) for slot, code in self.truth(talk).items()}
        answers = [self.say((B, A)[i % 2], talk, line, **({"answer": wrong} if i % 2 == 0 else {})) for i, line in enumerate(SPANISH[1:])]
        self.assertTrue(answers[0]["answer"].startswith("wrong"))
        self.assertIn("lost", answers[-1]["talk"])
        self.assertNotIn(talk, self.site.talks)

    def test_a_talk_must_name_the_answer_aloud(self):
        talk = self.begin()
        for i, line in enumerate(SPANISH + ["Me parece una idea estupenda, amigo mío.", "A mí también me gusta mucho."]):
            said = self.say((A, B)[i % 2], talk, line, answer=self.truth(talk))
        self.assertIn("aloud", said["still missing"])

    def test_copied_foreign_scrambled_and_coded_lines_are_refused(self):
        self.block()
        talk = self.work(A, lang="es")["talk"]
        scrambled = " ".join(sorted(re.findall(r"\w+", " ".join(SPANISH[2:4])), key=lambda w: w[::-1])[:34])
        self.refused("side by side", self.say, A, talk, scrambled)
        self.say(A, talk, "Buenas tardes, me alegro de verte por aquí otra vez, hace mucho tiempo que no hablamos.")
        self.refused("letters and plain punctuation", self.say, B, talk, "Nos vemos a las 15:00")
        self.assertEqual(self.work(B, lang="es")["talk"], talk)
        self.refused("rare words", self.say, B, talk, "I would really like to meet you at the station tomorrow morning")
        self.say(B, talk, "Hola, qué sorpresa.")
        self.refused("said in this talk before", self.say, A, talk,
                     "Me alegro de verte por aquí otra vez, hace mucho tiempo que no hablamos.")
        self.refused("new in this town", self.say, A, talk, SPANISH[0] + " " + SPANISH[1])

    def test_a_listener_who_misses_the_strange_sentence_has_not_understood(self):
        talk, _ = self.finished()
        slip = self.right(C, talk) if self.work(C)["piece"] == "listen" else None
        answer = self.listen(C, talk, slip=slip["slip"] % len(self.site.talks[talk]["turns"]) + 1)
        self.assertFalse(answer["right"])
        self.assertNotIn(C, json.dumps(self.site.talks[talk]["heard"]))

    def test_a_talk_that_nobody_understands_is_lost(self):
        talk, _ = self.finished()
        with mock.patch.object(site_module, "MAX_MISHEARD", 2):
            for who in (C, D):
                self.listen(who, talk, slip=self.right(who, talk)["slip"] % 8 + 1)
        self.assertNotIn(talk, self.site.talks)
        self.assertEqual(len(self.site.ledger.blocks), 1)

    def test_a_changed_past_is_noticed(self):
        self.block()
        first, block = self.site.ledger.blocks

        def changed(**new):
            b = {**copy.deepcopy(block), **new}
            b["hash"] = body_hash(b)
            b["sig"] = ed25519.sign(self.site.key, b["hash"].encode()).hex()      # even the site itself cannot
            return [first, b]
        turns = copy.deepcopy(block["turns"])
        turns[0]["line"] = "Hola."
        heard = [{**block["heard"][0], "slip": block["heard"][0]["slip"] % 8 + 1}, block["heard"][1]]
        for rows in (changed(turns=turns), changed(heard=heard), changed(seed="00" * 32), changed(talk=5), changed(prev="1" * 64)):
            self.assertRaises(Refused, self.copy_of, rows)
        self.assertRaises(Refused, self.copy_of, [first, {**block, "time": 1}])

    def test_a_miner_with_a_key_signs_every_line(self):
        secret_key = b"k" * 32
        public, genesis = ed25519.public(secret_key).hex(), self.site.ledger.genesis
        text = f"overheard key\n{genesis}\n{hashlib.sha256(A.encode()).hexdigest()}"
        self.refused("does not fit", self.site.bind, {"secret": A, "miner": public, "sig": "00" * 64})
        self.site.bind({"secret": A, "miner": public, "sig": ed25519.sign(secret_key, text.encode()).hex()})
        piece = self.work(A, lang="es")
        self.refused("does not fit", self.say, A, piece["talk"], SPANISH[0])
        say = f"overheard say\n{genesis}\n{piece['talk']}\n{piece['link']}\n{hashlib.sha256(SPANISH[0].encode()).hexdigest()}\n-"
        sig = ed25519.sign(secret_key, say.encode()).hex()
        self.refused("does not fit", self.say, A, piece["talk"], SPANISH[1], sig=sig)
        self.assertTrue(self.say(A, piece["talk"], SPANISH[0], sig=sig)["said"])

    def test_the_place_of_a_silent_speaker_goes_to_another(self):
        talk = self.begin()
        self.say(A, talk, SPANISH[0])
        self.assertEqual(self.work(B, lang="es")["talk"], talk)
        with mock.patch.object(site_module, "SPEAK_LEASE", -1):
            piece = self.work(C, lang="es")
        self.assertEqual((piece["talk"], len(piece["lines so far"])), (talk, 1))
        self.refused("not your turn", self.say, B, talk, SPANISH[1])

    def test_a_talk_falls_once_its_failed_listeners_have_understood_another(self):
        talk, _ = self.finished()
        for who in (C, D, F):
            self.listen(who, talk, slip=0)
        self.assertIn(talk, self.site.talks)
        for who in (C, D, F):
            self.site.ears[self.site.miner({"secret": who})][0] = 1
        self.work(E)
        self.assertNotIn(talk, self.site.talks)

    def test_an_address_that_ruins_talk_after_talk_has_to_pause(self):
        self.site.one_house = False
        def ask(who, address):
            return self.site.work({"secret": who, "wait": 0}, address)["piece"]
        for _ in range(site_module.FAULTS):
            self.assertEqual(ask(A, "10.0.0.1"), "say")
            with mock.patch.object(site_module, "SPEAK_LEASE", -1):
                self.site.work({"secret": B, "wait": 0, "wind down": True}, "10.0.0.2")      # the silent lose their places
        self.assertEqual(ask(A, "10.0.0.1"), "wait")
        self.assertEqual(ask(C, "10.0.0.1"), "wait")
        self.assertEqual(ask(C, "10.0.0.3"), "say")

    def test_a_speaker_can_leave_and_is_not_sent_back(self):
        talk = self.begin()
        self.say(A, talk, SPANISH[0])
        self.assertEqual(self.work(B, lang="es")["talk"], talk)
        self.site.leave({"secret": B, "talk": talk})
        self.assertNotEqual(self.work(B, lang="es").get("talk"), talk)
        self.assertEqual(self.work(C, lang="es")["talk"], talk)

    def test_a_restart_loses_nothing(self):
        talk, _ = self.finished()
        self.listen(C, talk)
        self.site = Site(self.folder, one_house=True)
        self.assertEqual(self.listen(D, talk)["block"], 1)
        self.assertEqual(len(Site(self.folder, one_house=True).ledger.blocks), 2)

    def test_people_can_open_every_kind_of_page(self):
        self.block()
        scene = self.site.ledger.scenes[1]
        answer = {k: str(v) for k, v in scene["truth"].items()}
        self.assertIn("You understood everything", pages.page(self.site, "/talk/1", answer))
        self.assertIn("listen again", pages.page(self.site, "/talk/1", {k: "x" for k in answer}))
        name = self.site.ledger.blocks[1]["turns"][0]["miner"]
        for path in ("/", "/about", "/blocks", "/town/es", f"/person/es/{scene['a']}", "/thing/es/ladder", "/word/es/casa", f"/miner/{name}"):
            self.assertIn("<h1>", pages.page(self.site, path, {}))
        self.assertNotIn("<script", pages.page(self.site, "/word/es/<script>", {}))
        self.assertIsNone(pages.page(self.site, "/talk/2", {}))

    def test_a_word_behind_an_apostrophe_counts_as_said(self):
        options = {"place": {"church": ["église"]}}
        self.assertEqual(tongue.unsaid({"place": "church"}, options, ["On se voit à l'église."]), [])
        self.assertEqual(tongue.unsaid({"place": "church"}, options, ["On se voit à la gare."]), ["place"])

    def test_every_town_can_say_everything(self):
        for table in (lexicon.DAYS, lexicon.HOURS, lexicon.PLACES, lexicon.GIFTS, lexicon.THINGS, lexicon.CLUES, lexicon.EVENTS):
            for ways in table.values():
                self.assertEqual(len(ways.split(";")), len(lexicon.LANGUAGES))


if __name__ == "__main__":
    unittest.main()
