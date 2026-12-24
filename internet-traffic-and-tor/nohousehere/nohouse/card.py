"""The key as somebody holds it in their hand: addresses, the secret, and the shortest true way in for each device.

What the programs accept was read in their code on 2026-12-23: Tor Browser 16.0.4 for computers takes a pasted key and
no link, file or square; Tor Browser 16.0.4 for Android has no place to enter a key; Orbot for iPhone takes a link or a
square; Orbot for Android takes a pasted key or a file.
"""

import base64
from html import escape
from urllib.parse import quote

from . import envelope, pages
from .house import HALL, PLAN


def _doors(house, who, key):
    return [(PLAN[room][0] if room in PLAN else "Your hall", house.address(who, room)) for room in [HALL, *PLAN] if room in key["rooms"]]


def body(house, who, key):
    doors = [(name, a) for name, a in _doors(house, who, key) if a]
    secret, many = key["secret"], len(doors) > 1
    first = "".join(f'<div class="door"><h3>{escape(name)}</h3><code class="copy">{escape(a)}</code>'
                    f'{pages.square(a, "Square with the address of: " + name)}</div>' for name, a in doors)
    orbot = "".join(f'<li><a href="orbot:add/auth?url={quote("http://" + a.split("/")[2], safe="")}&amp;key={secret}">Give Orbot the key for {escape(name)}</a></li>'
                    for name, a in doors)
    squares = "".join(f'<div class="door">{pages.square(f"http://{a.split("/")[2]}/?key={secret}", "Square for Orbot: " + name)}<br>{escape(name)}</div>'
                      for name, a in doors)
    files = "".join('<li><a download="' + name.split()[0].lower() + '.auth_private" href="data:application/octet-stream;base64,' + base64.b64encode(
        f"{a.split('/')[2].removesuffix('.onion')}:descriptor:x25519:{secret}".encode()).decode() + f'">{escape(name)}</a></li>' for name, a in doors)
    each = "The browser asks once for each door. It is always the same key." if many else ""
    end = "" if key["until"] is None else f" It works {pages.until(key['until'], house.clock())}."
    letter = envelope.page(house, key) if who != "owner" else None
    sealed = (f'<h2>If the house does not answer</h2><p>Its computer may be asleep. Save <a download="sealed letter.html" '
              f'href="data:text/html;base64,{base64.b64encode(letter.encode()).decode()}">sealed letter.html</a> now: it closes a letter on your own '
              "device, and a porter keeps it until the house wakes up.</p>") if letter else ""
    return f"""<h1>A key for {escape(key["name"] if who != "owner" else "your own house")}</h1>
<p>This key opens {"these doors" if many else "one door"} in a house that nobody can find without it.{end} You need no account.</p>
<h2>1. The address{"es" if many else ""}</h2><div class="doors">{first}</div>
<h2>2. The key</h2><p>The same for {"every door" if many else "every visit"}: 52 letters and digits.</p><code class="copy">{secret}</code>
{pages.square(secret, "Square with the key")}
<h2>3. The way in</h2>
<h3>On a computer (the easiest way)</h3><ol><li>Install Tor Browser from torproject.org and press “Connect”.</li><li>Open the address.</li>
<li>Tor Browser asks for a key. Paste it, tick “Remember this key” if the computer is yours, and press “OK”. {each}</li></ol>
<details open><summary><b>On an iPhone or iPad</b></summary><ol><li>Install Orbot and Onion Browser from the App Store. Start Orbot.</li>
<li>Give Orbot the key. If you read this on the iPhone, tap:<ul>{orbot}</ul>If you have it on paper, open the list of keys in Orbot (“Auth Cookies”), touch the camera,
and point it at:<div class="doors">{squares}</div></li><li>Open the address in Onion Browser.</li></ol>
<p><small>Taken from the programs' own code; not tried on an iPhone by the makers of this card.</small></p></details>
<details open><summary><b>On an Android phone</b></summary><p>Tor Browser for Android cannot take a key (we looked at version 16.0.4). Use a computer if you can. This other way may work:</p>
<ol><li>Install Orbot. Open “Client Authorization” in it, touch +, and enter the address from after “http://” up to “.onion”, and the key.
Or choose “Import .auth_private” there and give it one of these files:<ul>{files}</ul></li><li>Close Orbot, start it again, and switch on its VPN. In the settings of Android switch off “Private DNS”.</li>
<li>Open the address in a browser other than Firefox, such as DuckDuckGo.</li></ol><p><small>Taken from Orbot's code and from reports of others; not tried on a phone
by the makers of this card.</small></p></details>
<h3>If it says “not found”, or asks again although the key is right</h3><p>Wait a minute, then choose “New Identity” in the menu of Tor Browser and try once more. Tor remembers a door that was not there
for up to fifteen minutes.</p>
{sealed}<p><small>Whoever holds this card can come in. Do not post it anywhere. If it is lost, tell the owner: they take the key back within seconds.</small></p>"""


STYLE = "<style>.doors{display:flex;flex-wrap:wrap;gap:1rem 1.6rem}.door{flex:1 1 20rem;max-width:34rem}details{margin:.8rem 0}ol{padding-left:1.3rem}h2{margin-top:1.5rem}</style>"


def page(house, who, key):
    """The card as a file that can be sent or printed. Works without the internet."""
    return pages.frame("A key", f'{STYLE}<div class="paper">{body(house, who, key)}</div>', False)
