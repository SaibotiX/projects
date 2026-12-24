"""What the house promises, without Tor and without a network:  python3 -m unittest discover -s tests"""

import http.client
import io
import os
import re
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nohouse import backup, seal  # noqa: E402
from nohouse.hall import Hall, hall_door  # noqa: E402
from nohouse.house import HALL, OWNER, PLAN, House  # noqa: E402
from nohouse.money import UNIT  # noqa: E402
from nohouse.porter import DAY, FREE, Porter  # noqa: E402
from nohouse.rooms import MadeUpHeating, Rooms  # noqa: E402
from nohouse.vault import Mistake, private_folder, tame_name  # noqa: E402
from nohouse.web import serve  # noqa: E402

BOX = "d" * 26


class NoDoors:
    """Stands for Tor: keeps the lists it is given."""

    def __init__(self):
        self.lists = {}

    def add(self, lists):
        self.lists.update(lists)

    def remove(self, lists, move=()):
        self.lists.update(lists)

    def address(self, room):
        return (room * 56)[:56] + ".onion"

    def secrets(self):
        return {room: "a2V5" for room in PLAN}


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir="/dev/shm")  # a folder that nobody else can read, on every drive
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.now = time.time()
        self.doors = NoDoors()
        self.house = House(self.folder / "house", clock=lambda: self.now, doors=self.doors)
        self.rooms = Rooms(self.house, MadeUpHeating())

    def open(self, room):
        respond = hall_door(Hall(self.house, self.rooms)) if room == HALL else self.rooms.at_door(room)
        server = serve(self.folder / room, respond)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def ask(self, room, path, method="GET", body=None, head=None):
        """(status, headers, body), or None if the room hangs up without a word."""
        link = http.client.HTTPConnection("door")
        link.sock = socket.socket(socket.AF_UNIX)
        link.sock.settimeout(120)  # long, because a busy machine is not a broken house
        link.sock.connect(str(self.folder / room))
        try:
            link.request(method, path, body, head or {})
            answer = link.getresponse()
            return answer.status, answer.headers, answer.read()
        except (http.client.RemoteDisconnected, ConnectionError):
            return None
        finally:
            link.close()

    def key(self, name="Priya", rooms=None, span="hour"):
        who = self.house.cut(name, rooms or {"book": True}, span)
        return who, self.house.guest(who)

    def post(self, room, path, form):
        return self.ask(room, path, "POST", form, {"Content-Type": "application/x-www-form-urlencoded"})

    def bring(self, path, name, data):
        body = (f'--edge\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n\r\n').encode() + data + b"\r\n--edge--\r\n"
        return self.ask("papers", path, "POST", body, {"Content-Type": "multipart/form-data; boundary=edge"})


