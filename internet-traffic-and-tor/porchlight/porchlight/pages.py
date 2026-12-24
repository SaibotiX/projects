"""The pages of a porch as HTML. No script anywhere; what must change later is sent later."""

import base64
import datetime
import io
import re
import sys
import time
from html import escape
from pathlib import Path

from . import coins, keys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "vendor"))
import segno  # noqa: E402

LOOKING = "looking"
NOTE_LENGTH, NAME_LENGTH, LETTER_LENGTH = 500, 24, 4000

# state: (headline, explanation, lantern, glow, window above the door, gap in the door)
_OFF, _ON, _NIGHT, _SHUT = "#59607f", "#ffd061", "#20253f", "#14182b"
_SHINE = "0 0 34px 16px #ffd06199"
STATES = {
    "lit": ("The light is on",
            "The site answers. If your browser still shows an error, close that tab and open the address afresh.",
            _ON, _SHINE, _ON, _ON),
    "shut": ("Someone is in, but the shop is shut",
             "The owner’s machine is running and holds the key, yet its website does not answer. Usually that is a"
             " crash the owner has not noticed. A restart mends it.",
             _OFF, "none", _ON, _SHUT),
    "left": ("They were here a moment ago",
             "The site announced itself in the last few hours, but now nobody comes to the door. A restart, a power"
             " cut or a bad connection looks like this.",
             "#a88a4a", "none", _NIGHT, _SHUT),
    "dark": ("The house is dark",
             "Tor’s directory holds no announcement for this address, so its owner has been away for some hours at"
             " least, or never moved in. The fault is not in your browser. Nobody else can take the house: this"
             " address only answers to the one key it was made from.",
             _OFF, "none", _NIGHT, _SHUT),
    "locked": ("This door opens only for invited guests",
               "The owner is in, but gave keys to certain people. If you have one, Tor Browser asks for it when you"
               " open the address.",
               "#8fb4ff", "0 0 24px 8px #8fb4ff66", "#8fb4ff", _SHUT),
    "unsure": ("Fog. The house cannot be seen just now",
               "This porch has trouble with its own way into Tor, so it says nothing about the site. It looks again"
               " by itself.",
               _OFF, "none", _NIGHT, _SHUT),
    LOOKING: ("Looking through the window …",
              "Finding a house in Tor can take a minute. Stay here: the page changes by itself.",
              _OFF, "none", _NIGHT, _SHUT),
}


def page(title, body, css="porch"):
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{escape(title)}</title>'
            f'<link rel="stylesheet" href="/{css}.css">{body}')


def top():
    return ('<header class="top"><a href="/"><b>Porchlight</b></a><nav><a href="/help">How this works</a>'
            "</nav></header>")


def wrong(text):
    return f'<p class="wrong" role="alert">{escape(text)}</p>' if text else ""


def when(moment):
    then = datetime.datetime.fromtimestamp(moment, datetime.UTC)
    today = datetime.datetime.now(datetime.UTC).date()
    day = {0: "today", 1: "yesterday"}.get((today - then.date()).days, f"{then:%-d %B}")
    return f"{day} {then:%H:%M}"


def ago(moment):
    hours = (time.time() - moment) / 3600
    if hours < 1:
        return "less than an hour ago"
    if hours < 48:
        return f"{int(hours)} hour{'s' if int(hours) > 1 else ''} ago"
    return f"{int(hours // 24)} days ago"


def plaque(onion, tag="p"):
    groups = " ".join(onion[at:at + 8] for at in range(0, 56, 8))
    return f'<{tag} class="enamel"><b>{onion[:4]}…{onion[-8:-4]}</b><span>{groups} .onion</span></{tag}>'


