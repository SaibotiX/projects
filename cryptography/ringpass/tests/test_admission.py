"""What the admission proof promises, over a synthetic crowd: no chain, no network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ringpass.admission import AdmissionError, Secret, Terms, prove, verify
from ringpass.group import G, H, msm, mul, random_scalar
from ringpass.keccak import keccak256

XMR = 10**12


def output(amount):
    private, mask = random_scalar(), random_scalar()
    secret = Secret(mul(private, G), private, mask, amount)
    return secret, (secret.key, msm([(mask, G), (amount, H)]))


class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        made = [output(XMR * n) for n in range(64)]
        cls.secrets = [secret for secret, _ in made]
        cls.ring = [member for _, member in made]
        cls.terms = Terms("http://a.onion", 5 * XMR, 720, 64)

    def enter(self, who, terms=None, nonce=b"n1"):
        terms = terms or self.terms
        proof = prove(terms, nonce, 7, self.ring, self.secrets[who])
        return verify(terms, nonce, 7, self.ring, proof)

    def test_an_output_has_one_tag_per_audience(self):
        elsewhere = Terms("http://b.onion", 5 * XMR, 720, 64)
        self.assertEqual(self.enter(9), self.enter(9, nonce=b"n2"))
        self.assertNotEqual(self.enter(9), self.enter(10))
        self.assertNotEqual(self.enter(9), self.enter(9, elsewhere))

    def test_exactly_the_minimum_and_ring_edges_are_accepted(self):
        for who in (5, 63):
            self.enter(who)
        self.enter(0, Terms("http://a.onion", 0, 720, 64))

    def test_an_output_below_the_minimum_cannot_prove(self):
        with self.assertRaises(AdmissionError):
            self.enter(4)

    def test_lying_about_the_amount_fails(self):
        poor = self.secrets[4]
        with self.assertRaises(AdmissionError):
            prove(self.terms, b"n", 7, self.ring,
                  Secret(poor.key, poor.private, poor.mask, 9 * XMR))

    def test_an_outsider_cannot_prove(self):
        with self.assertRaises(AdmissionError):
            prove(self.terms, b"n", 7, self.ring, output(9 * XMR)[0])

    def test_a_proof_is_bound_to_everything_it_was_made_for(self):
        proof = prove(self.terms, b"n1", 7, self.ring, self.secrets[9])
        stricter = Terms("http://a.onion", 6 * XMR, 720, 64)
        elsewhere = Terms("http://b.onion", 5 * XMR, 720, 64)
        for terms, nonce, bucket in ((self.terms, b"n2", 7), (self.terms, b"n1", 8),
                                     (stricter, b"n1", 7), (elsewhere, b"n1", 7)):
            with self.assertRaises(AdmissionError):
                verify(terms, nonce, bucket, self.ring, proof)

    def test_any_altered_part_is_rejected(self):
        proof = prove(self.terms, b"n1", 7, self.ring, self.secrets[9])
        for at in range(0, len(proof), 32):
            altered = bytearray(proof)
            altered[at] ^= 1
            with self.assertRaises(AdmissionError, msg=f"byte {at}"):
                verify(self.terms, b"n1", 7, self.ring, bytes(altered))


class Keccak(unittest.TestCase):
    def test_known_answer(self):
        self.assertEqual(keccak256(b"").hex(),
                         "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")


if __name__ == "__main__":
    unittest.main()
