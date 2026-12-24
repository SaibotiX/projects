"""The website: pages made on the server, for one home, on this machine only."""

import io
import json
import re
from decimal import Decimal, InvalidOperation
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import segno

from . import rule
from .home import FINAL, Home, Refused
from .keeper import Keeper
from .monero import PICO, MoneroError

STATIC = Path(__file__).parent / "static"
KINDS = {"stitches.js": "text/javascript", "style.css": "text/css"}
MOTIFS = {
    "washer": "Washing machine", "drill": "Drill", "book": "Book", "tent": "Tent", "bike": "Bike",
    "sofa": "Sofa", "coffee": "Coffee machine", "ladder": "Ladder", "game": "Board game",
    "reader": "E-reader", "pot": "Cooking pot", "box": "Something else"}
THREADS = ["#c32b3a", "#1d5fa8", "#2f8a4c", "#dd9a16", "#7b4a9e", "#e06a28", "#1f9a9a", "#c85a93",
           "#6b7a1f", "#8a5a35", "#4659c9", "#8d2747", "#3b6f6d", "#d07c6a", "#56606b"]
MOST_BODY = 20_000


def e(value) -> str:
    return escape(str(value), quote=True)


def euros(cents: float) -> str:
    return f"€{cents / 100:,.2f}"


def percent(part: int) -> str:
    share = 100 * part / rule.WHOLE
    return f"{share:.0f}%" if share in (0, 100) else f"{share:.{1 if share >= 10 else 2}f}%"


def coins(pico: int) -> str:
    return f"{pico / PICO:.5f} coins"