def house(onion, days, coins_there):
    """The front of the house. Its look follows from the address, its windows are the last 14 days."""
    seed = keys.public_of(onion)
    today = datetime.datetime.now(datetime.UTC).date()
    windows = ""
    for back, lit in zip(range(len(days) - 1, -1, -1), days):
        day = f"{today - datetime.timedelta(days=back):%-d %B}"
        kind, said = {None: ("none", "nobody looked"), 0: ("off", "dark"), 1: ("on", "lit")}[lit]
        windows += f'<li class="{kind}" title="{day}: {said}"></li>'
    lit, dark = days.count(1), days.count(0)
    return (f'<div class="house wall{seed[0] % 7} door{seed[1] % 7}"><div class="roof roof{seed[2] % 3}"></div>'
            f'<div class="front"><ol class="days" role="img" aria-label="Last 14 days: light seen on {lit},'
            f' dark on {dark}, nobody looked on {days.count(None)}">{windows}</ol>'
            '<div class="ground"><i class="lantern"></i><i class="leaf"></i><i class="balance"></i></div></div>'
            f'<div class="step"></div><div class="mat{" full" if coins_there else ""}"></div></div>')


def state_css(state):
    _, _, bulb, glow, fan, gap = STATES[state]
    return (f"<style>.say{{display:none!important}}.say-{state}{{display:block!important}}"
            f":root{{--bulb:{bulb};--glow:{glow};--fan:{fan};--gap:{gap}}}</style>")


def count_css(people):
    said = "You are alone here" if people <= 1 else f"{people} people are here now"
    return f'<style>.here::after{{content:"{said}"}}</style>'


def hide_css(note):
    return f"<style>#n{note}{{display:none}}</style>"


def _says(onion):
    parts = ""
    for state, (title, text, *_) in STATES.items():
        link = (f'<p><a href="http://{onion}.onion/" rel="noreferrer">Go in: open the site</a></p>'
                if state in ("lit", "locked") else "")
        parts += f'<div class="say say-{state}"><h1>{title}</h1><p>{text}</p>{link}</div>'
    return parts


def coins_line(purses):
    count, units, unsure = purses
    if not count:
        return ""
    many = "one envelope" if count == 1 else f"{count} envelopes"
    text = (f"<p><b>{coins.amount(units)} XMR in {many} lie under the mat for the owner.</b> Whoever left them can take"
            " them back until the owner has them.")
    if unsure:
        text += (f" For {'it' if count == 1 else f'{unsure} of them'} the porch saw the coins arrive, but cannot tell"
                 " whether they are still there or meant honestly.")
    return text + "</p>"


def porch(house_row, days, purses, letters, word):
    onion = house_row["onion"]
    lit = f"Light last seen {ago(house_row['lit'])}." if house_row["lit"] else "This porch has not seen its light yet."
    spoken = ""
    if word:
        spoken = (f'<section class="word"><b>The owner says</b><blockquote>{_linked(word["text"])}</blockquote>'
                  f'<p class="hint">{when(word["time"] / 1000)} UTC. Signed with the key of this very address, so it'
                  " is from whoever holds the site.</p><details class=\"hint\"><summary>Check it yourself</summary>"
                  "<p>An Ed25519 signature over these bytes; the public key is the first 32 bytes of the"
                  f" address.</p><pre>{escape(keys.statement(onion, 'word', word['time'], word['text']).decode())}</pre>"
                  f'<pre>{word["signature"].hex()}</pre></details></section>')
    waiting = "No letters are waiting inside." if not letters else (
        "One sealed letter is waiting for the owner." if letters == 1
        else f"{letters} sealed letters are waiting for the owner.")
    return page(f"{onion[:4]}…{onion[-8:-4]} · Porchlight", top() + f"""<main class="porch"><div class="side">
{plaque(onion)}{house(onion, days, purses[0])}
<p class="key">Each window is one of the last 14 days: yellow was lit, blue was dark, a curtain means nobody
looked. {lit}</p></div><div class="side"><section aria-live="polite">{_says(onion)}</section>{spoken}
<section class="stack">{coins_line(purses)}<p>{waiting}</p>
<p class="row"><a class="go" href="/porch/{onion}/letter">Leave the owner a letter or coins</a>
<a class="go plain" href="/porch/{onion}/owner">This is my site</a></p></section>
<section class="talk"><h2>On the porch <span class="here"></span></h2>""") + (
        '<p>The owner has closed this porch, so nobody can write here. Letters still reach them.</p>'
        if house_row["closed"] else
        f'<iframe src="/porch/{onion}/say" title="Write to the others who are waiting"></iframe>') + (
        '<p class="hint">Notes vanish after 14 days. Newest first, times in UTC.</p><ol class="notes">')


