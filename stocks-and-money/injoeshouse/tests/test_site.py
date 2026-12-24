import gzip, http.client, json, os, sys, threading, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import start  # noqa: E402


def data(name):
    with gzip.open(f"{ROOT}/web/data/{name}") as f:
        return json.load(f)


class Reports(unittest.TestCase):
    """Spot checks against figures published elsewhere, and rules that hold for every report."""

    @classmethod
    def setUpClass(cls):
        cls.all, cls.index = data("all.json.gz"), {b[0]: b for b in data("index.json.gz")}

    def bank(self, cert):
        return data(f"us/{cert % 128}.json.gz")[str(cert)]

    def test_every_town_adds_up(self):
        for chunk in (0, 31, 127):
            for cert, bank in data(f"us/{chunk}.json.gz").items():
                dates = [r[0] for r in bank["rows"]]
                self.assertEqual(dates, sorted(set(dates)), cert)
                for row in bank["rows"]:
                    self.assertEqual(sum(row[1:21]), 10000, (cert, row[0]))
        for bank in data("eu.json.gz")["banks"]:
            self.assertEqual(sum(bank["row"][1:21]), 10000, bank["name"])

    def test_silicon_valley_bank_as_the_federal_reserve_describes_it(self):
        bank = self.bank(24735)
        row = dict(zip(self.all["columns"], bank["rows"][-1]))
        self.assertEqual((bank["end"], row["date"], row["ASSET"]), ("2023-03-10", 20221231, 209026000))
        self.assertAlmostEqual(1 - row["DEPINS"] / row["DEP"], 0.94, 2)

    def test_closings_of_the_worst_years(self):
        years = [c["end"][:4] for c in data("closings.json.gz")]
        self.assertEqual((years.count("2009"), years.count("2010")), (140, 157))

    def test_walks_and_mergers_lead_to_banks_that_exist(self):
        walks = data("walks.json.gz")
        for w in walks["living"] + walks["closed"]:
            self.assertIn(w["date"], [r[0] for r in self.bank(w["cert"])["rows"]])
        self.assertTrue(all(self.index[w["cert"]][4] == 0 for w in walks["living"]))
        self.assertTrue(all(self.index[w["cert"]][4] == 1 for w in walks["closed"]))


class Server(unittest.TestCase):
    def test_serves_the_page_and_nothing_beside_it(self):
        s = start.server(0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=20)
            c.request("GET", path)
            r = c.getresponse()
            return r.status, r.getheader("Content-Security-Policy"), r.read()
        status, policy, body = get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"In Joe's House", body)
        self.assertIn("default-src 'self'", policy)
        for path in ("/data/", "/../start.py", "/%2e%2e/start.py", "/nothing"):
            self.assertEqual(get(path)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
