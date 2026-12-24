"""Behaviour seen by an agent: the real server process, real HTTP on this machine, no network."""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from client import Client  # noqa: E402
from sites import CHANGES, HTML, YEAR, Site, feed, moved, page, script  # noqa: E402

# What a first visit cannot see, per change in sites.py: (kinds, browsers).
BOTH = ["chromium", "firefox"]
EXPECTED = {
    "redirect turned round": ("broken", ["chromium"]),
    "redirect removed": ("broken", ["chromium"]),
    "script kept under one name": ("mixed", BOTH),
    "page cached, script deleted": ("broken", BOTH),
    "no lifetime, old file": ("mixed", BOTH),
    "tag did not change": ("old", BOTH),
    "missing file remembered": ("broken", ["chromium"]),
    "hashed names, page revalidated": None,
    "temporary redirect removed": None,
    "temporary redirect with a lifetime": ("broken", BOTH),
    "missing page remembered": ("broken", ["chromium"]),
    "page said gone": ("broken", BOTH),
    "script name now answers with the home page": ("broken", BOTH),
    "old cookie refused": ("broken", BOTH),
    "answer depends on the cookie": None,
    "lifetime already used up on the way": None,
    "background renewal": None,
}


class Regulars(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.agent = Client(folder.name)
        self.addCleanup(self.agent.close)

    def serve(self, pages, **more):
        site = Site(pages, **more)
        self.addCleanup(site.close)
        return site

    def live(self, old, new, urls=("http://a.example/",), before=None, after=None,
             seen="2026-01-01T00:00:00Z", at="2026-01-02T00:00:00Z", **more):
        """Remember one version, deploy the next, and return what the agent is told."""
        site = self.serve(old)
        here = {"http://a.example": {"dial": f"http://127.0.0.1:{site.port}"}}
        kept = self.agent.call("remember", site="a", urls=list(urls), last_live=seen,
                               routes=before(site) if before else here, **more)
        self.assertNotIn("error", kept)
        site.pages = new
        return self.agent.call("return_visits", site="a", at=at,
                               routes=after(site) if after else here)["findings"]

    def test_each_change(self):
        for name, (old, new, _) in CHANGES.items():
            with self.subTest(name):
                found = self.live(old, new, at="2026-01-01T12:00:00Z")
                expected = EXPECTED[name]
                self.agent.call("forget", site="a")
                self.assertEqual([(f["kind"], f["browsers"]) for f in found],
                                 [expected] if expected else [])

    def test_end_is_found_by_visiting(self):
        found = self.live(
            {"/": (200, {**HTML, "Cache-Control": "max-age=172800"}, "<script src=/1.js></script>"),
             "/1.js": script("1", {"Cache-Control": "max-age=3600"})},
            {"/": page("new")})
        self.assertEqual(found[0]["ends_by_itself"], "2026-01-03T00:00:01Z")

    def test_trouble_that_begins_later(self):
        """The old page works from memory until its script's own lifetime is over."""
        found = self.live(
            {"/": (200, {**HTML, "Cache-Control": "max-age=864000"}, "<script src=/1.js></script>"),
             "/1.js": script("1", {"Cache-Control": "max-age=172800"})},
            {"/": page("new")})
        broken = next(f for f in found if f["kind"] == "broken")
        self.assertEqual((broken["begins"], broken["ends_by_itself"]),
                         ("2026-01-03T00:00:01Z", "2026-01-11T00:00:01Z"))

    def test_https_only_reaches_a_plain_host_below(self):
        def routes(site):
            dial = {"dial": f"http://127.0.0.1:{site.port}"}
            return {"https://a.example": dial, "http://files.a.example": dial}
        found = self.live(
            {("a.example", "/"): page("x", Strict_Transport_Security="max-age=31536000; includeSubDomains"),
             ("files.a.example", "/"): page("files")},
            {("a.example", "/"): page("x"), ("files.a.example", "/"): page("files")},
            urls=["http://files.a.example/", "https://a.example/"], before=routes, after=routes)
        self.assertEqual([(f["kind"], f["pages"]) for f in found],
                         [("broken", ["http://files.a.example/"])])
        self.assertIn("includeSubDomains", found[0]["because"][0])
        self.assertEqual(found[0]["ends_by_itself"], "2027-01-01T00:00:01Z")

    def test_self_signed_certificate(self):
        key, cert = os.path.join(self.folder, "k.pem"), os.path.join(self.folder, "c.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=a.example",
                        "-addext", "subjectAltName=DNS:a.example", "-keyout", key, "-out", cert],
                       check=True, capture_output=True)
        secure = self.serve({"/": page("x")}, cert=(cert, key))
        found = self.live({"/": page("x")}, {"/": page("x")}, urls=["https://a.example/"],
                          before=lambda s: {"https://a.example": {"dial": f"http://127.0.0.1:{s.port}"}},
                          after=lambda s: {"https://a.example": {"dial": f"https://127.0.0.1:{secure.port}"}})
        self.assertEqual(found[0]["kind"], "lost")
        self.assertIn("certificate refused", found[0]["sees"])
        trusted = self.agent.call("return_visits", site="a", at="2026-01-02T00:00:00Z", routes={
            "https://a.example": {"dial": f"https://127.0.0.1:{secure.port}", "ca": cert}})
        self.assertEqual(trusted["findings"], [])

    def test_old_address_after_a_move(self):
        new = self.serve({"/": page("x")})
        def before(site):
            return {"http://a.example": {"dial": f"http://127.0.0.1:{site.port}",
                                         "address": "192.0.2.1", "ttl": 172800}}
        def after(site):
            site.close()
            return {"http://a.example": {"dial": f"http://127.0.0.1:{new.port}", "address": "192.0.2.2"}}
        site = Site({"/": page("x")})
        self.agent.call("remember", site="a", urls=["http://a.example/"], routes=before(site),
                        last_live="2026-01-01T00:00:00Z")
        found = self.agent.call("return_visits", site="a", routes=after(site),
                                at="2026-01-02T00:00:00Z")["findings"]
        self.assertEqual((found[0]["kind"], found[0]["ends_by_itself"]), ("broken", "2026-01-03T00:00:01Z"))
        self.assertIn("192.0.2.1", found[0]["because"][0])

    def test_open_tab_and_lost_address(self):
        found = self.live(
            {"/": page("<a href=/about>a</a><script type=module src=/m.js></script>"),
             "/m.js": script("import('./later.1.js')"), "/later.1.js": script("1"), "/about": page("us")},
            {"/": page("<script type=module src=/m.js></script>"), "/m.js": script("import('./later.2.js')"),
             "/later.2.js": script("2")})
        self.assertEqual([f["kind"] for f in found], ["lost", "open tab"])

    def test_new_link_to_a_plain_host_below(self):
        """Nobody has been to the new host, yet the old rule already covers it."""
        def before(site):
            return {"https://a.example": {"dial": f"http://127.0.0.1:{site.port}"}}
        def after(site):
            return {**before(site), "http://files.a.example": {"dial": f"http://127.0.0.1:{site.port}"}}
        found = self.live(
            {"/": page("x", Strict_Transport_Security="max-age=999999; includeSubDomains")},
            {("a.example", "/"): page("<a href=http://files.a.example/>f</a>"),
             ("files.a.example", "/"): page("files")},
            urls=["https://a.example/"], before=before, after=after)
        self.assertEqual([(f["kind"], f["pages"]) for f in found],
                         [("broken", ["http://files.a.example/"])])

    def test_lost_address_hidden_by_a_fallback_page(self):
        class Fallback(dict):
            def get(self, key, default=None):
                return super().get(key) or (page("home") if isinstance(key, str) else None)
        found = self.live({"/": page("<a href=/about>a</a>"), "/about": page("us")}, Fallback())
        self.assertEqual([(f["kind"], f["pages"]) for f in found], [("lost", ["http://a.example/about"])])

    def test_feed_ids(self):
        link = "<link rel=alternate type=application/rss+xml href=/feed>"
        found = self.live({"/": page(link), "/feed": feed([(1, "a1"), (2, "a2")])},
                          {"/": page(link), "/feed": feed([(1, "b1"), (2, "b2"), (3, "b3")])})
        self.assertEqual([f["kind"] for f in found], ["feed"])
        self.assertIn("2 of 2 known entries", found[0]["sees"])

    def test_memory_outlives_the_words(self):
        """The rule was sent by the first version only; the second one is silent about it."""
        site = self.serve({"/": moved("/x"), "/x": page("x")})
        routes = {"http://a.example": {"dial": f"http://127.0.0.1:{site.port}"}}
        self.agent.call("remember", site="a", urls=["http://a.example/"], routes=routes, last_live="9 days ago")
        site.pages = {"/": page("second"), "/x": page("x")}
        self.agent.call("remember", site="a", urls=["http://a.example/"], routes=routes, last_live="2 days ago")
        held = self.agent.call("promises", site="a")["held"]
        self.assertEqual([(h["kind"], h["until"]) for h in held], [("redirect", "never")])
        found = self.agent.call("return_visits", site="a", routes=routes)["findings"]
        self.assertEqual([f["kind"] for f in found], ["elsewhere"])

    def test_errors_say_what_to_do(self):
        self.assertIn("call remember first", self.agent.call("return_visits", site="none")["error"])
        self.assertIn("nothing to remember", self.agent.call(
            "remember", site="a", urls=["http://a.example/"], routes={"http://a.example": {"dial": "off"}})["error"])


if __name__ == "__main__":
    unittest.main()