def note(row):
    name = escape(row["name"]) or "Someone"
    return (f'<li id="n{row["id"]}"><p>{escape(row["text"])}</p><small>{name}, {when(row["time"])}</small></li>')


def _linked(text):
    """An owner's words with onion addresses to click. Nobody else can write an address here."""
    return re.sub(r"(?:http://)?((?:[a-z0-9-]+\.)*[a-z2-7]{56}\.onion)\b", r'<a href="http://\1/">\g<0></a>', escape(text))


def owner_note(row):
    return (f'<li class="owner"><small>The owner, proven by the key of this address, {when(row["time"] / 1000)}'
            f'</small><p>{_linked(row["text"])}</p></li>')


def event(text):
    return f'<li class="event">{escape(text)} <small>{when(time.time())}</small></li>'


def say_form(onion, text="", name="", error="", done=False):
    said = '<p class="hint" role="status">Said. The others see it now.</p>' if done else (
        '<p class="hint">No links or addresses: only the owner may post those, because false ones are how people'
        " get robbed.</p>")
    return page("Write on the porch", f"""<body class="frame"><form method="post" action="/porch/{onion}/say">
{wrong(error)}<label for="t">Say something to the others at this door</label>
<textarea id="t" name="text" rows="2" maxlength="{NOTE_LENGTH}" required>{escape(text)}</textarea>
<div class="pair"><div><input aria-label="A name, if you like" placeholder="A name, if you like" name="name"
maxlength="{NAME_LENGTH}" value="{escape(name)}" autocomplete="off"></div><button>Say it</button></div>
{said if not error else ""}</form></body>""")


def _sample(state, days, seed, title, text):
    _, _, bulb, glow, fan, gap = STATES[state]
    windows = "".join(f'<li class="{ {"1": "on", "0": "off", "?": "none"}[d] }"></li>' for d in days)
    return (f'<div style="--bulb:{bulb};--glow:{glow};--fan:{fan};--gap:{gap}" aria-hidden="true">'
            f'<div class="house wall{seed} door{seed}"><div class="roof roof1"></div><div class="front">'
            f'<ol class="days">{windows}</ol><div class="ground"><i class="lantern"></i><i class="leaf"></i>'
            '<i class="balance"></i></div></div><div class="step"></div></div></div>'
            f"<h2>{title}</h2><p>{text}</p>")


def front(error="", typed="", code_error=""):
    return page("Porchlight: when a site on Tor has gone dark", top() + f"""<main><div class="hero">
<h1>Has a site on Tor gone dark? Step onto its porch.</h1>
<p>See what is wrong with it, talk to others who came to the same closed door, and leave a letter or a few
coins that only its real owner can pick up.</p>
<form method="post" action="/go" style="margin-top:26px">{wrong(error)}
<label for="a">The address of the site</label><div class="ask">
<input id="a" name="onion" value="{escape(typed)}" placeholder="56 letters and digits, then .onion" required
autocomplete="off" spellcheck="false"><button>Step onto the porch</button></div></form>
<p class="hint" style="margin-top:14px">There is no list of sites here. You see a porch only if you know the
address.</p></div>
<section class="legend" aria-label="What a porch can tell you">
<div>{_sample("lit", "11111011111111", 1, "The light is on", "The site works. The trouble was on your side.")}</div>
<div>{_sample("shut", "11110111111110", 4, "In, but shut", "The owner’s machine runs, the website on it crashed. The owner may not know.")}</div>
<div>{_sample("dark", "11111100000000", 2, "Dark", "Nobody is home. Yet the address stays theirs: without its key nobody can take it over.")}</div>
</section>
<section class="sheet narrow"><h2>You left a letter somewhere?</h2>
<form method="post" action="/envelope" class="stack">{wrong(code_error)}<div><label for="c">Your envelope code</label>
<div class="ask"><input id="c" name="code" placeholder="7K2QF-…" required autocomplete="off" spellcheck="false">
<button>Look for an answer</button></div></div></form></section></main>""")


