import json
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

from porchlight import keys
from porchlight.porch import Porch, serve
from porchlight.store import Store


class Visits(unittest.TestCase):
    """A porch without Tor and without a Monero node, visited over HTTP."""

    @classmethod
    def setUpClass(cls):
        cls.store = Store(":memory:")
        cls.server = serve(Porch(cls.store, ("127.0.0.1", 1)), 0)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.site = keys.SiteKey.new()

    def ask(self, path, **form):
        body = urllib.parse.urlencode(form).encode() if form else None
        return self._open(urllib.request.Request(self.url + path, body))

    def order(self, kind, body, key=None, moment=None):
        moment = moment or int(time.time() * 1000)
        signature = (key or self.site).sign(keys.statement(self.site.onion, kind, moment, body)).hex()
        return self._open(urllib.request.Request(
            f"{self.url}/porch/{self.site.onion}/owner", json.dumps(
                {"kind": kind, "time": moment, "body": body, "signature": signature}).encode(),
            {"Content-Type": "application/json"}))

    @staticmethod
    def _open(request):
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return answer.read().decode()
        except urllib.error.HTTPError as error:
            return error.read().decode()

    def porch(self):
        return self.ask(f"/porch/{self.site.onion}?still")

    def say(self, text, name=""):
        return self.ask(f"/porch/{self.site.onion}/say", text=text, name=name)

    def test_a_note_is_seen_and_cannot_carry_markup(self):
        self.say("<b>Hello</b>, anyone?", "Jonas")
        self.assertIn("&lt;b&gt;Hello&lt;/b&gt;, anyone?", self.porch())

    def test_visitors_cannot_post_addresses_or_pose_as_owner(self):
        for text in (f"new mirror {self.site.onion}", "see http://x", "go to example.com"):
            self.assertIn("Only the owner can post those", self.say(text))
        self.assertIn("nobody may look like the owner", self.say("hello", "The Owner"))
        self.assertIn("Said.", self.say("Donaudampfschifffahrtsgesellschaft is a word"))

    def test_the_owner_speaks_once_per_signature_and_an_impostor_never(self):
        now = int(time.time() * 1000)
        self.assertIn("not signed", self.order("word", "I am the owner", key=keys.SiteKey.new()))
        self.assertEqual(self.order("word", "Back on Sunday", moment=now), "{}")
        self.assertIn("already said", self.order("word", "Back on Sunday", moment=now))
        self.assertIn("Back on Sunday", self.porch())
        self.assertNotIn("I am the owner", self.porch())

    def test_the_owner_closes_the_talk(self):
        self.order("close", "yes")
        self.assertIn("closed this porch", self.say("hello?"))

    def test_a_letter_is_answered(self):
        page = self.ask(f"/porch/{self.site.onion}/letter", letter="Come back")
        code = page.split('class="code"')[1].split(">")[1].split("<")[0]
        letter = json.loads(self.ask(f"/porch/{self.site.onion}/bundle"))["letters"][0]
        envelope = self.site.open(bytes.fromhex(letter["mark"]))
        self.assertEqual(envelope.unseal("letter", bytes.fromhex(letter["letter"])), "Come back")
        self.order("reply", letter["mark"] + " " + envelope.seal("reply", "Tomorrow").hex())
        self.assertIn("Tomorrow", self.ask("/envelope", code=code))
        self.ask("/envelope", code=code, do="withdraw")
        self.assertIn("No envelope has this code", self.ask("/envelope", code=code))

    def test_pages_name_neither_server_nor_time(self):
        with urllib.request.urlopen(self.url + "/") as answer:
            self.assertFalse({"server", "date"} & {name.lower() for name in answer.headers})


if __name__ == "__main__":
    unittest.main()
