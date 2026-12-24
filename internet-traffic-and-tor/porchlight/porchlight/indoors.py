"""Indoors: the program that people run on their own computer, so that no secret goes to the porch.

    python3 indoors.pyz --porch http://ADDRESS.onion [--site FOLDER] [--tor 127.0.0.1:9050]

With --site, the folder that holds hs_ed25519_secret_key, you are the owner: read letters, take coins,
answer, speak at your door. Without it you can seal a letter for a site and read the answer.
It needs nothing but Python, and shows its pages at an address on this machine.
"""

import argparse
import json
import secrets
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import keys, tor

_STATES = {"lit": "The porch sees your light: the site answers.",
           "shut": "Your Tor answers, but the website behind it does not. Restart the web server.",
           "left": "Your site announced itself recently, but nobody can get through to it now.",
           "dark": "Your site is dark: Tor’s directory holds no announcement of it.",
           "locked": "Your site admits only visitors with a key."}


class Post:
    """The way to the porch."""

    def __init__(self, porch, socks):
        place = urlsplit(porch)
        host = place.hostname or ""
        if host.endswith(".onion"):
            self._socks, self._onion = socks, keys.read_onion(host)
        elif host == "127.0.0.1":
            self._socks, self._onion = None, ""
        else:
            raise SystemExit("--porch must be the .onion address of a porch, with http:// before it.")
        self._port = place.port or 80

    def ask(self, method, path, value=None):
        try:
            status, body = tor.request(self._socks, self._onion, method, path,
                                       b"" if value is None else json.dumps(value).encode(), self._port)
            answer = json.loads(body)
        except (OSError, ValueError, IndexError) as error:
            raise keys.Mistake(f"The porch cannot be reached. Is Tor running? Try again in a minute. ({error})") from error
        if status == 404:
            raise keys.Mistake("The porch knows no such envelope.")
        if status != 200:
            raise keys.Mistake(answer.get("error", "The porch refused this."))
        return answer


class Indoors:
    def __init__(self, post, site):
        self._post, self.site = post, site

    def bundle(self):
        return self._post.ask("GET", f"/porch/{self.site.onion}/bundle")

    def order(self, kind, body):
        moment = int(time.time() * 1000)
        signature = self.site.sign(keys.statement(self.site.onion, kind, moment, body))
        self._post.ask("POST", f"/porch/{self.site.onion}/owner",
                       {"kind": kind, "time": moment, "body": body, "signature": signature.hex()})

    def answer(self, mark, text):
        sealed = self.site.open(bytes.fromhex(mark)).seal("reply", text)
        self.order("reply", f"{mark} {sealed.hex()}")

    def send(self, onion, letter):
        code = keys.new_code()
        mine = keys.envelope_of(code, onion)
        self._post.ask("POST", "/envelope", {
            "onion": onion, "mark": mine.mark.hex(), "letter": mine.seal("letter", letter).hex(),
            "view": mine.view.to_bytes(32, "little").hex(), "spend": mine.spend_public.hex()})
        return code

    def look_up(self, code):
        row = self._post.ask("GET", f"/envelope/{keys.mark_of(code).hex()}")
        mine = keys.envelope_of(code, row["onion"])
        return (row["onion"], mine, mine.unseal("letter", bytes.fromhex(row["letter"])),
                mine.unseal("reply", bytes.fromhex(row["reply"])) if row["reply"] else "")


def _page(title, body):
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>{escape(title)}</title><link rel="stylesheet" href="indoors.css">{body}')


def _told(text, bad=False):
    return f'<p class="told{" bad" if bad else ""}" role="status">{escape(text)}</p>' if text else ""


def _day(moment):
    return time.strftime("%-d %B %Y", time.gmtime(moment))


def _form(do, inside, **hidden):
    fields = "".join(f'<input type="hidden" name="{name}" value="{escape(str(value))}">' for name, value in hidden.items())
    return f'<form method="post"><input type="hidden" name="do" value="{do}">{fields}{inside}</form>'


def _amount(units):
    return f"{units / 10**12:.12f}".rstrip("0").rstrip(".")


