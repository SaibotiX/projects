"""What a lease can and cannot do, without any network."""
import os, stat, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sublet import descriptor, ed25519, lease, tor
from sublet.server import call

NOON = 1_800_014_400 // 86400 * 86400 + 43200
POINT = {"link": "AQ==", "onion_key": "a", "enc_key": "b",
         "auth_cert": descriptor.cert_body(9, NOON, bytes(32), bytes(32)) + bytes(64),
         "enc_cert": descriptor.cert_body(11, NOON, bytes(32), bytes(32)) + bytes(64)}


class Lease(unittest.TestCase):
    def setUp(self):
        self.secret = ed25519.expand(bytes(range(32)))
        self.pub = ed25519.public(self.secret)
        self.lease = lease.grant(self.secret, 1, NOON, NOON + 30 * 3600, tor.Clock())

    def publish(self, granted, n, points=(POINT,)):
        return descriptor.encode(self.pub, lease.certificate(granted, n),
                                 lease.signing_key(granted, n), 7, points)

    def test_signatures_agree_with_an_independent_library(self):
        n = self.lease["first"]
        blinded = ed25519.blind_secret(self.secret, n, 1440)
        self.assertEqual(ed25519.public(blinded), ed25519.blind_public(self.pub, n, 1440))
        for key in (self.secret, blinded):
            Ed25519PublicKey.from_public_bytes(ed25519.public(key)).verify(
                ed25519.sign(key, b"text"), b"text")

    def test_a_leased_descriptor_opens_for_the_address_and_names_its_end(self):
        found = descriptor.decode(self.pub, self.publish(self.lease, self.lease["first"] + 1))
        self.assertEqual(found["expires"], NOON + 30 * 3600)
        self.assertEqual(found["counter"], 7)
        self.assertEqual([p["enc_key"] for p in found["points"]], ["b"])
        closed = self.publish(self.lease, self.lease["first"], ())
        self.assertEqual(descriptor.decode(self.pub, closed)["points"], [])

    def test_a_holder_cannot_extend_the_lease(self):
        longer = {**self.lease, "until": self.lease["until"] + 3600}
        with self.assertRaises(descriptor.Invalid):
            lease.check(longer)
        with self.assertRaises(descriptor.Invalid):
            descriptor.decode(self.pub, self.publish(longer, longer["first"] + 1))
        self.assertEqual(len(lease.periods(self.lease)), 2)

    def test_the_sealed_text_opens_only_for_its_ticket_and_only_whole(self):
        ticket, mine = lease.new_ticket()
        _, other = lease.new_ticket()
        text = lease.seal(self.lease, ticket)
        self.assertEqual(lease.unseal(text, [other, mine]), self.lease)
        swapped = "A" if text[-9] != "A" else "B"
        for damaged, keys in ((text, [other]), (text[:-9] + swapped + text[-8:], [mine])):
            with self.assertRaises(descriptor.Invalid):
                lease.unseal(damaged, keys)


class Tools(unittest.TestCase):
    def test_owner_and_host_hand_over_a_lease_and_no_answer_holds_a_key(self):
        with tempfile.TemporaryDirectory() as folder:
            os.environ["SUBLET_HOME"] = folder + "/home"
            os.environ.pop("SUBLET_PRIVATE_NET", None)
            made = call("identity_create", {"name": "shop"})
            key = Path(made["key_file"]).read_bytes()
            self.assertEqual(stat.S_IMODE(os.stat(made["key_file"]).st_mode), 0o600)
            again = call("identity_create", {"name": "copy", "import_path": made["key_file"]})
            self.assertEqual(again["address"], made["address"])
            ticket = call("ticket_create", {})["ticket"]
            given = {"name": "shop", "ticket": ticket, "hours": 48, "label": "vps",
                     "save_to": folder + "/lease"}
            granted = call("lease_grant", given)
            self.assertEqual(granted["address"], made["address"])
            with self.assertRaises(descriptor.Invalid):
                call("lease_grant", {**given, "ticket": ticket[:-1], "save_to": folder + "/two"})
            held = call("identity_list", {})["identities"]
            shop = next(i for i in held if i["name"] == "shop")
            self.assertEqual(shop["lent_until"], granted["until"])
            for answer in (str(made), str(granted), str(held)):
                self.assertNotIn(key[32:64].hex(), answer)
                self.assertNotIn(descriptor.b64(key[32:64]), answer)


if __name__ == "__main__":
    unittest.main()