class Keys(Case):
    def test_a_key_opens_its_rooms_and_no_other(self):
        who, key = self.key(rooms={"book": True, "heating": False})
        self.open("book")
        self.open("photos")
        word = key["words"]["book"]
        self.assertEqual(self.ask("book", f"/{word}/")[0], 200)
        self.assertIsNone(self.ask("photos", f"/{word}/"))
        self.assertIn(who, self.doors.lists["book"])
        self.assertNotIn("photos", self.doors.lists)

    def test_the_room_stops_a_key_on_its_date_even_if_the_list_is_late(self):
        who, key = self.key(span="hour")
        self.open("book")
        path = f"/{key['words']['book']}/"
        self.assertEqual(self.ask("book", path)[0], 200)
        self.now += 3601
        self.assertIsNone(self.ask("book", path))
        self.assertIn(who, self.doors.lists["book"])  # nobody has touched the list yet
        self.house.tick()
        self.assertNotIn(who, self.doors.lists["book"])

    def test_a_key_taken_back_gets_the_same_silence_as_a_key_that_never_was(self):
        who, key = self.key()
        self.open("book")
        self.house.take_back(who)
        self.assertIsNone(self.ask("book", f"/{key['words']['book']}/"))
        self.assertIsNone(self.ask("book", "/aaaaaaaaaaaaaaaa/"))
        self.assertNotIn(who, self.doors.lists["book"])

    def test_the_hall_is_for_the_owner(self):
        _, key = self.key(rooms={r: True for r in PLAN})
        self.open(HALL)
        self.assertIsNone(self.ask(HALL, f"/{key['words']['book']}/"))
        self.assertEqual(self.ask(HALL, f"/{self.house.guest(OWNER)['words'][HALL]}/help")[0], 200)

    def test_a_guest_reads_nothing_of_other_guests_and_rooms(self):
        self.key("Grandma", {"book": True, "photos": True})
        _, key = self.key("Priya")
        self.open("book")
        page = self.ask("book", f"/{key['words']['book']}/")[2].decode()
        for word in ("Grandma", "Photos", "attic", "Papers", "Heating"):
            self.assertNotIn(word, page)

    def test_no_answer_names_the_program_or_the_time(self):
        _, key = self.key()
        self.open("book")
        for path in ("/", f"/{key['words']['book']}/", f"/{key['words']['book']}/nothing"):
            head = self.ask("book", path)[1]
            self.assertNotIn("Server", head)
            self.assertNotIn("Date", head)
        self.assertIsNone(self.ask("book", "/", "BREW"))

    def test_mistakes_are_explained(self):
        self.key()
        for change in (lambda: self.key("Priya"), lambda: self.house.cut("", {"book": True}, "hour"), lambda: self.house.cut("A", {}, "hour"),
                       lambda: self.house.cut("A", {"book": True}, "date", "2001-01-01"), lambda: self.house.take_back(OWNER)):
            self.assertRaises(Mistake, change)

    def test_a_backup_brings_the_rack_back_and_needs_its_phrase(self):
        who, key = self.key()
        data = backup.make(self.house, "five words that do not rhyme")
        self.assertNotIn(key["secret"].encode(), data)
        self.assertRaises(Mistake, backup.restore, self.folder / "new", data, "five words that do rhyme")
        backup.restore(self.folder / "new", data, "five words that do not rhyme")
        self.assertEqual(House(self.folder / "new", clock=lambda: self.now, doors=self.doors).guest(who)["secret"], key["secret"])


class RoomsForGuests(Case):
    def test_looking_is_not_changing(self):
        _, key = self.key(rooms={"book": False, "heating": False})
        self.open("book")
        self.open("heating")
        self.assertEqual(self.post("heating", f"/{key['words']['heating']}/turn", "goal=20")[0], 400)
        self.assertEqual(self.post("book", f"/{key['words']['book']}/note", "text=hello")[0], 400)

    def test_the_heating_stays_within_bounds(self):
        _, key = self.key(rooms={"heating": True})
        self.open("heating")
        path = f"/{key['words']['heating']}/"
        self.assertEqual(self.post("heating", path + "turn", "goal=20")[0], 303)
        self.assertEqual(self.post("heating", path + "turn", "goal=35")[0], 400)
        self.assertIn(b"20.0", self.ask("heating", path)[2])

    def test_no_name_leads_out_of_a_room(self):
        _, key = self.key(rooms={"papers": True})
        self.open("papers")
        (self.folder / "secret.txt").write_text("secret")
        (self.house.home / "rooms/papers/link.txt").symlink_to(self.folder / "secret.txt")
        path = f"/{key['words']['papers']}/"
        self.assertNotIn(b"link.txt", self.ask("papers", path)[2])
        for name in ("../../../secret.txt", "..%2F..%2F..%2Fsecret.txt", "link.txt"):
            self.assertEqual(self.ask("papers", path + "fetch?f=" + name)[0], 404)

    def test_what_a_guest_brings_is_tame_and_only_theirs(self):
        _, priya = self.key("Priya", {"papers": True})
        _, jonas = self.key("Jonas", {"papers": True})
        self.open("papers")
        page = b"<script>alert(1)</script>" + b"\r\n--edg" * 9000
        self.assertEqual(self.bring(f"/{priya['words']['papers']}/bring", "../../evil.html", page)[0], 303)
        brought = [p for p in (self.house.home / "rooms/papers-brought").rglob("*") if p.is_file()]
        self.assertEqual([p.name for p in brought], ["evil.html.unopened"])
        self.assertEqual(brought[0].read_bytes(), page)
        self.assertFalse(brought[0].stat().st_mode & 0o177)
        self.assertIn(b"evil", self.ask("papers", f"/{priya['words']['papers']}/")[2])
        self.assertNotIn(b"evil", self.ask("papers", f"/{jonas['words']['papers']}/")[2])

    def test_a_download_is_never_a_page_and_can_be_continued(self):
        _, key = self.key(rooms={"papers": False})
        self.open("papers")
        (self.house.home / "rooms/papers/a.html").write_text("<b>0123456789</b>")
        path = f"/{key['words']['papers']}/"
        mark = re.search(r"fetch\?f=\w+", self.ask("papers", path)[2].decode())[0]
        status, head, body = self.ask("papers", path + mark, head={"Range": "bytes=3-6"})
        self.assertEqual((status, body), (206, b"0123"))
        self.assertEqual(head["Content-Type"], "application/octet-stream")
        self.assertTrue(head["Content-Disposition"].startswith("attachment"))

    def test_a_picture_is_shown_without_the_place_where_it_was_taken(self):
        about = Image.Exif()
        about.get_ifd(0x8825).update({1: "N", 2: (52.0, 1.0, 2.0)})
        Image.new("RGB", (900, 600), "red").save(self.house.home / "rooms/photos/home.jpg", exif=about)
        _, key = self.key(rooms={"photos": False})
        self.open("photos")
        path = f"/{key['words']['photos']}/"
        mark = re.search(r"look\?p=(\w+)", self.ask("photos", path)[2].decode())[1]
        shown = Image.open(io.BytesIO(self.ask("photos", f"{path}large?p={mark}")[2]))
        self.assertFalse(dict(shown.getexif().get_ifd(0x8825)))
        self.assertEqual(self.ask("photos", f"{path}original?p={mark}")[0], 404)

    def test_names(self):
        self.assertEqual(tame_name("C:\\x\\holiday.JPG"), "holiday.JPG")
        self.assertEqual(tame_name("../.bashrc"), "bashrc.unopened")
        self.assertEqual(tame_name(f"invoice{chr(0x202e)}fdp.exe"), "invoice_fdp.exe.unopened")

    @unittest.skipUnless(os.stat(__file__).st_mode & 0o004, "this drive can keep a secret")
    def test_a_folder_that_others_can_read_is_refused(self):
        shared = Path(__file__).resolve().parent / "house-in-the-open"
        try:
            os.mkdir(shared, 0o700)
            if shared.stat().st_mode & 0o077:  # a drive without permissions, such as exFAT
                self.assertRaises(Mistake, private_folder, shared)
        finally:
            shared.rmdir()