def letter_form(onion, error="", text="", money=True):
    pay = ("<p>Coins are optional. After sealing you get an address to send them to.</p>" if money else "")
    return page("A letter to the owner", top() + f"""<main class="narrow">{plaque(onion)}
<form method="post" class="sheet stack"><div><h1>A letter to the owner</h1>
<p>It is sealed for the key inside this address. The owner needs no account here and need not have heard of this
place: whoever holds the site’s key can open it, today or in a year.</p></div>{wrong(error)}
<div><label for="l">Your letter</label><textarea id="l" name="letter" rows="8" maxlength="{LETTER_LENGTH}"
required>{escape(text)}</textarea></div>{pay}<button>Seal it and slip it under the door</button>
<p class="hint">This page works without scripts, so the sealing happens on the porch’s server: it sees your letter
for a moment and does not keep it. If that is too much trust, <a href="/help#own">seal it on your own
computer</a>.</p></form></main>""")


def _hidden(code, do):
    return (f'<form method="post" action="/envelope"><input type="hidden" name="code" value="{escape(code)}">'
            f'<input type="hidden" name="do" value="{do}">')


def envelope(code, row, letter, reply, purse, new=False, notice="", error=""):
    """purse: None without a Monero node, else {address, words, since, coins, height, watching}."""
    onion, parts = row["onion"], ""
    if new:
        parts += f"""<section class="sheet"><h1>Your letter is under the door</h1>
<p>Write this code down. It is the only way to read an answer or to take coins back, and nobody can find it again
for you.</p><p class="code" style="margin-top:14px">{escape(code)}</p></section>"""
    else:
        answer = (f'<h1>The owner has answered</h1><p class="quote">{escape(reply)}</p>' if reply else
                  "<h1>No answer yet</h1><p>If the owner answers, it appears here. Come back with the same code.</p>")
        parts += f'<section class="sheet">{wrong(error)}{answer}</section>'
    if notice:
        parts = f'<p class="sheet" role="status"><b>{escape(notice)}</b></p>' + parts
    if purse:
        parts += _purse(code, purse, row["vouched"])
    parts += f"""<section class="sheet"><h2>What you wrote</h2><p class="quote">{escape(letter)}</p>
<div class="row" style="margin-top:16px">{_hidden(code, "withdraw")}<button class="plain">Take the letter back</button>
</form></div></section>"""
    return page("Your envelope", top() + f'<main class="narrow">{plaque(onion)}{parts}'
                f'<p style="margin-top:22px"><a href="/porch/{onion}">Back to the porch</a></p></main>')


def _purse(code, purse, vouched):
    there = [coin for coin in purse["coins"] if not coin["gone"]]
    if there:
        units = sum(coin["amount"] for coin in there)
        wait = max(coin["height"] for coin in there) + coins.READY - purse["height"]
        state = f"<h2>{coins.amount(units)} XMR lie in your envelope</h2>" + (
            f"<p>The network still ties them up for {wait} more blocks, about {2 * wait} minutes. After that the owner can"
            " take them, or you can take them back.</p>" if wait > 0 else
            "<p>The owner can take them at any time. Until then you can take them back.</p>")
    elif purse["coins"]:
        state = ("<h2>The coins are gone from your envelope</h2><p>If you did not take them back yourself, the owner"
                 " has them now.</p>")
    elif purse["watching"]:
        state = ("<h2>Waiting for your coins to arrive</h2><p>That takes a few minutes after sending. Look again"
                 " later with your code.</p>")
    else:
        state = ("<h2>Put coins in, if you like</h2><p>XMR is Monero, digital cash: the owner gets it without a bank"
                 " and without learning who you are. Send any amount from any Monero wallet to this address.</p>")
    code_image = io.BytesIO()
    segno.make("monero:" + purse["address"], error="m").save(code_image, kind="png", scale=4, border=3)
    image = base64.b64encode(code_image.getvalue()).decode()
    trust = ("" if not vouched else "<p class=\"hint\">This porch worked the purse out for you and forgot it again. A"
             " dishonest porch could keep a copy, so leave pocket money, not savings.</p>")
    return f"""<section class="sheet stack"><div>{state}</div>
<div class="pay"><img alt="QR code of the address" src="data:image/png;base64,{image}"><div>
<b>Address of the purse</b><pre>{purse["address"]}</pre>{trust}</div></div>
<div class="row">{_hidden(code, "watch")}<button>I have sent coins</button></form>
{_hidden(code, "open")}<button class="plain">Look again</button></form></div>
<details><summary>Take the coins back</summary><p>These 25 words are the purse itself. In a Monero wallet such as
Feather or Cake choose “restore from words”, type them in, and send the coins to yourself. The owner’s key opens the
same purse, so whoever comes first has them.</p><pre>{purse["words"]}</pre>
<p class="hint">If the wallet asks for a restore height: {purse["since"]}</p></details></section>"""


