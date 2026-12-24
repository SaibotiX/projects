"""Help for people, inside the hall."""

from html import escape

from .house import HALL, PLAN


def help_page():
    return """<h1>Help</h1>
<h2 class="gap">What this is</h2><p>A small computer at home keeps your rooms: photos, films, papers, a list for the house, the heating. Each room has an address of its own inside the Tor network. Tor is a free
network, run by volunteers, that hides who talks to whom. Your router needs no change, and no company sits in between.</p>
<p>A key is a line of 52 letters and digits. With it, and an address, a guest gets into the rooms you chose, for as long as you chose. You can take it back at any moment.</p>
<h2 class="gap">What a stranger can find out</h2><ul>
<li><b>Without an address: nothing.</b> The computers that keep Tor's address book store your entry under a name that changes every day and that nobody can turn back into your address.</li>
<li><b>With an address, for example from a lost card:</b> that something is there which needs a key; whether it is still there; that its entry was renewed; and whether you have cut more than 16 keys for this room, because Tor fills
the list up to 16, 32 and so on. Not how many exactly, not what it is, whose, or where. They get no line to your computer.</li>
<li><b>A former guest</b> is such a stranger with an address. “Change the lock” gives the room a new address. The old one can linger in Tor's address book for about three hours; then it is like one that never existed.</li>
<li><b>Your internet provider</b> can see that a computer in your home uses Tor, not what for.</li></ul>
<h2 class="gap">What a guest can find out</h2><p>Their rooms and what lies in them. Not that there are other rooms or guests. A photo they look at is a copy without the place where it was taken; the original file, if you allow it, may contain that place.
Words in your papers and on your list can give things away: they see what you write there. If two guests compare their addresses, they learn that they know the same house.</p>
<h2 class="gap">How to do this at your real home</h2><p>This has been built and tried only on a private Tor network inside one computer. You would be among the first to use it for real.</p><ol>
<li>Take a small computer that stays on: a Raspberry Pi 4 or an old laptop, with a current Debian or Raspberry Pi OS. Encrypt its disk if you can.</li>
<li>Install what is needed:<code class="copy">sudo apt install tor python3-cryptography python3-pil</code>and switch off the Tor that starts by itself, since the house starts its own:<code class="copy">sudo systemctl disable --now tor</code></li>
<li>Copy the folder nohousehere to it, open a terminal in that folder, and start:<code class="copy">python3 -m nohouse open --home ~/nohousehere-home --live</code>The word --live is what puts your doors on the real Tor network.</li>
<li>It prints the address of your hall, which works on that computer only. Open it in a browser there.</li>
<li>Take your own card from the rack. With it, Tor Browser on any other computer reaches the hall and every room. Keep it like the key to your front door.</li>
<li>Put pictures, films and papers into the folders named in each room.</li>
<li>Make a backup (under “Something is lost or stolen”), and keep it somewhere else.</li>
<li>To let it start with the computer, make the file ~/.config/systemd/user/nohousehere.service with these lines, with the right path in the third:
<code class="copy" style="white-space:pre-wrap">[Service]
Restart=always
WorkingDirectory=/home/you/nohousehere
ExecStart=/usr/bin/python3 -m nohouse open --home %h/nohousehere-home --live
[Install]
WantedBy=default.target</code>then<code class="copy">systemctl --user enable --now nohousehere; loginctl enable-linger</code></li></ol>
<h2 class="gap">Connecting a real heating</h2><p>In practice the heating is made up. For a real one you, or somebody who knows your heating, write a small program. Called with the word read it prints {"now": 19.5, "goal": 20}; called with set 20.5 it turns the heating.
Name it at the start: --heating /home/you/heating. Guests can only choose between 12 and 23 degrees. Without a program the room says that nothing is connected.</p>
<p class="gap"><a class="b" href="./">To the hall</a></p>"""


def trouble_page(house):
    rooms = "".join(f'<li class="row"><span>{escape(PLAN[r][0]) if r in PLAN else "The hall"}</span><form method="post" action="lock"><button name="room" value="{r}">Change this lock</button></form></li>'
                    for r in [HALL, *PLAN])
    return f"""<h1>Something is lost or stolen</h1>
<h2 class="gap">A guest lost their key</h2><p>Take it back on the rack, then cut a new one for the same name. The lost card then only shows that something needs a key. If that is too much for you, also change the lock of those rooms.</p>
<h2 class="gap">A guest gives their key to somebody else</h2><p>No program can prevent it, as with a key of metal. What helps: short times, few rooms, and one key for each person, never one for two. The rack shows when a key was last used. If that was
while your guest was asleep, take it back. What was already looked at or saved stays with them.</p>
<h2 class="gap">You lost your own key</h2><p>At the computer at home nothing is lost: start the program, open the hall, print your card again. If somebody else may have found it, press this. Every room gets a new address, your old key opens nothing, and all guests need new cards.</p>
<form method="post" action="renew"><button>Cut me a new key and move every room</button></form>
<h2 class="gap">The computer at home broke</h2><p>With a backup you get the same addresses back on a new one, and every card goes on working. The files in the rooms need a backup of their own. Without a backup, start anew and hand out new cards; nobody can rescue the old addresses.</p>
<form method="post" action="backup" class="paper"><label>A phrase that closes the backup, 16 letters or more<input type="password" name="phrase" autocomplete="new-password" required></label><button class="do">Save a backup</button></form>
<p>To open it on a new computer:<code class="copy">python3 -m nohouse restore house.backup --home ~/nohousehere-home</code></p>
<h2 class="gap">The computer at home was stolen</h2><p>If its disk was not encrypted, the thief has every key and all files, and can pretend to be your house. Restore the backup on a new computer, then at once press “Cut me a new key and move every room” above, and tell your guests that the old cards are void.</p>
<h2 class="gap">Change one lock</h2><p>The room gets a new address. The old one dies, also for those who only knew it. Everybody with a key for this room needs a new card; their key stays the same.</p><ul class="plain">{rooms}</ul>
<p><a class="b" href="./">To the hall</a></p>"""
