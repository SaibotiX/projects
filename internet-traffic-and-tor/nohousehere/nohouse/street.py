"""The street, for practice only: be the neighbour, the grandmother or a stranger, put the house to sleep, use the purse.

Each person has a tor program of their own, as if it were their own computer. The pages here play Tor Browser's part:
they fetch through that tor and ask for a key when Tor says that one is needed. Nothing of the product imports this.
"""

import json
import re
import threading
from html import escape
from types import SimpleNamespace
from urllib.parse import urlencode

from . import envelope, pages
from .money import UNIT, MoneyError
from .house import OWNER, PLAN
from .tor import NoWay, Visitor
from .vault import Mistake, private_folder
from .web import Answer, serve

STRANGER = "stranger"
ONION = re.compile(rb"http://([a-z2-7]{56}\.onion)/")


class Street:
    def __init__(self, folder, network, home, hall):
        self._folder, self._network, self._home, self._hall = private_folder(folder), network, home, hall
        self._tors, self._lock = {}, threading.Lock()
        self.sleep = self.wake = None  # set by start.py
        self.asleep, self.chain, self.porter = False, None, ""

    def _kept(self):
        return json.loads((self._home / "house.json").read_text())

    def people(self):
        """{id: key or None}, as the cards lie on their tables. A card stays with them when the key is taken back."""
        kept = self._kept()
        return {**{i: k for i, k in [*kept["keys"].items(), *kept["gone"].items()] if i != OWNER}, STRANGER: None}

    def tor(self, who):
        with self._lock:
            if who not in self._tors:
                if len(self._tors) > 7:
                    raise Mistake("Eight computers are running for practice, which is enough for this one. Start the practice anew.")
                self._tors[who] = Visitor(self._folder / who, self._network)
                self._tors[who].wait_until_ready(60)
            return self._tors[who]

    def close(self):
        for tor in self._tors.values():
            tor.stop()

    def respond(self, request, parts):
        if (request.head.get("Host") or "").split(":")[0] not in ("127.0.0.1", "localhost"):
            raise ConnectionError
        origin = request.head.get("Origin")
        if request.method == "POST" and origin not in (None, "null", f"http://{request.head.get('Host')}"):
            raise ConnectionError
        try:
            answer = self._respond(request, parts)
        except Mistake as mistake:
            answer = self._show("Not now", f'<h1>Not now</h1><p class="err" role="alert">{escape(str(mistake))}</p><p><a class="b" href="/">To the street</a></p>', 400)
        return answer or Answer("Nothing here.", "text/plain", 404), lambda: True

    @staticmethod
    def _show(title, body, status=200, refresh=None):
        return Answer(pages.frame(title, '<p class="edge">Practice only. This page is not part of the product.</p>' + body, refresh=refresh), status=status)

    def _respond(self, request, parts):
        post = request.method == "POST"
        if parts == [""]:
            return self._front()
        if parts == ["purse"]:
            return self._purse(request, post)
        if parts == ["house"] and post:
            self.sleep() if request.take().form.get("do") == "sleep" else self.wake()
            return Answer(b"", status=303, Location="/")
        if len(parts) >= 3 and parts[0] == "who" and parts[1] in self.people():
            who, key = parts[1], self.people()[parts[1]]
            if parts[2:] == [""]:
                return self._table(who, key)
            if parts[2:] == ["browser"]:
                return self._browser(request, who)
            if parts[2:] == ["envelope"] and key:
                text = envelope.page(SimpleNamespace(kept=self._kept()), key)
                return self._framed(who, 200, {"Content-Type": "text/html; charset=utf-8"}, text.encode(), scripts=True) if text else None
            if parts[2:] == ["key"] and post:
                form = request.take().form
                self.tor(who).put_key(form.get("address", ""), re.sub(r"\s", "", form.get("key", "")).upper()) if self._sound(form) else None
                return Answer(b"", status=303, Location=f"/who/{who}/at/{form.get('address', '')}/" + form.get("path", ""))
            if parts[2:] == ["anew"] and post:
                self.tor(who).forget()
                return Answer(b"", status=303, Location=f"/who/{who}/")
            if parts[2] == "at" and len(parts) >= 5:
                return self._visit(request, who, key, parts[3], "/".join(parts[4:]))
        return None

    @staticmethod
    def _sound(form):
        if not re.fullmatch(r"[a-z2-7]{56}\.onion", form.get("address", "")):
            raise Mistake("That is no onion address.")
        return re.fullmatch(r"[A-Za-z2-7]{52}", re.sub(r"\s", "", form.get("key", "")))  # a wrong one is asked for again, as in Tor Browser

    def _front(self):
        cards = "".join(f'<li class="row"><span><b>{escape(k["name"]) if k else "A stranger"}</b> <small>{"holds a card" if k else "has nothing, but may type any address"}</small></span>'
                        f'<a class="b" href="/who/{i}/">Be {escape(k["name"]) if k else "a stranger"}</a></li>' for i, k in self.people().items())
        state = ('<p>The computer at home is <b>asleep</b>. Nobody can come in, not even you.</p><form method="post" action="/house"><button class="on" name="do" value="wake">Wake it up</button></form>'
                 if self.asleep else '<p>The computer at home is <b>awake</b>.</p><form method="post" action="/house"><button name="do" value="sleep">Let it sleep</button></form>')
        return self._show("The street", f"""<h1>The street</h1><p class="lead">Here you play everybody else. Your own place is <a href="{self._hall}">the hall of your house</a>. All of it runs on a Tor network of its own inside this computer.</p>
<ol><li>Go to <a href="{self._hall}">the hall</a>, look through Priya's eyes, and cut a key for somebody new.</li><li>Come back here and be that person: open the address on the card, and give the key when asked.</li>
<li>Take the key back in the hall while you are still inside here, and click on anything.</li><li>Take on the porter in the hall, let the computer sleep, and leave a sealed letter as Priya.</li></ol>
<div class="two"><section class="rack"><h2>Who is out here</h2><ul class="plain">{cards}</ul></section><section class="paper"><h2>The computer at home</h2>{state}<h3>The purse</h3>
<p>Worthless coins to pay the porter with.</p><p><a class="b" href="/purse">Open the purse</a></p></section></div>""")

    def _table(self, who, key):
        if not key:
            body = "<p class=lead>A stranger has no card. Type an address you know, or invent one.</p>"
        else:
            doors = key.get("doors") or {r: f"http://{self._address(r)}/{w}/" for r, w in key["words"].items()}
            body = (f'<p class="lead">{escape(key["name"])} has this card on the table. In real life it is a page to print, or a file.</p><section class="paper"><h2>The card</h2>'
                    + "".join(f'<h3>{PLAN[r][0]}</h3><code class="copy">{escape(a)}</code><p><a class="b" href="browser?{urlencode({"go": a})}">Open it in {escape(key["name"])}\'s browser</a></p>'
                              for r, a in doors.items() if a and r in PLAN)
                    + f'<h3>The key, the same for every door</h3><code class="copy">{key["secret"]}</code>'
                    + ('<h3>For when nobody answers</h3><p><a class="b" href="browser?envelope=1">Open “sealed letter.html”</a></p>' if self._kept()["porter"] else "") + "</section>")
        return self._show("Somebody else", f'<p class="eyes"><a class="b" href="/">To the street</a></p><h1>{escape(key["name"]) + "’s table" if key else "A stranger"}</h1>{body}{self._bar("")}')

    def _address(self, room):
        path = self._home / "doors" / room / "hostname"
        return path.read_text().strip() if path.exists() else "unknown"

    @staticmethod
    def _bar(value):
        return (f'<form class="paper gap" action="browser"><label>Address<input type="text" name="go" value="{escape(value)}" placeholder="http://….onion/…"></label><button class="do">Go</button></form>')

    def _browser(self, request, who):
        name = escape((self.people()[who] or {"name": "a stranger"})["name"])
        wanted, source = request.query.get("go", ""), None
        found = re.search(r"([a-z2-7]{56}\.onion)/?(\S*)", wanted)
        if "envelope" in request.query:
            source, wanted = "envelope", "sealed letter.html"
        elif found:
            source = f"at/{found[1]}/{found[2]}"
        view = (f'<iframe sandbox="allow-forms allow-scripts allow-downloads" title="The page" src="{escape(source)}"></iframe>' if source else
                '<p class="err">That is no onion address. It has 56 letters and digits before “.onion”.</p>')
        shown = Answer(pages.frame("A browser", f'<p class="edge">Practice only. This stands for Tor Browser on the computer of {name}.</p><p class="eyes"><a class="b" href="./">Back to the table of {name}</a>'
                                   f'<a class="b" href="/">To the street</a><form method="post" action="anew"><button>New Identity</button></form></p>{self._bar(wanted) if source != "envelope" else ""}{view}'))
        shown.head["Content-Security-Policy"] = shown.head["Content-Security-Policy"] + "; frame-src 'self'"
        return shown

    def _visit(self, request, who, key, address, path):
        if not re.fullmatch(r"[a-z2-7]{56}\.onion", address):
            raise Mistake("That is no onion address.")
        query = "?" + urlencode(request.query) if request.query else ""
        body = request.raw(30 * 2**20) if request.method == "POST" else None
        head = {n: request.head[n] for n in ("Content-Type", "Range") if request.head.get(n)}
        try:
            status, told, data = self.tor(who).fetch(address, "/" + path + query, request.method, body, head)
        except NoWay as no:
            return self._framed(who, 200, {"Content-Type": "text/html; charset=utf-8"}, self._no_way(who, key, no, address, path).encode())
        except OSError:
            text = "<h1>The connection was reset</h1><p>There was a line, and the other side hung up without a word.</p>"
            return self._framed(who, 200, {"Content-Type": "text/html; charset=utf-8"}, pages.frame("Reset", text, False).encode())
        return self._framed(who, status, told, data)

    def _framed(self, who, status, told, data, scripts=False):
        kind = told.get("Content-Type", "application/octet-stream")
        if kind.startswith("text/html"):
            data = ONION.sub(rb"/who/" + who.encode() + rb"/at/\1/", data)
        answer = Answer(data, kind, status, **{n.replace("-", "_"): told[n] for n in ("Content-Disposition", "Location", "Content-Range", "Accept-Ranges") if told.get(n)})
        answer.head["Content-Security-Policy"] = ("default-src 'none'; style-src 'unsafe-inline'; img-src http: data:; form-action http:; " + ("script-src 'unsafe-inline'; " if scripts else ""))
        answer.head["Cross-Origin-Resource-Policy"] = "cross-origin"
        return answer

    @staticmethod
    def _no_way(who, key, no, address, path):
        again = '<p><a class="b" href="">Try again</a></p>'
        if no.meaning == "needs-key":
            wrong = "<p>The key that was given does not fit any more, or never did.</p>" if no.code == 0xF5 else ""
            return pages.frame("A key, please", f"""<div class="paper"><h1>This onion site asks for a key</h1><p>Tor says no more than that ({no.code:#x}).</p>{wrong}
<form method="post" action="/who/{who}/key"><input type="hidden" name="address" value="{address}"><input type="hidden" name="path" value="{escape(path)}">
<label>Your key<input type="text" name="key" autocomplete="off" value="{key["secret"] if key and no.code == 0xF4 else ""}"></label><button class="do">OK</button></form></div>""", False)
        if no.meaning == "nothing":
            return pages.frame("Not found", f"<h1>Onion site not found</h1><p>Tor's address book has no such address ({no.code:#x}).</p>{again}", False)
        return pages.frame("No answer", f"<h1>Nobody answers</h1><p>The address is in Tor's address book, but the computer behind it does not answer ({no.code:#x}). Perhaps it is asleep.</p>{again}", False)

    def _purse(self, request, post):
        porter = self._kept()["porter"] or {}
        address, said = porter.get("pay"), ""
        if post:
            form = request.take().form
            if not self.chain:
                raise Mistake("The purse is still opening. That takes a minute after the start.")
            try:
                amount = float(form.get("amount", "").replace(",", "."))
                if not 0 < amount <= 1:
                    raise ValueError
                self.chain.pay(form.get("address", "").strip(), int(amount * UNIT))
            except ValueError:
                raise Mistake("Write an amount between 0 and 1.") from None
            except MoneyError as error:
                raise Mistake(f"The purse could not pay: {error}. After a payment, wait a few seconds for the change to come back.") from None
            said = f'<p class="note" role="status">Paid. In a few seconds the porter sees it: <a style="color:#fff" href="{self._hall}">to the hall</a>, then “a porter”.</p>'
        ready = "" if self.chain else "<p>The purse is still opening; this takes about a minute after the start.</p>"
        hint = "" if address else "<p>Take on the porter in the hall first; then his address for payments stands here.</p>"
        return self._show("The purse", f"""<p class="eyes"><a class="b" href="/">To the street</a></p><h1>The purse</h1>{said}{ready}{hint}<p class="lead">Worthless coins of a private chain. They stand for a Monero wallet on your telephone.</p>
<form method="post" class="paper"><label>To<input type="text" name="address" value="{escape(address or "")}"></label><label>How much, in XMR<input type="text" name="amount" value="0.01"></label><button class="do">Pay</button></form>""")

    def open(self, port):
        serve(port, self.respond)
