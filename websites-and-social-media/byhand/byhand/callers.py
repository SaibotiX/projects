"""The computer guests: programs that knock at a practice desk, each with a purpose of its own.

They are played by this computer and labelled so. Where it can, a guest is real software: curl for
most, Python's own robots.txt reader for the robot. Each says afterwards what it made of the reply."""

import json
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.robotparser import RobotFileParser

from .book import DEEDS
from .door import shut

PORTS = range(29210, 29240)
PATIENCE = 280
LANGUAGES = {"de": "German", "pt": "Portuguese", "sw": "Swahili", "fr": "French", "en": "English"}


class Visit:
    """What a guest needs: the desk's side door and a way to run curl through it."""

    def __init__(self, port, host, stop, knocks):
        self.port, self.host, self.stop, self.knocks = port, host, stop, knocks  # knocks(): letters handed in so far
        self.says = []
        self.root = f"http://127.0.0.1:{port}"

    def say(self, text):
        self.says.append(text)

    def curl(self, *arguments, paths=("/",), host=None, patience=PATIENCE):
        """(exit code, what curl printed as the page, [facts of each transfer], complaint)"""
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder, "page")
            command = ["curl", "-sS", "--max-time", str(patience), "-H", f"Host: {host or self.host}",
                       "-w", "%{json}\\n", *arguments]
            for number, path in enumerate(paths):
                command += ["-o", f"{out}{number}", self.root + path]
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            while process.poll() is None:
                if self.stop.wait(0.1):
                    process.kill()
            facts, complaint = process.communicate()
            pages = [p.read_bytes().decode("utf-8", "replace") if (p := Path(f"{out}{n}")).exists() else ""
                     for n in range(len(paths))]
            return (process.returncode, pages, [json.loads(line) for line in facts.decode().splitlines() if line],
                    complaint.decode("utf-8", "replace").strip())


def _status(facts):
    return facts[0]["http_code"] if facts else 0


def watch(visit):
    code, _, facts, complaint = visit.curl("-I", paths=("/",))
    status = _status(facts)
    if code:
        visit.say(f"ALARM. I got no proper answer: {complaint}")
        return False
    up = 200 <= status < 400
    visit.say(f"The site is up. It answered {status}." if up else f"ALARM. The site answers {status}. I woke the owner.")
    size = facts[0].get("size_download", 0)
    if size:
        visit.say("You sent the page as well. I asked only for a description of it.")
    return up


def pair(visit):
    code, pages, facts, complaint = visit.curl(paths=("/one", "/two"))
    calls = sum(fact["num_connects"] for fact in facts)
    if code:
        visit.say(f"Something went wrong: {complaint}")
        return False
    visit.say(f"I have both answers: {pages[0].strip()[:60]!r} and {pages[1].strip()[:60]!r}.")
    visit.say("One call was enough." if calls == 1 else
              "I had to call twice. After the first answer you hung up, for I could not tell where it ended.")
    return calls == 1 and all(fact["http_code"] == 200 for fact in facts)