def withdrawn(onion):
    return page("Taken back", top() + f"""<main class="narrow"><section class="sheet"><h1>You took your letter back</h1>
<p>The porch no longer has it. The code is worth nothing now.</p></section>
<p style="margin-top:22px"><a href="/porch/{onion}">Back to the porch</a></p></main>""")


def owner_page(onion, here):
    return page("This is my site", top() + f"""<main class="narrow">{plaque(onion)}<section class="sheet stack"><div>
<h1>Prove it with your key</h1><p>You need no account. If you hold the secret key of this address, you can read its
letters, take its coins, answer, and speak at the door in a way nobody can fake.</p></div>
<p>Never give that key to a website, this one included. Use this small program instead. It runs on your own
computer, reads the key there, and sends only signed words.</p>
<p><a class="go" href="/indoors.pyz">Get the program</a></p>
<div><h2>Then start it</h2><p>It needs Python 3.12 or newer and a running Tor. The folder is the one
that holds <b>hs_ed25519_secret_key</b>; a copy of it will do.</p>
<pre>python3 indoors.pyz --site /var/lib/tor/my-site \\
    --porch {escape(here)}</pre></div>
<p>It prints an address on your own machine. Open that in any browser.</p>
<p class="hint">The program is readable Python in a zip file. It talks to nobody but this porch, through Tor.</p>
</section></main>""")


def help_page(here):
    return page("How this works", top() + f"""<main class="narrow"><section class="sheet help">
<h1>How this works</h1>
<p>Tor is a network in which neither visitors nor websites can be located. A website inside it has a long address
ending in “.onion”. That address is not rented from anyone. It is the public half of a key, and only the person with
the secret half can answer at it.</p>
<p>So when such a site goes dark, three things are still true, although its owner never heard of this place:</p>
<h2>A letter can be sealed for the owner</h2><p>What is locked with the public half opens only with the secret half.</p>
<h2>Coins can wait for the owner</h2><p>From your code and the site’s key follows a small Monero purse that exactly
two people can open: you and the owner. If the owner never returns, you take your coins back. Nobody keeps them for
you, and there is no deadline.</p>
<h2>The owner can prove it is them</h2><p>When a site is down, swindlers post “new addresses”. Here visitors cannot post
addresses at all. A message with the blue frame was signed with the key of the old address; no one else can make one.
</p><h2>What the porch sees</h2><p>Reached through Tor, it does not learn who or where you are, and it keeps no log of
visits. It knows which addresses people ask about. It knocks at a house while people care about it: every few minutes
while somebody stands on its porch, then once an hour for two weeks.</p>
<h2>If someone behaves badly</h2><p>The owner of the address rules its porch: they can remove any note or close the
talk.</p>
<h2 id="own">Sealing on your own computer</h2><p>Then this porch never sees your letter or your purse.
<a href="/indoors.pyz">Get the program</a> (Python 3.12 or newer), start it like this, and open the address it prints:</p>
<pre>python3 indoors.pyz --porch {escape(here)}</pre></section></main>""")


def trouble(title, text):
    return page(title, top() + f"""<main class="narrow"><section class="sheet"><h1>{escape(title)}</h1><p>{escape(text)}</p>
<p style="margin-top:16px"><a href="/">Start again</a></p></section></main>""")