class PorterAndLetters(Case):
    def porter(self, wallet="till"):
        porter = Porter(self.folder / "porter", wallet, clock=lambda: self.now)
        porter.new_box(BOX, "0" * 64)
        return porter

    def test_only_the_house_can_open_a_letter(self):
        secret, public = seal.new_box()
        letter = seal.seal(public, {"text": "The cat is fine", "size": 3}, b"abc")
        self.assertEqual(seal.unseal(secret, letter), ({"text": "The cat is fine", "size": 3}, b"abc"))
        self.assertNotIn(b"cat", letter)
        self.assertEqual(len(letter), len(seal.seal(public, {"text": "No", "size": 0})))
        self.assertRaises(seal.NotSealed, seal.unseal, seal.new_box()[0], letter)
        self.assertRaises(seal.NotSealed, seal.unseal, secret, letter[:-1] + bytes([letter[-1] ^ 1]))

    def test_the_porter_refuses_what_he_could_read(self):
        porter = self.porter()
        self.assertRaises(Mistake, porter.put, BOX, b"Dear owner, the alarm code is 1234")
        porter.put(BOX, seal.seal(seal.new_box()[1], {"size": 0}))

    def test_time_is_worth_what_was_paid_late_too_and_once(self):
        porter, sealed = self.porter(), seal.seal(seal.new_box()[1], {"size": 0})
        porter._kept["boxes"][BOX]["place"] = 7  # what the wallet would answer
        self.now += FREE + 40 * DAY
        self.assertRaises(Mistake, porter.put, BOX, sealed)
        porter.credit("tx1", 7, UNIT // 1000)  # a tenth of the price
        porter.credit("tx1", 7, UNIT // 1000)
        self.now += 3 * DAY - 60
        porter.put(BOX, sealed)
        self.now += 120
        self.assertRaises(Mistake, porter.put, BOX, sealed)

    def test_without_a_wallet_he_is_free(self):
        porter = self.porter(None)
        self.now += 400 * DAY
        porter.put(BOX, seal.seal(seal.new_box()[1], {"size": 0}))


if __name__ == "__main__":
    unittest.main()