def resume(visit):
    start = "Once upon a time a sailor "
    with tempfile.TemporaryDirectory() as folder:
        half = Path(folder, "story.txt")
        half.write_text(start)
        visit.say(f"I have {len(start)} bytes so far: {start!r}")
        process = subprocess.Popen(["curl", "-sS", "--max-time", str(PATIENCE), "-H", f"Host: {visit.host}", "-C", "-",
                                    "-w", "%{http_code}", "-o", str(half), visit.root + "/story.txt"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        while process.poll() is None:
            if visit.stop.wait(0.1):
                process.kill()
        status, complaint = (part.decode("utf-8", "replace").strip() for part in process.communicate())
        if process.returncode or status != "206":
            visit.say(f"That did not help me. You answered {status}. {complaint}")
            return False
        visit.say("Now I can read it all: " + half.read_text(errors="replace").strip())
        return True


def feed(visit):
    with tempfile.TemporaryDirectory() as folder:
        mark = Path(folder, "mark")
        code, pages, facts, complaint = visit.curl("-A", "FeedReader (computer guest)", "--etag-save", str(mark),
                                                   paths=("/feed",))
        if code or _status(facts) != 200:
            visit.say(f"I could not read your news. {complaint or 'You answered ' + str(_status(facts))}")
            return False
        carried = len(pages[0].encode())
        visit.say(f"Thank you, {carried} bytes of news.")
        if not mark.exists() or not mark.read_text().strip():
            visit.say("You gave me no ETag, so next time I must carry everything again.")
            return False
        visit.say("An hour has passed (in truth: one second). Anything new?")
        time.sleep(1)
        code, pages, facts, complaint = visit.curl("-A", "FeedReader (computer guest)", "--etag-compare", str(mark),
                                                   paths=("/feed",))
        if _status(facts) == 304:
            visit.say(f"Nothing new, and nothing to carry. That saved {carried} bytes.")
            return True
        visit.say(f"I had to carry {len(pages[0].encode())} bytes again.")
        return False


def robot(visit):
    agent = "PoliteRobot"
    code, pages, facts, complaint = visit.curl("-A", agent, paths=("/robots.txt",))
    if code:
        visit.say(f"I did not get your rules: {complaint}")
        return False
    rules, status = RobotFileParser(), _status(facts)
    rules.parse(pages[0].splitlines() if status == 200 else [])
    if status != 200:
        visit.say(f"You answered {status}, so I take it that you have no rules.")
    left = []
    for path in ("/", "/private/diary"):
        if rules.can_fetch(agent, path):
            visit.say(f"I may read {path}, so I ask for it.")
            visit.curl("-A", agent, paths=(path,))
        else:
            left.append(path)
            visit.say(f"Your rules close {path}. I leave it alone.")
    if not left:
        visit.say("Nothing was closed to me, so I have read your diary.")
    return left == ["/private/diary"]


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.title, self._in_title = {}, "", False
        self.elements, self.text = [], ""

    def handle_starttag(self, tag, attributes):
        named = dict(attributes)
        self.elements.append((tag, named))
        self._in_title = tag == "title"
        if tag == "meta" and named.get("property"):
            self.found[named["property"]] = named.get("content") or ""

    def handle_endtag(self, tag):
        self._in_title = False

    def handle_data(self, data):
        self.text += data
        if self._in_title:
            self.title += data


def _parsed(page):
    parser = _Meta()
    parser.feed(page)
    parser.close()
    return parser


def card(visit):
    code, pages, facts, complaint = visit.curl("-A", "ChatPreview (computer guest)", "-L", paths=("/cottage",))
    if code:
        visit.say(f"No card: {complaint}")
        return False
    meta = _parsed(pages[0])
    title, text = meta.found.get("og:title"), meta.found.get("og:description")
    if not title:
        visit.say(f"You wrote nothing for me, so the card says only: {meta.title.strip() or visit.host}")
        return False
    visit.say(f"This is what your friends see in the chat:\n┌──────────\n│ {title}\n│ {text or ''}\n└──────────")
    return bool(text)


def tongues(visit):
    happy = 0
    for name, wish, reads in (("Anke", "de-DE,de;q=0.9,en;q=0.3", "de"), ("Rui", "pt-PT,pt;q=0.9,fr;q=0.5", "pt fr"),
                              ("Asha", "sw,en;q=0.7", "sw en")):
        code, pages, _, complaint = visit.curl("-i", "-H", f"Accept-Language: {wish}", paths=("/welcome",))
        if visit.stop.is_set():
            return False
        found = re.search(r"^content-language:\s*(\w+)", pages[0], re.I | re.M)
        spoken = found[1].lower() if found else ""
        if code or not spoken:
            visit.say(f"{name}: You did not say which language this is. {complaint}".strip())
        elif spoken in reads.split():
            happy += 1
            visit.say(f"{name}: {LANGUAGES[spoken]}, good. Thank you.")
        else:
            visit.say(f"{name}: That is {LANGUAGES.get(spoken, spoken)}, and I cannot read it.")
    return happy == 3


def doors(visit):
    right = 0
    for shop, word in (("bakery.example", "bread"), ("florist.example", "flowers")):
        code, pages, _, complaint = visit.curl(host=shop)
        if visit.stop.is_set():
            return False
        if not code and re.search(rf"\b{word}\b", pages[0], re.I):
            right += 1
            visit.say(f"I came to {shop} and found {word}.")
        else:
            visit.say(f"I came to {shop} and there was no word of {word}. Am I in the wrong shop? {complaint}".strip())
    return right == 2


def _raw(visit, pieces, pause=0.0, wait=PATIENCE):
    """For letters that no modern program writes. Returns what came back before the line was closed."""
    with socket.create_connection(("127.0.0.1", visit.port), timeout=5) as sock:
        for piece in pieces:
            sock.sendall(piece)
            sock.settimeout(pause or 0.2)
            try:
                if pause and sock.recv(1, socket.MSG_PEEK) == b"":
                    return None
            except TimeoutError:
                pass
            if visit.stop.is_set():
                return None
        got, end = b"", time.monotonic() + wait
        while time.monotonic() < end and not visit.stop.is_set():
            try:
                data = sock.recv(16384)
            except TimeoutError:
                continue
            if not data:
                break
            got += data
        return got


def old(visit):
    got = _raw(visit, [b"GET /\r\n"])
    if not got:
        visit.say("The line went dead.")
        return False
    text = got.decode("utf-8", "replace")
    if text.startswith("HTTP/"):
        visit.say("What is all this? I print whatever comes, and I was given:\n" + text[:300])
        return False
    visit.say("I read to you: " + re.sub(r"\s+", " ", _parsed(text).text).strip()[:300])
    return True


def burglar(visit):
    loot = []
    for path in ("/.env", "/wp-login.php", "/.git/config", "/backup.zip"):
        code, _, facts, _ = visit.curl("-A", "Mozilla/5.0 (computer guest)", paths=(path,))
        if visit.stop.is_set():
            return False
        if not code and 200 <= _status(facts) < 300:
            loot.append(path)
            visit.say(f"{path} is OPEN. I put this address on my list and pass it on.")
        elif code or not 400 <= _status(facts) < 500:
            loot.append(path)
            visit.say(f"{path}: an odd answer, {_status(facts) or 'none'}. Worth another try tomorrow.")
        else:
            visit.say(f"{path}: {_status(facts)}. Nothing.")
    visit.say("I come back tonight with friends." if loot else "Nothing to be had here. Next address.")
    return not loot


def eager(visit):
    started = time.monotonic()
    code, pages, facts, complaint = visit.curl("--retry", "3", "--retry-max-time", str(PATIENCE), paths=("/numbers",))
    if code or _status(facts) != 200:
        visit.say(f"I gave up. The last answer was {_status(facts)}. {complaint.splitlines()[-1] if complaint else ''}")
        return False
    if visit.knocks() < 2:
        visit.say("Served at once! Then I shall ask a hundred times a minute.")
        return False
    visit.say(f"I came {visit.knocks()} times in {time.monotonic() - started:.0f} seconds and waited as long as you told me.")
    return True


def slow(visit):
    lines = [b"GET /library HTTP/1.1\r\n", f"Host: {visit.host}\r\n".encode()]
    lines += [f"X-Thought-{n}: let me see...\r\n".encode() for n in range(1, 90)]
    if _raw(visit, lines, pause=2.0, wait=0) is None and not visit.stop.is_set():
        visit.say("You hung up on me! I had only just begun.")
        return True
    visit.say("I kept your line busy for three minutes, and it cost me nothing.")
    return False


def cakes(visit):
    order = ("-H", "Idempotency-Key: order-7Q4", "-d", "cake=walnut&for=Mrs+Ortega")
    code, first, _, _ = visit.curl(*order, paths=("/order",), patience=20)
    if visit.stop.is_set():
        return False
    if code == 0:
        visit.say(f"That was quick: {first[0].strip()[:80]!r}. Next time let me wait more than 20 seconds; that is my lesson.")
        return False
    visit.say("Twenty seconds and no answer. Did my order get lost? I send it again, with the same mark on it.")
    code, second, facts, complaint = visit.curl(*order, paths=("/order",))
    number = re.search(r"\d+", second[0])
    if code or not 200 <= _status(facts) < 300 or not number:
        visit.say(f"I still do not know whether I get a cake. {complaint}".strip())
        return False
    if int(number[0]) == 1:
        visit.say("Order number 1. So you knew my letter again, and I get one cake.")
        return True
    visit.say(f"Order number {number[0]}? Then number 1 is in the oven as well, and I pay for two.")
    return False


def joker(visit):
    entry = "Lovely stay! <script>alert('ha')</script> Tom & Jerry"
    code, pages, facts, complaint = visit.curl("-L", "--data-urlencode", f"entry={entry}", paths=("/guestbook",))
    if code or _status(facts) != 200:
        visit.say(f"I never got to see the book. {complaint or 'You answered ' + str(_status(facts))}")
        return False
    book = _parsed(pages[0])
    if any(tag == "script" for tag, _ in book.elements):
        visit.say("Ha! My code is part of your page now and runs in the browser of everybody who reads it.")
        return False
    if re.sub(r"\s+", " ", entry) in re.sub(r"\s+", " ", book.text):
        visit.say("My entry stands there letter for letter, and it does nothing. How dull.")
        return True
    visit.say("I cannot find my entry in the book. It should stand there exactly as I wrote it: " + entry)
    return False


GUESTS = {
    "watch": ("The watchman", "asks every few minutes whether your site is alive", "curl -I", watch),
    "pair": ("The thrifty guest", "wants two pages with one call", "curl", pair),
    "resume": ("The reader from the tunnel", "has the beginning of a story and wants the rest", "curl -C", resume),
    "feed": ("The feed reader", "comes for news, again and again", "curl with ETags", feed),
    "robot": ("The polite robot", "reads your rules before your pages", "Python's robots.txt reader and curl", robot),
    "card": ("The chat's messenger", "fetches a card for a link somebody pasted", "curl", card),
    "tongues": ("Three travellers", "want to be greeted in their own language", "curl", tongues),
    "doors": ("The errand boy", "looks for a bakery and a florist at one address", "curl", doors),
    "old": ("The browser from 1991", "knows only one kind of letter", "a one-line request", old),
    "burglar": ("The burglar", "tries the handles", "curl", burglar),
    "eager": ("The eager guest", "asks again until it is served", "curl --retry", eager),
    "slow": ("The slow guest", "never finishes its letter", "a request without an end", slow),
    "cakes": ("The impatient customer", "orders a cake and waits twenty seconds", "curl --max-time 20", cakes),
    "joker": ("The joker", "signs your guest book", "curl", joker),
}
COTTAGE = ["/", "/How-do-I-light-the-stove", "/Where-is-the-key", "/Is-the-lake-warm-enough-to-swim",
           "/What-is-the-wifi-password", "/Where-do-I-buy-bread-on-Sunday", "/May-I-bring-a-dog", "/What-bird-is-that-at-night"]


def _cottage(visit, target):
    visit.say(f"I asked for {target}")
    code, pages, facts, complaint = visit.curl("-H", "Cookie: rang=yes", paths=(target,), patience=130)
    if code or _status(facts) != 200:
        visit.say(complaint or f"You answered {_status(facts)}.")
        return False
    page = re.sub(r"(?s)<(style|title|form)\b.*?</\1>", "", pages[0])
    visit.say("I read: " + re.sub(r"\s+", " ", _parsed(page.replace("<", " <")).text).strip()[:300])
    return True


def invite(door, desk, guest, host, target=None):
    """Sends a guest to the door of a desk; its state shows on the desk while it is there."""
    if not shutil.which("curl"):
        raise LookupError("The guests need the program curl, and it is not installed on this computer.")
    if desk.guest and desk.guest["busy"]:
        raise LookupError("There is a guest at the door already. Serve that one first, or send it away.")
    if guest == "cottage":
        name, wish, program = "A cottage guest", "has a question about the house", "curl"
        act = lambda visit: _cottage(visit, target)  # noqa: E731
    else:
        name, wish, program, act = GUESTS[guest]
    server, port = door.side_door(desk, guest, PORTS)
    stop = threading.Event()
    before = max((e.id for e in desk.history), default=0)
    visit = Visit(port, host, stop, lambda: len([e for e in desk.history if e.who == guest and e.id > before]))
    desk.guest = {"id": guest, "name": name, "wish": wish, "program": program, "busy": True, "says": visit.says, "good": None}
    desk.dismiss = stop.set
    desk.bump()

    def run():
        good = False
        try:
            good = act(visit)
        except (OSError, ValueError, KeyError) as error:
            visit.say(f"I stumbled and had to leave: {error}")
        finally:
            shut(server)
            if stop.is_set():
                visit.say("You sent me away.")
            if good and guest != "cottage":
                desk.tick(guest_deed(guest))
            desk.guest = {**desk.guest, "busy": False, "good": good}
            desk.bump()

    threading.Thread(target=run, daemon=True).start()


def guest_deed(guest):
    return next(deed["id"] for deed in DEEDS if deed["guest"] == guest)