def ago(seconds: float) -> str:
    for size, name in ((365 * 86400, "year"), (30 * 86400, "month"), (7 * 86400, "week"),
                       (86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            count = int(seconds // size)
            return f"{count} {name}{'s' * (count > 1)} ago"
    return "just now"


def times(count: int) -> str:
    return {1: "once", 2: "twice"}.get(count, f"{count} times")


def to_cents(text: str) -> int:
    try:
        cents = Decimal(text.strip().lstrip("€").replace(",", ".")) * 100
        if cents != int(cents) or cents < 0:
            raise ValueError
        return int(cents)
    except (InvalidOperation, ValueError, OverflowError):
        raise Refused("Please write the amount in euros like 12.50.") from None


def whole(text: str, name: str) -> int:
    if not re.fullmatch(r"[0-9]{1,6}", text.strip()):
        raise Refused(f"{name} should be a whole number.")
    return int(text)


def qr(text: str) -> str:
    out = io.BytesIO()
    segno.make(text, error="m").save(out, kind="svg", scale=5, border=2, xmldecl=False,
                                     omitsize=True, light="#fff", dark="#1c2733")
    return out.getvalue().decode()


class Site:
    def __init__(self, home: Home, keeper: Keeper, chain, port: int):
        self.home, self.keeper, self.chain, self.port = home, keeper, chain, port

    @property
    def host(self) -> str:
        return f"127.0.0.1:{self.port}"

    # -- pieces of pages

    def colour(self, who: int) -> str:
        return THREADS[(who - 1) % len(THREADS)]

    def spool(self, who: int, kind: str = "") -> str:
        return f'<span class="spool {kind}" style="background:{self.colour(who)}"></span>'

    def name(self, who: int, me: dict | None = None) -> str:
        person = self.home.person(who)
        if me and who == me["id"]:
            return "you"
        return e(person["name"]) + (" <i>(computer)</i>" if person["computer"] else "")

    def picture(self, thing: dict, size: str = "") -> str:
        owners = sorted(thing["shares"].items(), key=lambda pair: -pair[1])
        bands = [[self.colour(who), part / rule.WHOLE] for who, part in owners]
        told = ", ".join(f"{self.home.person(who)['name']} {percent(part)}" for who, part in owners)
        return (f'<div class="cloth {size}" role="img" data-motif="{e(thing["motif"])}" '
                f'data-bands="{e(json.dumps(bands))}" aria-label="{e(thing["name"])}: {e(told)}"></div>')

    def button(self, action: str, label: str, kind: str = "", **fields) -> str:
        hidden = "".join(f'<input type="hidden" name="{k}" value="{e(v)}">' for k, v in fields.items())
        return (f'<form method="post" action="{action}" class="inline">{hidden}'
                f'<button class="{kind}">{label}</button></form>')

    def page(self, title: str, body: str, me: dict | None = None, error: str = "") -> str:
        links = bar = ""
        if me:
            links = ('<nav><a href="/home">Our things</a><a href="/pay">To pay</a>'
                     '<a href="/me">My card</a><a href="/till">The till</a></nav>')
        if error:
            bar = f'<p class="error" role="alert">{e(error)}</p>'
        if me and self.keeper.busy:
            bar += f'<p class="busy" role="status">Practice time is going by. {e(self.keeper.busy)}</p>'
        if me and self.keeper.trouble:
            bar += ('<p class="error">The till cannot finish its work right now. Nothing is lost, and it '
                    f'tries again by itself. ({e(self.keeper.trouble)})</p>')
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(title)} · Slowly Ours</title><link rel="stylesheet" href="/static/style.css">'
            '<script src="/static/stitches.js" defer></script></head><body>'
            '<header><a class="brand" href="/" aria-label="Slowly Ours, first page">'
            f'<span class="word" data-word="SLOWLY OURS"></span></a>{links}</header>'
            f'<main>{bar}{body}</main>'
            '<footer>Practice version. All coins here are worthless, and people marked "computer" are '
            'played by the program.</footer></body></html>')

    # -- pages

    def front(self, me: dict | None, error: str = "") -> str:
        if me:
            door = '<a class="button big" href="/home">Go to our things</a>'
        elif self.home.get("you"):
            door = self.button("/practice-enter", "Look around the practice flat", "big")
        elif not self.home.people():
            door = ('<form method="post" action="/begin" class="row"><label>Your name '
                    '<input name="name" required maxlength="30"></label>'
                    '<button>Start our home</button></form>')
        else:
            door = "<p>To come in, open the link on your card.</p>"
        options = "".join(f'<option value="{k}">{v}</option>' for k, v in MOTIFS.items())
        return self.page("Things that slowly become ours", f"""
<section class="hero">
  <div class="words">
    <h1>You bought the washing machine. Everybody uses it. Whose is it when you move out?</h1>
    <p class="lead">Let it change hands slowly. Every use costs a little, goes to whoever owns the thing
    now, and buys a small piece of it. Those who use it become its owners.</p>
    <p class="law">You pay exactly what your new piece is worth.</p>
    {door}
  </div>
  <div class="cloth large" id="demo-cloth" role="img" aria-label="The thing, coloured by owner"
    data-motif="washer" data-bands='[["#c32b3a",1]]'></div>
</section>
<section class="try" aria-labelledby="try">
  <h2 id="try">Try it with something you own</h2>
  <form id="sim" class="fields">
    <label>Thing <select name="motif">{options}</select></label>
    <label>You paid <span class="unit">€<input name="price" type="number" min="5" max="50000" step="any" value="420"></span></label>
    <label>One use costs <span class="unit">€<input name="fee" type="number" min="0.05" max="1000" step="any" value="1"></span></label>
    <label>You use it <span class="unit"><input name="mine" type="number" min="0" max="50" step="any" value="2"> a week</span></label>
    <label>Others in the home <input name="mates" type="number" min="1" max="6" value="2"></label>
    <label>Each of them uses it <span class="unit"><input name="theirs" type="number" min="0" max="50" step="any" value="2.5"> a week</span></label>
    <label class="wide">Time: <output id="when"></output><input name="weeks" type="range" min="0" max="208" value="52"></label>
  </form>
  <p id="told" class="told" aria-live="polite"></p>
  <p class="small">Example prices. Reckoned with a loss in value of 15 percent a year. Nothing you type
  leaves this page.</p>
</section>
<section class="three">
  <div><h3>Nobody collects money first</h3><p>One person buys the thing. The others buy in while they use
  it, a euro at a time.</p></div>
  <div><h3>Moving out settles nothing</h3><p>Your piece stays yours in the next town. It goes on
  earning until those who use the thing have bought it.</p></div>
  <div><h3>A repair buys a piece too</h3><p>Whoever pays for the new part owns what the part added.</p></div>
</section>
<section class="why"><h2>How the money moves</h2>
<p>With Monero, digital coins you send from a phone. One payment is split among all owners at once, in any
country, without a shared bank account or somebody who has to be treasurer. Most digital coins would show
your flatmates everything in your purse, because they know whose payment it is. Monero shows them
nothing. You need no coins to try the practice flat.</p></section>""", me, error)

    def home_page(self, me: dict, error: str = "") -> str:
        home = self.home
        bill = home.open_bill(me["id"])
        due = sum(line["due"] for line in home.tab(me["id"])) + (bill["due"] if bill else 0)
        cards = ""
        for thing in home.things():
            if thing["closed"]:
                continue
            mine = thing["shares"].get(me["id"], 0)
            asked = home.one("SELECT 1 FROM motion WHERE thing=? AND state='open'", thing["id"])
            cards += (
                f'<a class="card" href="/thing/{thing["id"]}">{self.picture(thing)}'
                f'<h2>{e(thing["name"])}</h2><p>{e(thing["place"])}</p>'
                f'<p>{self.spool(me["id"])}{percent(mine)} is yours</p>'
                f'{"<p class=ask>A question is waiting</p>" if asked else ""}</a>')
        earned = home.one("SELECT coalesce(sum(amount),0) n FROM credit WHERE person=? AND thing "
                          "IS NOT NULL", me["id"])["n"]
        weeks = float(home.get("ahead", "0")) / (7 * 86400)
        gone = f" So far {weeks:.0f} {'week has' if weeks == 1 else 'weeks have'} gone by." if weeks else ""
        practice = ""
        if home.get("you"):
            practice = (
                '<section class="practice"><h2>Practice</h2><p>Let the computer flatmates live here for a '
                'while. They use the things and pay for it on a private chain, which takes up to a '
                f'minute.{gone}</p>' + self.button("/weeks", "A week goes by", weeks=1)
                + self.button("/weeks", "Three months go by", weeks=13) + "</section>")
        pay = f'<a class="button" href="/pay">Pay {euros(home.cents(due))}</a>' if due else ""
        return self.page("Our things", f"""
<div class="top"><h1>Our things</h1><a class="button quiet" href="/new">Bring a thing</a></div>
<p class="sums"><span>You have to pay <b>{euros(home.cents(due))}</b></span>
<span>Your pieces have earned you <b>{euros(home.cents(earned))}</b></span>{pay}</p>
<div class="shelf">{cards or "<p>Nothing here yet. Bring the first thing.</p>"}</div>
{practice}""", me, error)

    def sentence(self, entry: dict, me: dict) -> str:
        data, who = entry["data"], self.name(entry["person"], me)
        who = who[0].upper() + who[1:]
        if entry["kind"] == "add":
            return f'{who} brought it, worth {euros(data["cents"])}.'
        if entry["kind"] == "buy":
            return (f'{who} used it {times(data["uses"])}, paid {euros(self.home.cents(data["paid"]))} '
                    f'and got a piece of {percent(data["gained"])}.')
        if entry["kind"] == "repair":
            return f'{who} paid {euros(data["cents"])} for a repair: {e(data["words"])}'
        sold = f'Sold for {euros(data["cents"])}' if data["cents"] else "Gone, without any money"
        return f'{sold}. {e(data["words"])}'

    def thing_page(self, me: dict, thing: dict, error: str = "") -> str:
        home, now, number = self.home, self.home.now(), thing["id"]
        mine = thing["shares"].get(me["id"], 0)
        due = rule.due(thing["shares"], me["id"], home.coins(thing["cents"]), 1, thing["parts"])
        unpaid = home.one("SELECT count(*) n FROM used WHERE thing=? AND person=? AND settled=0",
                          number, me["id"])["n"]
        free = home.one("SELECT count(*) n FROM used WHERE thing=? AND person=? AND settled=0 "
                        "AND bill IS NULL", number, me["id"])["n"]
        if thing["closed"]:
            act = '<p class="law">This thing is no longer here. Its story stays.</p>'
        else:
            if mine == rule.WHOLE:
                told = "It is all yours, so a use costs you nothing."
            else:
                piece = (rule.WHOLE - mine) // thing["parts"]
                less = f" You own {percent(mine)}, so you pay that much less." if mine else ""
                told = (f"A use costs you {euros(home.cents(due))} and buys you {percent(piece)} "
                        f"of it.{less}")
            act = self.button("/use", "I used it", "big", thing=number) + f"<p>{told}</p>"
            if unpaid:
                act += (f'<p class="tab">You used it {times(unpaid)} and have not paid yet. '
                        '<a href="/pay">Pay now</a> or whenever you like.</p>')
            if free:
                act += self.button("/undo", "Take back one use", "quiet", thing=number)
        rows = ""
        for who, part in sorted(thing["shares"].items(), key=lambda pair: -pair[1]):
            earned = home.one("SELECT coalesce(sum(amount),0) n FROM credit WHERE person=? AND thing=?",
                              who, number)["n"]
            away = home.person(who)["away"]
            rows += (f'<tr><td>{self.spool(who)}{self.name(who, me)}'
                     f'{f"<small> now in {e(away)}</small>" if away else ""}</td>'
                     f'<td>{percent(part)}</td><td>{euros(thing["cents"] * part / rule.WHOLE)}</td>'
                     f'<td>{euros(home.cents(earned))}</td></tr>')
        asks = "".join(self.question(motion, me, mine) for motion in home.all(
            "SELECT * FROM motion WHERE thing=? AND state='open'", number))
        notes = "".join(
            f'<li><p>{e(note["words"])}</p><small>{self.name(note["person"], me)}, '
            f'{ago(now - note["at"])}</small></li>'
            for note in home.all("SELECT * FROM note WHERE thing=? ORDER BY id DESC", number))
        story = "".join(f'<li>{self.sentence(entry, me)} <small>{ago(now - entry["at"])}</small></li>'
                        for entry in reversed(thing["history"][-40:]))
        change = "" if thing["closed"] else f"""
<details><summary>I paid for a repair</summary><form method="post" action="/repair" class="fields">
<input type="hidden" name="thing" value="{number}">
<label>What was done <input name="words" required maxlength="200"></label>
<label>It cost <span class="unit">€<input name="euros" inputmode="decimal" required></span></label>
<p class="small wide">The thing is then worth that much more, and that much more of it is yours.</p>
<button>Ask the other owners</button></form></details>
<details><summary>It was sold, or it broke</summary><form method="post" action="/close" class="fields">
<input type="hidden" name="thing" value="{number}">
<label>What happened <input name="words" maxlength="200"></label>
<label>You got for it <span class="unit">€<input name="euros" inputmode="decimal" value="0"></span></label>
<p class="small wide">If you got money, you pay the others their part. Uses not yet paid are dropped.</p>
<button>Ask the other owners</button></form></details>
<p><a href="/sticker/{number}">Print a label for the thing</a></p>"""
        return self.page(thing["name"], f"""
<div class="thing"><div>{self.picture(thing, "large")}</div>
<div><h1>{e(thing["name"])}</h1><p>{e(thing["place"])}. Worth {euros(thing["cents"])} today.
{f'Used {times(thing["uses"])} since it is here.' if thing["uses"] else "Not used yet."}</p>{act}</div></div>{asks}
<section><h2>Whose it is</h2><table><thead><tr><th>Owner</th><th>Piece</th><th>Worth</th>
<th>Got so far</th></tr></thead><tbody>{rows}</tbody></table></section>
<div class="two"><section><h2>Notes on the thing</h2><form method="post" action="/note" class="row">
<input type="hidden" name="thing" value="{number}"><label>For whoever comes next
<input name="words" required maxlength="400"></label><button class="quiet">Leave note</button></form>
<ul class="notes">{notes}</ul></section>
<section><h2>Its story</h2><ul>{story}</ul>{change}</section></div>""", me, error)

    def question(self, motion: dict, me: dict, mine: int) -> str:
        who, words = self.name(motion["person"], me), e(motion["words"])
        who = who[0].upper() + who[1:]
        if motion["kind"] == "repair":
            what = f'{who} paid {euros(motion["cents"])} for a repair: {words}'
        elif motion["cents"]:
            what = f'{who} sold it for {euros(motion["cents"])}. {words}'
        else:
            what = f'{who} got rid of it without any money. {words}'
        said = self.home.one("SELECT 1 FROM agreed WHERE motion=? AND person=?", motion["id"], me["id"])
        do = "<p>Waiting until more than half of the other pieces agree.</p>"
        if motion["person"] == me["id"]:
            do += self.button("/drop", "Take it back", "quiet", motion=motion["id"], thing=motion["thing"])
        elif mine and not said:
            do = self.button("/agree", "I agree", motion=motion["id"], thing=motion["thing"])
        return f'<section class="question"><h2>Do the owners agree?</h2><p>{what}</p>{do}</section>'

    def pay_page(self, me: dict, error: str = "") -> str:
        home, bill = self.home, self.home.open_bill(me["id"])
        content = json.loads(bill["lines"]) if bill else {"uses": home.tab(me["id"])}
        due = bill["due"] if bill else sum(line["due"] for line in content["uses"])
        if "sale" in content:
            rows = "<tr><td>What the other owners get from the sale</td><td></td></tr>"
        else:
            rows = "".join(f'<tr><td>{e(line["name"])}, used {times(len(line["uses"]))}</td>'
                           f'<td>{euros(home.cents(line["due"]))}</td></tr>' for line in content["uses"])
        body = (f'<table>{rows}<tr class="sum"><td>Together</td><td>{euros(home.cents(due))}</td></tr>'
                '</table>')
        if bill and bill["seen"] >= due:
            body += (f'<p class="law">Your payment has arrived. It counts once it is final: '
                     f'{bill["depth"]} of {FINAL} blocks.</p>'
                     f'<progress max="{FINAL}" value="{bill["depth"]}"></progress>'
                     '<p>With real coins this takes about twenty minutes, here some seconds. '
                     'You need not wait.</p>')
        elif bill:
            body += (self.button("/pay-practice", f"Pay {coins(due - bill['seen'])} from my practice purse", "big")
                     + '<details><summary>The address a wallet would pay to</summary>'
                     '<p class="error">Never send real coins here. This is a practice address.</p>'
                     f'<p class="code">{e(bill["address"])}</p></details>'
                     + ("" if bill["seen"] else self.button("/cancel", "Not now", "quiet")))
        elif due:
            body += ('<p>All of it goes to the owners, and you get pieces worth the same.</p>'
                     + self.button("/bill", "Go on to pay", "big"))
        else:
            body = ('<p>There is nothing to pay. Uses collect here until you want to settle them, all in '
                    'one go.</p>')
        old = "".join(f'<li>{euros(home.cents(b["due"]))} <small>{ago(home.now() - b["at"])}</small></li>'
                      for b in home.all("SELECT * FROM bill WHERE person=? AND state='paid' "
                                        "ORDER BY id DESC LIMIT 12", me["id"]))
        old = f"<section><h2>Paid before</h2><ul>{old}</ul></section>" if old else ""
        return self.page("To pay", f'<h1>To pay</h1><section class="narrow">{body}</section>{old}', me, error)

    def me_page(self, me: dict, error: str = "", invited: dict | None = None) -> str:
        home = self.home
        got = "".join(
            f'<li>{euros(home.cents(row["n"]))} <small>{ago(home.now() - row["at"])}</small></li>'
            for row in home.all(
                "SELECT p.at, sum(c.amount) n FROM credit c JOIN payout p ON p.id=c.payout WHERE "
                "c.person=? AND p.sent=1 GROUP BY p.id ORDER BY p.id DESC LIMIT 12", me["id"]))
        got = f"<h3>Sent to you, less a small network fee</h3><ul>{got}</ul>" if got else ""
        people = "".join(
            f'<li>{self.spool(p["id"])}{self.name(p["id"], me)}'
            f'{f"<small> now in {e(p["away"])}</small>" if p["away"] else ""}</li>' for p in home.people())
        new = ""
        if invited:
            new = (f'<div class="question"><h3>Give this link to {e(invited["name"])}</h3>'
                   f'<p class="code">http://{self.host}/enter/{invited["token"]}</p>'
                   '<p>It is the key to that card and is shown only now. To try it here, open it in a '
                   'private window.</p></div>')
        away = (self.button("/away", "I am back", place="") if me["away"] else
                '<form method="post" action="/away" class="row"><label>I live now in '
                '<input name="place" required maxlength="40"></label>'
                '<button class="quiet">I have moved out</button></form>'
                '<p class="small">Your pieces stay yours and go on earning.</p>')
        return self.page("My card", f"""
<h1>{self.spool(me["id"])}{e(me["name"])}</h1>
<div class="two"><section><h2>Money from my pieces</h2>
<p>{euros(home.cents(home.waiting().get(me["id"], 0)))} waits in the till. It is sent on by itself once
the network fee is less than a tenth of it.</p>{got}
<form method="post" action="/address"><label>Send it to this Monero address
<textarea name="address" rows="4" spellcheck="false">{e(me["address"] or "")}</textarea></label>
<button class="quiet">Save address</button></form>
<h3>Practice purse</h3><p>{self.chain.money(me["pocket"]) / PICO:.4f} coins, worth nothing.</p>
{self.button("/more", "More practice coins", "quiet")}</section>
<section><h2>Who belongs to this home</h2><ul>{people}</ul>{new}
<form method="post" action="/invite" class="row"><label>Somebody new
<input name="name" required maxlength="30"></label><button class="quiet">Make a card</button></form>
<h2>Moving out</h2>{away}
<details><summary>Open my card on another device</summary>
<div class="qr">{qr(f"http://{self.host}/enter/{me['token']}")}</div>
<p>Whoever has this code can act as you here. In this practice version it opens only on this
computer.</p></details></section></div>""", me, error)

    def till_page(self, me: dict, error: str = "") -> str:
        books, till = self.home.balance(), self.chain.till
        held = till.call("get_balance", account_index=0)["balance"]
        key = till.call("query_key", key_type="view_key")["key"]
        address = till.call("get_address", account_index=0)["address"]
        rate = int(self.home.get("cents_per_coin", "30000"))
        return self.page("The till", f"""
<h1>The till is made of glass</h1>
<p class="lead">Money only passes through. It never keeps any for itself.</p>
<section class="narrow"><table>
<tr><td>Received from uses and sales</td><td>{coins(books["received"])}</td></tr>
<tr><td>Sent on to owners, network fees included</td><td>{coins(books["passed_on"])}</td></tr>
<tr><td>Waiting for its owner</td><td>{coins(books["waiting"])}</td></tr>
<tr class="sum"><td>In the wallet, counted just now</td><td>{coins(held)}</td></tr></table>
<p>The last two lines are the same, except while a payment is on its way.</p></section>
<section><h2>Look for yourself</h2><p>With these two lines any Monero wallet program shows everything
that ever came into the till, without asking this website. They cannot spend any of it, and they do not
show from which purse it came. Change that the till pays back to itself shows up there too.</p>
<h3>Address</h3><p class="code">{e(address)}</p><h3>View key</h3><p class="code">{e(key)}</p></section>
<section><h2>Euros and coins</h2><p>Prices are in euros and are paid in coins. The home sets by hand what
a coin is worth. {euros(30000)} is an example to begin with.</p>
<form method="post" action="/rate" class="row"><label>One coin is worth <span class="unit">€<input
name="euros" inputmode="decimal" value="{rate / 100:.2f}" required></span></label>
<button class="quiet">Set</button></form></section>""", me, error)

    def new_page(self, me: dict, error: str = "", form: dict | None = None) -> str:
        form = form or {}

        def kept(field, otherwise=""):
            return e(form.get(field, otherwise))

        options = "".join(
            f'<option value="{k}"{" selected" if form.get("motif") == k else ""}>{v}</option>'
            for k, v in MOTIFS.items())
        shares = "".join(
            f'<label>{self.name(p["id"], me)} <span class="unit"><input name="share{p["id"]}" '
            f'type="number" min="0" max="100" '
            f'value="{kept(f"share{p["id"]}", 100 if p["id"] == me["id"] else 0)}"> %</span></label>'
            for p in self.home.people())
        return self.page("Bring a thing", f"""<h1>Bring a thing</h1>
<form method="post" action="/add" class="fields newthing">
<div class="cloth" id="new-cloth" role="img" aria-label="Picture of the thing"
 data-motif="{kept("motif", "washer")}" data-bands='[["{self.colour(me["id"])}",1]]'></div>
<label>Picture <select name="motif" id="new-motif">{options}</select></label>
<label>Name <input name="name" required maxlength="40" value="{kept("name")}"></label>
<label>Where it stands <input name="place" maxlength="60" value="{kept("place")}"></label>
<label>It is worth today <span class="unit">€<input name="euros" inputmode="decimal" required
 value="{kept("euros")}"></span></label>
<label>One use should cost <span class="unit">€<input name="fee" inputmode="decimal" required
 value="{kept("fee")}"></span></label>
<label>It loses each year <span class="unit"><input name="loss" type="number" min="0" max="90"
 value="{kept("loss", 15)}"> % of its value</span></label>
<details class="wide"><summary>It already belongs to several of us</summary>
<div class="fields">{shares}</div></details>
<p class="small wide">The price of a use sinks together with the value. Think of what borrowing it from a
shop would cost, and take less.</p><button>Put it in our home</button></form>""", me, error)

    def sticker(self, me: dict, thing: dict) -> str:
        return self.page("Label", f"""<div class="sticker">{self.picture(thing)}
<div><h1>{e(thing["name"])}</h1><p>is slowly becoming ours.<br>Used it? Scan and press once.</p></div>
<div class="qr">{qr(f"http://{self.host}/thing/{thing['id']}")}</div></div>
<p class="noprint">Print this page, cut it out and stick it on the thing. In this practice version the
code opens only on this computer.</p>""", me)

    # -- what the buttons do; each returns where to go next

    def act(self, path: str, me: dict | None, form: dict) -> str:
        home, chain = self.home, self.chain
        if path == "/begin" and not home.people():
            return "/enter/" + self.welcome(form.get("name", ""))["token"]
        if not me:
            raise Refused("Please open the link on your card first.")
        who = me["id"]
        thing = int(form["thing"]) if re.fullmatch("[0-9]{1,9}", form.get("thing", "")) else 0
        motion = int(form["motion"]) if re.fullmatch("[0-9]{1,9}", form.get("motion", "")) else 0
        if path == "/use":
            home.use(thing, who)
        elif path == "/undo":
            home.undo(thing, who)
        elif path == "/note":
            if not home.thing(thing):
                raise Refused("This thing is not here.")
            home.write_note(thing, who, form.get("words", ""))
        elif path in ("/repair", "/close"):
            home.propose(thing, who, path[1:], to_cents(form.get("euros", "")), form.get("words", ""))
        elif path == "/agree":
            home.agree(motion, who)
        elif path == "/drop":
            home.drop(motion, who)
        elif path == "/bill":
            home.make_bill(who)
            return "/pay"
        elif path == "/cancel":
            home.cancel_bill(who)
            return "/pay"
        elif path == "/pay-practice":
            bill = home.open_bill(who)
            if bill and bill["seen"] < bill["due"]:
                self.pay(me, bill["address"], bill["due"] - bill["seen"])
                self.keeper.look()
                self.keeper.wake.set()
            return "/pay"
        elif path == "/weeks" and home.get("you"):
            if self.keeper.busy or self.keeper.weeks:
                raise Refused("Time is already going by. Wait until the line at the top is gone.")
            self.keeper.busy = "The flatmates use the things ..."
            self.keeper.weeks = 13 if form.get("weeks") == "13" else 1
            self.keeper.wake.set()
            return "/home"
        elif path == "/add":
            cents, fee = to_cents(form.get("euros", "")), to_cents(form.get("fee", ""))
            if not fee:
                raise Refused("One use has to cost something, or no piece can move.")
            shares = {p["id"]: whole(form.get(f"share{p['id']}") or "0", "Each piece") * rule.WHOLE // 100
                      for p in home.people()}
            made = home.add_thing(
                who, form.get("name", ""), form["motif"] if form.get("motif") in MOTIFS else "box",
                form.get("place", "").strip() or "Somewhere here", cents, round(cents / fee),
                whole(form.get("loss", ""), "The loss per year"),
                {p: share for p, share in shares.items() if share} or None)
            return f"/thing/{made}"
        elif path == "/address":
            address = form.get("address", "").strip()
            if not address or not chain.till.call("validate_address", address=address)["valid"]:
                raise Refused("This is not a Monero address. Copy it from your wallet, under Receive.")
            home.set_address(who, address)
            return "/me"
        elif path == "/away":
            home.set_away(who, " ".join(form.get("place", "").split())[:40] or None)
            return "/me"
        elif path == "/more":
            chain.fill([me["pocket"]])
            return "/me"
        elif path == "/rate":
            cents = to_cents(form.get("euros", ""))
            if not 100 <= cents <= 100_000_000:
                raise Refused("A coin should be worth between 1 and 1,000,000 euros.")
            home.set("cents_per_coin", cents)
            return "/till"
        else:
            raise Refused("There is no such button.")
        return f"/thing/{thing}"

    def welcome(self, name: str) -> dict:
        person = self.home.add_person(name)
        pocket = self.chain.open_pocket()
        with self.home.lock, self.home.db:
            self.home.db.execute("UPDATE person SET pocket=?, address=? WHERE id=?",
                                 (pocket, self.chain.address(pocket), person["id"]))
        self.chain.fill([pocket])
        return person

    def pay(self, me: dict, address: str, amount: int) -> None:
        for again in (True, False):
            try:
                return self.chain.pay(me["pocket"], address, amount)
            except MoneroError as error:
                if not again:
                    raise Refused("Your practice purse cannot pay this right now. Get more practice coins "
                                  "on your card and try again.") from error
                self.chain.mine(10)


def serve(site: Site) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version, sys_version = "slowlyours", ""

        def log_message(self, *_):
            pass

        def answer(self, body: str | bytes, kind="text/html", status=200, **headers):
            body = body.encode() if isinstance(body, str) else body
            self.send_response(status)
            for name, value in {
                    "Content-Type": kind + "; charset=utf-8", "Content-Length": str(len(body)),
                    "Cache-Control": "no-store", "Referrer-Policy": "same-origin",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                    "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}.items():
                self.send_header(name, value)
            for name, value in headers.items():
                self.send_header(name.replace("_", "-"), value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def go(self, where: str, **headers):
            self.answer("", status=303, Location=where, **headers)

        def enter(self, token: str):
            self.go("/home", Set_Cookie=f"slowly={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000")

        def me(self) -> dict | None:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("slowly")
            return site.home.by_token(cookie.value) if cookie else None

        def right_host(self) -> bool:
            # Another website must not reach this one under a name of its own.
            if self.headers.get("Host") in (site.host, f"localhost:{site.port}"):
                return True
            self.close_connection = True
            self.answer("Wrong address.", "text/plain", 421)
            return False

        def show(self, path: str, me: dict | None, error="", form=None, status=200):
            number = re.fullmatch("/(thing|sticker)/([0-9]{1,9})", path)
            if path == "/" or not me:
                note = error or ("" if path == "/" else "Please open the link on your card, or start here.")
                return self.answer(site.front(me, note), status=status)
            pages = {"/home": site.home_page, "/pay": site.pay_page, "/me": site.me_page,
                     "/till": site.till_page}
            if path in pages:
                return self.answer(pages[path](me, error), status=status)
            if path == "/new":
                return self.answer(site.new_page(me, error, form), status=status)
            thing = site.home.thing(int(number[2])) if number else None
            if not thing:
                return self.answer(site.home_page(
                    me, error or "That page does not exist. Here are our things."), status=404)
            if number[1] == "sticker":
                return self.answer(site.sticker(me, thing))
            self.answer(site.thing_page(me, thing, error), status=status)

        def do_GET(self):
            if not self.right_host():
                return
            path = urlsplit(self.path).path
            if path.startswith("/static/") and path[8:] in KINDS:
                return self.answer((STATIC / path[8:]).read_bytes(), KINDS[path[8:]])
            if path.startswith("/enter/") and site.home.by_token(path[7:]):
                return self.enter(path[7:])
            me = self.me()
            if path == "/pulse":
                state = f"{site.home.db.total_changes}/{site.keeper.busy}/{site.keeper.trouble}"
                return self.answer(state if me else "", "text/plain")
            try:
                self.show(path, me)
            except MoneroError as error:
                self.answer(site.page("One moment", "<h1>One moment</h1><p>The wallet does not answer. "
                                      f"Reload the page in a few seconds.</p><p class=small>{e(error)}</p>"),
                            status=503)

        do_HEAD = do_GET

        def do_POST(self):
            if not self.right_host():
                return
            size, origin = self.headers.get("Content-Length", ""), self.headers.get("Origin")
            if not size.isdigit() or int(size) > MOST_BODY or (
                    origin and origin != "http://" + self.headers["Host"]):
                self.close_connection = True
                return self.answer("Not accepted.", "text/plain", 400)
            text = self.rfile.read(int(size)).decode("utf-8", "replace")
            form = {k: v[0] for k, v in parse_qs(text, keep_blank_values=True).items()}
            path, me = urlsplit(self.path).path, self.me()
            back = {"/bill": "/pay", "/cancel": "/pay", "/pay-practice": "/pay", "/weeks": "/home",
                    "/add": "/new", "/address": "/me", "/away": "/me", "/more": "/me", "/invite": "/me",
                    "/rate": "/till", "/begin": "/"}.get(path, f"/thing/{form.get('thing', '')}")
            try:
                if path == "/practice-enter" and site.home.get("you"):
                    return self.enter(site.home.person(int(site.home.get("you")))["token"])
                if path == "/invite" and me:
                    return self.answer(site.me_page(me, invited=site.welcome(form.get("name", ""))))
                self.go(site.act(path, me, form))
            except Refused as error:
                self.show(back, me, str(error), form, 400)
            except MoneroError as error:
                self.show(back, me, f"The wallet did not answer. Look whether it was done before you try "
                          f"again. ({error})", form, 503)

    ThreadingHTTPServer.daemon_threads = True
    return ThreadingHTTPServer(("127.0.0.1", site.port), Handler)