def _letter(site, item, height):
    try:
        envelope = site.open(bytes.fromhex(item["mark"]))
        text = envelope.unseal("letter", bytes.fromhex(item["letter"]))
        reply = envelope.unseal("reply", bytes.fromhex(item["reply"])) if item["reply"] else ""
    except keys.Mistake as error:
        return f'<article class="letter"><small>{_day(item["time"])}</small><p>{escape(str(error))}</p></article>'
    purse, there = "", [coin for coin in item["coins"] if not coin["gone"]]
    if there and envelope.spend_public.hex() != item["spend"]:
        purse = '<p class="coins gone">Coins are said to lie here, but in a purse your key cannot open. Expect none.</p>'
    elif there:
        wait = max(coin["height"] for coin in there) + 10 - height
        ready = f"In about {2 * wait} minutes the network lets them go." if wait > 0 else "They are ready to be taken."
        purse = f"""<div class="coins"><b>{_amount(sum(coin["amount"] for coin in there))} XMR lie in this letter.</b> {ready}
<details><summary>Take them</summary><p>In a Monero wallet such as Feather or Cake choose “restore from words”,
type these 25 words, and send the coins on to yourself. Do it soon: until then the giver can take them back.</p>
<pre>{envelope.words()}</pre><p class="hint">Restore height, if asked: {item["since"]}</p></details></div>"""
    elif item["coins"]:
        purse = '<p class="coins gone">The coins of this letter have been taken, by you or by the giver.</p>'
    done = f'<p><b>You answered:</b></p><p class="text">{escape(reply)}</p>' if reply else ""
    name = f'r{item["mark"][:8]}'
    return f"""<article class="letter"><small>{_day(item["time"])}</small><p class="text">{escape(text)}</p>{purse}{done}
{_form("answer", f'<label for="{name}">{"Answer again" if reply else "Answer"}</label><textarea id="{name}" name="text" rows="2" maxlength="4000" required></textarea><button>Seal the answer</button>', mark=item["mark"])}</article>"""


def owner_page(site, bundle, told=""):
    letters = "".join(_letter(site, item, bundle["height"]) for item in bundle["letters"])
    words = "".join(f'<li><p>{escape(row["text"])}</p>'
                    + _form("unsay", '<button class="small">Take it down</button>', id=row["id"]) + "</li>"
                    for row in bundle["words"])
    notes = "".join(f'<li><p>{escape(row["text"])}</p><small>{escape(row["name"]) or "Someone"}, {_day(row["time"])}</small>'
                    + _form("sweep", '<button class="small">Remove</button>', id=row["id"]) + "</li>"
                    for row in bundle["notes"])
    closed = bundle["closed"]
    onion = site.onion
    return _page("Indoors", f"""<main><h1>You are inside. This is your house.</h1>
<p class="enamel"><b>{onion[:4]}…{onion[-8:-4]}</b><span>{" ".join(onion[at:at + 8] for at in range(0, 56, 8))} .onion</span></p>
<p>{_STATES.get(bundle["state"], "The porch has not seen your house yet.")}</p>{_told(told)}
<div class="rooms"><div><section><h2>Letters under the door</h2>{letters or "<p>None yet.</p>"}</section></div>
<div><section><h2>Speak at your door</h2>{_form("speak", '<label for="w">Everyone who comes by reads this, signed with your key</label><textarea id="w" name="text" rows="4" maxlength="2000" required placeholder="Back on Sunday. / We moved to …"></textarea><button>Sign and say it</button>')}
<ul class="talk" style="margin-top:16px">{words}</ul></section>
<section><h2>What visitors say outside</h2><ul class="talk">{notes or "<li>Nobody has said anything.</li>"}</ul>
{_form("close", f'<button class="small">{"Let people talk here again" if closed else "Close the talk on your porch"}</button>', body="no" if closed else "yes")}
</section></div></div></main>""")


def giver_page(told="", bad=False, onion="", letter="", code="", found=None):
    fresh = ""
    if code and not found:
        fresh = f"""<section><h2>Your letter is under the door</h2><p>Write this code down. Nobody can find it again for you.</p>
<p class="code">{escape(code)}</p></section>"""
    if found:
        site, mine, text, reply = found
        fresh = f"""<section><h2>{"The owner has answered" if reply else "No answer yet"}</h2>
<p class="letter text">{escape(reply) or "Come back later with the same code."}</p>
<h2>What you wrote to {site[:4]}…{site[-8:-4]}</h2><p class="letter text">{escape(text)}</p>
<h2>The purse in this envelope</h2><p>To put coins in, send Monero to this address. The owner’s key opens the same purse.
The porch looks for them for two days after sealing, so send them soon.</p>
<pre>{mine.address("mainnet")}</pre><details><summary>Take coins back</summary><p>Restore a Monero wallet from these 25
words.</p><pre>{mine.words()}</pre></details></section>"""
    return _page("Seal a letter", f"""<main class="narrow"><h1>Seal a letter on your own computer</h1>{_told(told, bad)}{fresh}
<section>{_form("send", f'''<label for="o">Address of the site</label><input id="o" name="onion" value="{escape(onion)}" required>
<label for="l">Your letter to its owner</label><textarea id="l" name="text" rows="7" maxlength="4000" required>{escape(letter)}</textarea>
<button>Seal it and slip it under the door</button>''')}</section>
<section><h2>Look for an answer</h2>{_form("look", '<label for="c">Your envelope code</label><input id="c" name="code" required><button>Look</button>')}</section></main>""")


