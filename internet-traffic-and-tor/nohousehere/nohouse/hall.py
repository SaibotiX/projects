"""The hall: the owner's own room, with the rack of keys, the eyes of others, the doormat and the help.

It is reached at the computer itself through 127.0.0.1, or from anywhere through an onion address of its own that only
the owner's key opens. Both lead through the owner's secret word.
"""

import json
import time
from html import escape
from urllib.parse import urlencode

from . import backup, card, draw, pages
from .eyes import FINDER, WORLD
from .house import HALL, OWNER, PLAN, SPANS
from .help import help_page, trouble_page
from .tor import TorError
from .vault import Mistake
from .web import RULES, Answer, Silence, download, go

TOLD = {"nothing": "nothing: no such address", "asleep": "an entry in the address book, but nobody is at home", "needs-key": "“this needs a key”, and nothing else",
        "silent": "a line that hangs up without a word", "trouble": "no clear answer: Tor itself had trouble", "open": "the door opened"}


class Hall:
    def __init__(self, house, rooms, practice=None):
        self.house, self.rooms, self.practice = house, rooms, practice  # practice: address of the street, or None
        self.eyes = self.letterbox = None  # set when Tor is ready
        self.ready, self.trouble = False, None

    def respond(self, request, parts, home=True):
        if home and (request.head.get("Host") or "").split(":")[0] not in ("127.0.0.1", "localhost"):
            raise Silence  # a page elsewhere that points its own name at this computer
        if home and self.practice and parts == [""]:
            word = self.house.guest(OWNER)["words"][HALL]
            return go(f"/{word}/"), lambda: True
        if self.house.admit(HALL, parts[0], count=not home and request.head.get("Looking") != self.rooms.looking) != OWNER:
            raise Silence
        if len(parts) == 1:
            return go(f"/{parts[0]}/"), lambda: True
        try:
            answer = self._page(request, parts[1:])
        except Mistake as mistake:
            answer = self._home(request, mistake=str(mistake), status=400)
        except TorError as error:
            answer = self._home(request, mistake=f"{error}. The rooms already follow the change; the address book of Tor does not yet. "
                                "Stop the program and start it again.", status=500)
        return answer or Answer(self._frame("Nothing here", '<h1>There is nothing here.</h1><p><a class="b" href="./">To the hall</a></p>'), status=404), lambda: True

    def _frame(self, title, body, wide=True, refresh=None):
        edge = (f'<p class="edge">Practice: the house and its people are made up. Everything stays inside this computer. '
                f'<a href="{self.practice}">To the street, to be the others</a></p>') if self.practice else ""
        return pages.frame(title, edge + body, wide, refresh)

    def _page(self, request, parts):
        if parts[0] == "in" and len(parts) == 3 and parts[1] in PLAN:
            request.page = parts[2]
            return self.rooms.enter(request, OWNER, parts[1], home=True)
        if parts[0] == "eyes" and len(parts) == 4:
            return self._through(request, *parts[1:])
        if len(parts) != 1:
            return None
        page, post = parts[0], request.method == "POST"
        if page == "":
            return self._home(request)
        if post and page in ("cut", "back", "lock", "renew", "hire", "dismiss", "look", "burn", "backup"):
            return getattr(self, "_" + page)(request.take())
        if page == "card":
            return self._card(request)
        if page == "see":
            return self._see(request)
        if page == "porter":
            return self._porter()
        if page == "file":
            path, name = self.letterbox.file(request.query.get("id", "")) if self.letterbox else (None, None)
            return download(path, name, request.head) if path else None
        if page == "help":
            return Answer(self._frame("Help", help_page(), False))
        if page == "trouble":
            return Answer(self._frame("When something goes wrong", trouble_page(self.house), False))
        return None

    # -- doing

    def _must_be_ready(self):
        if not self.ready:
            raise Mistake("Tor is still starting. Please try again in a minute.")

    def _cut(self, request):
        self._must_be_ready()
        form = request.form
        uses = {v for n, v in request.many if n == "use"}
        rooms = {v: v in uses for n, v in request.many if n == "room"}
        span = form.get("span", "")
        if span == "minute" and not self.practice:
            raise Mistake("Choose how long the key should work.")
        who = self.house.cut(form.get("name"), rooms, span, form.get("day"))
        self.eyes.forget()
        return go(f"./?eye={who}&new=1")

    def _back(self, request):
        self._must_be_ready()
        who = request.form.get("key", "")
        self.house.take_back(who)
        self.eyes.forget()
        return go(f"./?eye={who}")

    def _lock(self, request):
        self._must_be_ready()
        self.house.change_lock(request.form.get("room", ""))
        self.eyes.forget()
        return go("./?said=lock")

    def _renew(self, request):
        """Answers with the new card itself, because the old way into the hall ends here."""
        self._must_be_ready()
        self.house.renew_owner()
        self.eyes.forget()
        key = self.house.guest(OWNER)
        body = ('<p class="note">Everything has a new address now, and your old key opens nothing. Save this card, then hand out new cards to your guests. '
                f'At the computer itself you now come in here: <a href="/{key["words"][HALL]}/">the hall</a>.</p>')
        return Answer(self._frame("Your new key", f'{card.STYLE}{body}<div class="paper gap">{card.body(self.house, OWNER, key)}</div>', False))

    def _hire(self, request):
        self._must_be_ready()
        self.letterbox.hire(request.form.get("address"))
        return go("porter")

    def _dismiss(self, request):
        self.letterbox.dismiss()
        return go("porter")

    def _look(self, request):
        self._must_be_ready()
        self.letterbox.look()
        return go(request.form.get("to") if request.form.get("to") == "porter" else "./#doormat")

    def _burn(self, request):
        self.letterbox.burn(request.form.get("id", ""))
        return go("./#doormat")

    def _backup(self, request):
        self._must_be_ready()
        data = backup.make(self.house, request.form.get("phrase", ""))
        return Answer(data, "application/octet-stream", Content_Disposition='attachment; filename="house.backup"')

    # -- looking

    def _look_as(self, who, again):
        """(what the street shows, caption, seconds until the page should ask again or None)"""
        keys, gone = self.house.keys(), self.house.gone()
        if not self.ready:
            why = escape(self.trouble) if self.trouble else "Tor is starting. Your doors stand in a minute or two."
            return draw.street("house", frozenset()), f"<p>{why}</p>", None if self.trouble else 3
        if who == OWNER:
            return draw.street("house", frozenset([HALL, *PLAN])), "<p>This is your house. Every room has light, wherever you are in the world.</p>", None
        look = self.eyes.look(who, again)
        end = time.monotonic() + 5
        while not look["done"] and time.monotonic() < end:
            time.sleep(.05)
        if not look["done"]:
            return draw.street("grass"), "<p>Somebody is walking through the Tor network to your door, with their key in hand. This takes a moment …</p>", 2
        doors, now = look["doors"], self.house.clock()
        open_ = [d["room"] for d in doors if d["what"] == "open"]
        what = {d["what"] for d in doors}
        note = f'<p><small>A real knock through Tor, {pages.moment(look["at"], time.time())}. <a href="?{urlencode({"eye": who, "again": 1})}">Look again</a></small></p>'
        rows = "".join(f'<tr><td>{PLAN[d["room"]][0] if d["room"] in PLAN else "An address"}</td><td>{TOLD[d["what"]]}, after {d["took"]:.1f} seconds</td><td>'
                       + (f'<a href="see?{urlencode({"who": who, "room": d["room"]})}">See the room as {escape(keys[who]["name"])} sees it</a>' if d["what"] == "open" and who in keys else "")
                       + "</td></tr>" for d in doors)
        table = f"<table>{rows}</table>{note}"
        if who == WORLD:
            if "nothing" in what:
                return draw.street("grass"), ("<p>This is what all the world sees: grass. We knocked at an address that was never anybody's, and that is all anyone can do who "
                                              "does not have yours. No list of addresses exists, and one is 56 letters and digits long, too many to try.</p>" + table), None
        elif who == FINDER:
            if "needs-key" in what:
                return draw.street("hedge"), ("<p>A stranger who found one of your addresses, on a lost card for example, does not see grass. Tor tells them: something here "
                                              "needs a key. Not what it is, not whose, not where. They can tell whether it is still there, and when its entry is renewed, but they cannot "
                                              "reach your computer to knock on it.</p>" + table), None
        elif who in keys:
            name = escape(keys[who]["name"])
            if open_:
                words = pages.listed(PLAN[r][0].lower() for r in open_)
                shut = "" if len(open_) == len(doors) else " Not every door has answered; look again in a few seconds."
                return draw.street("house", frozenset(open_)), (f"<p>{name} sees your house, and light in {'one room' if len(open_) == 1 else f'{len(open_)} rooms'}: {words}. "
                                                                f"The rest is bare wall: nothing says that there are more rooms, or other guests.{shut}</p>" + table), None
            return draw.street("hedge"), f"<p>{name} does not get in yet. A new key can take some seconds until Tor's address book knows it.</p>" + table, 3
        elif who in gone:
            name = escape(gone[who]["name"])
            ended = gone[who]["ended"]
            if not open_:
                after = f"<p>{name} is outside. The key stopped {pages.moment(ended, now)}. "
                if "needs-key" in what:
                    after += ("Their Tor still says that something here needs a key, because they know the address; it says no more than that. To take even this away, "
                              '<a href="trouble">change the lock</a> of the room: the old address then dies, and within about three hours it is like one that never existed.</p>')
                else:
                    after += "Nobody answers at the address on their card.</p>"
                return draw.street("hedge" if "needs-key" in what else "grass"), after + table, None
            return draw.street("house", frozenset(open_)), f"<p>{name} still gets in. Look again in a second.</p>" + table, 1
        return draw.street("grass"), "<p>The look did not work out: Tor gave no clear answer. Look again in a few seconds.</p>" + table, None

    def _home(self, request, mistake=None, status=200):
        query = request.query
        keys, gone, now = self.house.keys(), self.house.gone(), self.house.clock()
        who = query.get("eye", OWNER)
        if who not in keys and who not in gone and who not in (WORLD, FINDER):
            who = OWNER
        png, caption, refresh = self._look_as(who, "again" in query)
        recent = who in gone
        eyes = [(i, k["name"]) for i, k in keys.items()] + [(WORLD, "A stranger"), (FINDER, "A stranger who found an address")]
        if recent:
            eyes.append((who, f"{gone[who]['name']}, now"))
        bar = "".join(f'<a class="b{" on" if i == who else ""}"{" aria-current=true" if i == who else ""} href="?{urlencode({"eye": i})}#street">{escape(n)}</a>' for i, n in eyes)
        said = '<p class="note" role="status">The room has a new address. Hand out new cards to everybody who has a key for it.</p>' if query.get("said") == "lock" else ""
        if mistake:
            said = f'<p class="err" role="alert">{escape(mistake)}</p>'
        elif "new" in query and who in keys:
            said = (f'<p class="note" role="status">The key for {escape(keys[who]["name"])} hangs on the rack. <a style="color:#fff" href="card?{urlencode({"key": who})}">'
                    "Open the card to hand over</a></p>")
        if refresh and "new" in query:
            refresh = f"{refresh}; url=?{urlencode({'eye': who, 'new': 1})}"
        elif refresh and query:
            refresh = f"{refresh}; url=?{urlencode({'eye': who})}"
        body = f"""<h1>Whoever has no key does not find a locked door. They find no house.</h1>
<p class="lead">The small computer at home has photos, films, papers, a list for the house, and the heating. You reach it from anywhere, and let some people into some rooms, without a
company in between and without a door on the open internet that strangers can rattle. Cut a key, and look through other people’s eyes.</p>{said}
<nav class="eyes" id="street" aria-label="Look at the street as">Look as {bar}</nav>
{pages.picture(png, "The street at night")}<div class="cap" role="status">{caption}</div>
<div class="two"><section class="rack"><h2>The rack in your hall</h2><div class="hooks">{"".join(self._hook(i, k, now, "new" in query and i == who) for i, k in keys.items())}</div></section>
{self._cutter(request, mistake)}</div>{self._doormat(now)}
<div class="more"><section><h2>Your rooms</h2><p>{"<br>".join(f'<a href="in/{r}/">{PLAN[r][0]}</a>, {PLAN[r][1]}' for r in PLAN)}</p></section>
<section><h2>Why no house</h2><p>The computer at home has addresses inside the Tor network, one for each room. They are in no list and cannot be guessed. The directions behind them are locked
with the keys on your rack. Somebody who has an address but no key learns that something is there which needs a key, and nothing more.</p></section>
<section><h2>What it costs</h2><p>The house is free. If your computer sleeps, <a href="porter">a porter</a> can take in letters, sealed so that only you can open them, for nothing if a friend runs him, or for a small sum in Monero,
because he should know neither your name nor where you live.</p></section></div>
<p class="gap eyes"><a class="b" href="help">Help, and how to do this at your real home</a><a class="b" href="trouble">Something is lost or stolen</a></p>"""
        return Answer(self._frame("No House Here", body, refresh=refresh), status=status)

    def _hook(self, who, key, now, new):
        image = pages.picture(draw.key(tuple(r for r in PLAN if r in key["rooms"]), tuple(PLAN), who == OWNER), "", "")
        if who == OWNER:
            return f'<div class="k">{image}<b>You</b><small>every room</small><a class="b" href="card?key={OWNER}">Your card</a></div>'
        used = f"last used {pages.moment(max(key['used'].values()), now)}" if key["used"] else "never used yet"
        rooms = pages.listed(PLAN[r][0].lower() for r in PLAN if r in key["rooms"])
        name = escape(key["name"])
        return (f'<div class="k{" new" if new else ""}">{image}<b>{name}</b><small>{rooms}</small><small>{pages.until(key["until"], now)}</small><small>{used}</small>'
                f'<a class="b" href="card?{urlencode({"key": who})}" aria-label="The card for {name}">Card</a> '
                f'<form method="post" action="back"><button name="key" value="{who}" aria-label="Take back the key of {name}">Take back</button></form></div>')

    def _cutter(self, request, mistake):
        old = dict(request.form) if mistake else {}
        chosen = {v for n, v in request.many if n == "room"} if mistake else {"book"}
        used = {v for n, v in request.many if n == "use"} if mistake else set()
        rooms = "".join(f'<label><input type="checkbox" name="room" value="{r}"{" checked" if r in chosen else ""}>{name}: {may_look}</label>'
                        + (f'<label class="also"><input type="checkbox" name="use" value="{r}"{" checked" if r in used else ""}>may also {may}</label>' if may else "")
                        for r, (name, _, may, may_look) in PLAN.items())
        spans = {**({"minute": "For one minute, to see it end"} if self.practice else {}), **SPANS}
        options = "".join(f'<option value="{s}"{" selected" if s == old.get("span", "sunday") else ""}>{t}</option>' for s, t in spans.items())
        return f"""<form class="paper cutter" method="post" action="cut"><h2>Cut a key</h2><label>For whom<input type="text" name="name" maxlength="14" autocomplete="off" value="{escape(old.get("name", ""))}"></label>
<fieldset class="rooms"><legend>Which rooms</legend>{rooms}</fieldset><label>How long<select name="span">{options}</select></label>
<label>The day, if you chose “until the end of a day”<input type="date" name="day" value="{escape(old.get("day", ""))}"></label><button class="do">Cut this key</button></form>"""

    def _doormat(self, now):
        letters, refused = self.house.kept["letters"], self.house.kept.get("refused", 0)
        if not self.house.kept["porter"] and not letters:
            return ""
        rows = "".join(f'<li><b>{escape(x["name"])}</b>, <small>brought in {pages.moment(x["at"], now)}</small><br><span style="white-space:pre-wrap">{escape(x["text"])}</span>'
                       + (f'<br><a class="b" href="file?{urlencode({"id": x["id"]})}">Fetch the file {escape(x["file"])} ({pages.size(x["size"])})</a>' if x["file"] else "")
                       + f'<form method="post" action="burn"><button name="id" value="{x["id"]}">Throw away</button></form></li>' for x in reversed(letters))
        other = f"<p><small>{refused} letters came without a key that is on the rack. They were thrown away.</small></p>" if refused else ""
        return (f'<section class="paper gap" id="doormat"><h2>On the doormat</h2>{f"<ul class=plain>{rows}</ul>" if rows else "<p>No letters from the porter.</p>"}{other}'
                '<form method="post" action="look"><button>Ask the porter now</button></form></section>')

    def _card(self, request):
        who = request.query.get("key", "")
        key = self.house.guest(who)
        if not key:
            raise Mistake("This key is not on the rack any more.")
        self._must_be_ready()
        text = card.page(self.house, who, key)
        if "save" in request.query:
            return Answer(text, "application/octet-stream", Content_Disposition='attachment; filename="key.html"')
        top = (f'<p class="eyes noprint"><a class="b" href="./">Back to the hall</a><a class="b" href="card?{urlencode({"key": who, "save": 1})}">Save this card as a file</a></p>'
               '<p class="noprint">Print this page, or save it as a file and send it. A chat that is encrypted between you two is good; an open post is not. Still better: send the file, '
               "and say the key on the telephone or on paper.</p>")
        return Answer(self._frame("A key", f'{card.STYLE}{top}<div class="paper">{card.body(self.house, who, key)}</div>', False))

    def _see(self, request):
        who, room = request.query.get("who", ""), request.query.get("room", "")
        key = self.house.guest(who)
        if not key or room not in key["rooms"] or room not in PLAN:
            raise Mistake("This key does not open that room any more.")
        self._must_be_ready()
        name = escape(key["name"])
        return Answer(self._frame(f"As {key['name']}", f'<p class="eyes"><a class="b" href="?{urlencode({"eye": who})}">Back to your own eyes</a></p><h1>Through the eyes of {name}</h1>'
                                  f'<p>This page comes from your house, out through Tor and back in with the key of {name}. You can look and walk around. You cannot change anything while you are somebody else.</p>'
                                  f'<iframe sandbox="" title="What {name} sees" src="eyes/{who}/{room}/"></iframe>'), Content_Security_Policy=RULES + "; frame-src 'self'")

    def _through(self, request, who, room, page):
        rules = RULES.replace("frame-ancestors 'none'", "frame-ancestors 'self'").replace("img-src 'self'", "img-src http: 'self'") + "; sandbox"
        key = self.house.guest(who)
        if not self.ready or not key or room not in PLAN or room not in key["rooms"]:
            return Answer(pages.frame("No door", "<h1>No door</h1><p>This key opens nothing here.</p>"), Content_Security_Policy=rules)
        query = "?" + urlencode(request.query) if request.query else ""
        try:
            status, head, body = self.eyes.page(who, room, page + query)
        except (OSError, TorError):
            return Answer(pages.frame("No door", "<h1>No door opened.</h1><p>Go back and look again in a few seconds.</p>"), Content_Security_Policy=rules)
        kind = head.get("Content-Type", "application/octet-stream")
        if kind.startswith("text/html"):
            for other in key["rooms"]:  # so that the guest's other doors can be walked through as well
                body = body.replace((self.house.address(who, other) or "-").encode(), f"../{other}/".encode())
        more = {"Content_Disposition": head["Content-Disposition"]} if head.get("Content-Disposition") else {}
        return Answer(body, kind, status, Content_Security_Policy=rules, Cross_Origin_Resource_Policy="cross-origin", **more)

    def _porter(self):
        porter, now = self.house.kept["porter"], self.house.clock()
        start = '<p class="eyes"><a class="b" href="./">Back to the hall</a></p><h1>The porter</h1>'
        if not porter:
            known = self.practice_porter() if self.practice else ""
            body = f"""<p class="lead">When your computer at home is off, nobody can come in and nobody can leave you a word. A porter helps: a computer elsewhere, run by somebody else, that takes in letters and
files and keeps them until yours wakes up. Guests seal them on their own device, so he cannot read them.</p><p>A porter may be free, if a friend runs him for you (the program is in the same folder as your house), or ask for a small sum, for example 0.01 XMR for thirty days with the first three days free.
XMR is Monero, a digital cash that shows him no name. His address on the Tor network is all you need.</p><form method="post" action="hire" class="paper"><label>The porter's address<input type="text" name="address" value="{escape(known)}" required></label>
<button class="do">Take him on</button></form>"""
            return Answer(self._frame("The porter", start + body, False))
        state, trouble = self.letterbox.state if self.letterbox else None, self.letterbox.trouble if self.letterbox else "Tor is still starting."
        if not state:
            body = f'<p class="err">{escape(trouble or "The porter has not been asked yet.")}</p>'
        else:
            body = f'<p class="err">{escape(trouble)}</p>' if trouble else ""
            if state["until"] is None:
                body += '<p class="lead">He works for you and asks for nothing.</p>'
            elif state["until"] > now:
                body += f'<p class="lead">He works for you until <b>{pages.moment(state["until"], now)}</b>.</p>'
            else:
                body += ('<p class="err">His time is over. He takes in nothing new, and keeps what he has for thirty days after the end. Pay, and he goes on.</p>')
            if state["address"]:
                pay = f"monero:{state['address']}?tx_amount={state['price']}"
                street = f'<p>In practice, pay from the purse with worthless coins: <a href="{self.practice}purse">open the purse</a>.</p>' if self.practice else ""
                body += f"""<section class="paper"><h2>Give him more time</h2><p>Send Monero to this address with any Monero wallet. {state["price"]} XMR buys thirty days. More buys more, less buys less, and late is not lost.</p>
<code class="copy">{escape(state["address"])}</code>{pages.square(pay, "Square for a Monero wallet")}{street}
<p>{f"On its way: {state['coming']} XMR. It counts as soon as it is in a block." if state["coming"] else ""} {"Paid so far: " + ", ".join(x + " XMR" for x in state["paid"]) + "." if state["paid"] else "Nothing was paid yet."}</p></section>"""
            elif state["trouble"]:
                body += f"<p>{escape(state['trouble'])}</p>"
        body += """<p class="eyes gap"><form method="post" action="look"><input type="hidden" name="to" value="porter"><button>Ask him again now</button></form></p>
<h3>What your guests need</h3><p>The cards of your guests now also hold the file “sealed letter.html”. Guests who have an older card find the file in every room.</p>
<h3>Let him go</h3><p>You then get no letters any more, and time that is paid for is lost.</p><form method="post" action="dismiss"><button>Let the porter go</button></form>"""
        return Answer(self._frame("The porter", start + body, False))

    def practice_porter(self):
        try:
            return json.loads((self.house.home / "practice.json").read_text())["porter"]
        except (OSError, ValueError, KeyError):
            return ""


def hall_door(hall):
    return lambda request, parts: hall.respond(request, parts, home=False)

