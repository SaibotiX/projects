"""What the server gives out. Run: python3 -m unittest discover -s tests"""
import gzip
import pathlib
import subprocess
import sys
import unittest
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = 30031


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen([sys.executable, ROOT / "start.py", "--port", str(PORT)], stdout=subprocess.PIPE, text=True)
        cls.first_line = cls.server.stdout.readline()

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait()
        cls.server.stdout.close()

    def get(self, path):
        return urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}")

    def test_says_where_it_is(self):
        self.assertIn(f"http://127.0.0.1:{PORT}/", self.first_line)

    def test_pages_may_load_nothing_from_elsewhere(self):
        self.assertIn("default-src 'self'", self.get("/").headers["Content-Security-Policy"])

    def test_language_arrives_packed(self):
        answer = self.get("/data/fr.bin.gz")
        self.assertEqual(answer.headers["Content-Encoding"], "gzip")
        self.assertGreater(len(gzip.decompress(answer.read())), 1_000_000)

    def test_shows_no_folder_and_nothing_outside(self):
        for path in ("/data/", "/../start.py", "/%2e%2e/start.py"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.get(path)
            self.assertEqual(caught.exception.code, 404)
            caught.exception.close()


if __name__ == "__main__":
    unittest.main()