class Handler(BaseHTTPRequestHandler):
    indoors = None
    door = ""  # an unguessable path, so that no other page in the browser can reach this program

    def log_message(self, *_):
        pass

    def _send(self, body, kind="text/html; charset=utf-8", status=200):
        self.send_response_only(status)
        for name, value in {"Content-Type": kind, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                            "X-Frame-Options": "DENY", "Content-Security-Policy": "default-src 'none'; style-src 'self'"
                            " 'unsafe-inline'; form-action 'self'; base-uri 'none'"}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body.encode())

    def _known(self):
        host = self.headers.get("Host", "").split(":")[0]
        if host in ("127.0.0.1", "localhost") and self.path.startswith(self.door):
            return True
        self._send(_page("Closed", "<main><h1>Open the address that the program printed.</h1></main>"), status=404)
        return False

    def do_GET(self):
        if not self._known():
            return
        if self.path == self.door + "indoors.css":
            return self._send(files(__package__).joinpath("indoors.css").read_text(), "text/css")
        self._answer()

    def do_POST(self):
        if not self._known():
            return
        body = self.rfile.read(min(int(self.headers.get("Content-Length", "0")), 100_000)).decode()
        self._answer({name: values[0].replace("\r\n", "\n") for name, values in parse_qs(body).items()})

    def _answer(self, form=None):
        form = form or {}
        try:
            self._send(self._owner(form) if self.indoors.site else self._giver(form))
        except keys.Mistake as error:
            if self.indoors.site:
                self._send(_page("That did not work", f'<main class="narrow"><h1>That did not work</h1>{_told(str(error), True)}'
                                 f'<section><a href="{self.door}">Try again</a></section></main>'), status=502)
            else:
                self._send(giver_page(str(error), True, form.get("onion", ""), form.get("text", "")), status=400)

    def _owner(self, form):
        do, told = form.get("do"), ""
        text = form.get("text", "").strip()
        if do == "speak" and text:
            self.indoors.order("word", text)
            told = "You said it at your door."
        elif do == "answer" and text:
            self.indoors.answer(form["mark"], text)
            told = "Your answer is sealed and waits for the one who wrote."
        elif do in ("unsay", "sweep"):
            self.indoors.order(do, form["id"])
            told = "Taken down."
        elif do == "close":
            self.indoors.order("close", form["body"])
            told = "The talk is closed." if form["body"] == "yes" else "People can talk again."
        return owner_page(self.indoors.site, self.indoors.bundle(), told)

    def _giver(self, form):
        if form.get("do") == "send":
            code = self.indoors.send(keys.read_onion(form.get("onion", "")), form.get("text", "").strip())
            return giver_page(code=code)
        if form.get("do") == "look":
            return giver_page(found=self.indoors.look_up(form.get("code", "")), code=form.get("code", ""))
        return giver_page()


def serve(porch, socks, site, port):
    """(server, address on this machine)"""
    door = f"/{secrets.token_urlsafe(16)}/"
    handler = type("IndoorsHandler", (Handler,), {"indoors": Indoors(Post(porch, socks), site), "door": door})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    return server, f"http://127.0.0.1:{server.server_port}{door}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--porch", required=True)
    parser.add_argument("--site", type=Path)
    parser.add_argument("--tor", default="127.0.0.1:9050")
    parser.add_argument("--port", type=int, default=0, help="port for the pages on this machine; default: any free one")
    a = parser.parse_args()
    host, port = a.tor.rsplit(":", 1)
    try:
        site = keys.SiteKey.read(a.site / keys.SECRET_FILE) if a.site else None
        server, address = serve(a.porch, (host, int(port)), site, a.port)
    except (OSError, keys.Mistake) as error:
        raise SystemExit(f"This did not start: {error}") from error
    print(f"Open this in your browser: {address}\nStop with Ctrl-C.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
