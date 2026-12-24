"""The book: what a browser or another program can be made to do, and how to tell that it really did.

Each deed is ticked in one of three ways. 'seen' looks at the traffic itself. 'eyes' looks at the
traffic only to know that the right reply went out; what the browser made of it, only the person can
say. A deed with a 'guest' is ticked by the computer guest that brings it."""

import base64
import re

from . import wire

RFC = "https://www.rfc-editor.org/rfc/rfc"
OWN = "browser"


def _source(number, section):
    return [f"RFC {number}, section {section}", f"{RFC}{number}#section-{section}"]


# Looking at the traffic

def _mine(history):
    return [e for e in history if e.who == OWN and e.status != "arriving"]


def _got(e):
    """The browser took the whole reply, or is still taking it."""
    return e.status in ("done", "kept", "open", "short") and bool(e.pieces)


def _pairs(history):
    mine = _mine(history)
    return [(a, b) for i, a in enumerate(mine) for b in mine[i + 1:i + 12]]


def _location(e):
    where = e.reply.get("Location")
    return re.sub(r"^https?://[^/]+", "", where) or "/" if where else None


def _html(e):
    return _got(e) and "html" in e.reply.get("Content-Type").lower()


def _hello(history):
    return any(_got(e) and e.reply.status == 200 and e.reply.headed and e.reply.body.strip() for e in _mine(history))


def _picture(history):
    def shows(a, b):
        return _html(a) and re.search(rb"<img[^>]+src=[\"']?" + re.escape(b.request.target.encode()), a.sent) \
            and _got(b) and b.reply.get("Content-Type").startswith("image/")
    return any(shows(a, b) for a, b in _pairs(history))


def _live(history):
    return any(_got(e) and len(e.pieces) >= 3 and e.pieces[-1][0] - e.pieces[0][0] >= 2 and _html(e)
               for e in _mine(history))


def _elsewhere(history):
    return any(a.reply.status in (301, 302, 303, 307, 308) and _location(a) == b.request.target
               and a.request.target != b.request.target and a.ended and 0 <= b.at - a.ended < 10
               for a, b in _pairs(history))


def _circles(history):
    rounds = [e for e in _mine(history) if e.status == "kept" and 300 <= e.reply.status < 400]
    return any(len([e for e in rounds if first.at <= e.at <= first.at + 15]) >= 10 for first in rounds)


def _order(status, method):
    def seen(history):
        return any(a.request.method == "POST" and a.reply.status == status and b.request.method == method
                   and _location(a) == b.request.target and (method == "GET" or a.request.body == b.request.body)
                   and a.ended and b.at - a.ended < 10 for a, b in _pairs(history))
    return seen


def _returns(history):
    def came_back(a, b):
        wish = re.match(r"\s*(\d+)\s*(?:[;,]\s*url=(\S+))?", a.reply.get("Refresh"), re.I)
        if not wish or not a.ended:
            return False
        return (wish[2] or a.request.target) == b.request.target and -0.5 <= b.at - a.ended - int(wish[1]) < 5
    return any(came_back(a, b) for a, b in _pairs(history))


def _cookies(e):
    return dict(part.strip().partition("=")[::2] for part in e.request.get("Cookie").split(";") if part.strip())


def _given(e):
    """[(name, value, taken away?)] for each Set-Cookie of a reply."""
    found = []
    for line in e.reply.all("Set-Cookie"):
        first, _, rest = line.partition(";")
        name, _, value = first.partition("=")
        found.append((name.strip(), value.strip(), bool(re.search(r"max-age\s*=\s*(0|-\d+)\s*(;|$)", rest, re.I))))
    return found


def _remembered(history):
    return any(_got(a) and _cookies(b).get(name) == value and name not in _cookies(a)
               for a, b in _pairs(history) for name, value, gone in _given(a) if not gone)


def _forgotten(history):
    return any(_got(a) and name in _cookies(a) and name not in _cookies(b)
               for a, b in _pairs(history) for name, _, gone in _given(a) if gone)


def _unchanged(history):
    return any(e.request.get("If-None-Match") and e.reply.status == 304 and _got(e) for e in _mine(history))


def _password(history):
    def told(b):
        scheme, _, secret = b.request.get("Authorization").partition(" ")
        try:
            return scheme.lower() == "basic" and b":" in base64.b64decode(secret)
        except ValueError:
            return False
    return any(a.reply.status == 401 and a.reply.get("WWW-Authenticate").lower().startswith("basic") and told(b)
               for a, b in _pairs(history))


def _links(a, b):
    return _html(a) and re.search(rb"href=[\"']?" + re.escape(b.request.target.encode()) + rb"[\"'\s>]", a.sent)


def _referred(history):
    return any(_links(a, b) and b.request.get("Referer").endswith(a.request.target) for a, b in _pairs(history))


def _unreferred(history):
    return any(_links(a, b) and a.reply.get("Referrer-Policy").lower() == "no-referrer"
               and not b.request.get("Referer") for a, b in _pairs(history))


def _chunks(history):
    return any(_got(e) and e.status == "done" and "chunked" in e.reply.get("Transfer-Encoding").lower()
               and (wire.unchunk(e.reply.body) or (b"",))[0] for e in _mine(history))


def _stream(history):
    return any("text/event-stream" in e.request.get("Accept") and "text/event-stream" in e.reply.get("Content-Type")
               and _got(e) and e.reply.body.count(b"data:") >= 2 for e in _mine(history))


# Replies whose effect only eyes can judge

def _sent(test):
    return lambda history: any(_got(e) and test(e.reply) for e in _mine(history))


def _moved_for_good(history):
    return any(e.reply.status in (301, 308) for e in _mine(history))


HTML = "Content-Type: text/html; charset=utf-8"
OK = f"HTTP/1.1 200 OK\n{HTML}\n"
FORM = OK + """
<h1>The cake shop</h1>
<form method="post" action="/order">
  <input name="cake" value="walnut">
  <button>Order</button>
</form>
"""

ROOMS = [
    ["first", "A first page", "What stands between a browser and a page."],
    ["away", "Sending them elsewhere", "A reply can be a place instead of a page."],
    ["memory", "Remembering", "Every request comes from a stranger, unless you see to it."],
    ["length", "Promises and lengths", "How the other side knows that you have finished."],
    ["who", "Who is at the door", "Most visitors of a server are not people with browsers."],
    ["night", "A night on duty", "What every server on the open internet meets."],
]


def _deed(room, number, name, why, do, look, sources, sheets=(), go=None, seen=None, eyes=None, guest=None):
    return {"room": room, "id": number, "name": name, "why": why, "do": do, "look": look, "sources": sources,
            "sheets": [list(sheet) for sheet in sheets], "go": go, "seen": seen, "eyes": eyes, "guest": guest}


DEEDS = [
    _deed("first", "hello", "Answer a browser",
          "Every page you ever opened began like this: one side asked with a few lines of text, the other "
          "answered with a line that says how it went, some notes about what follows, an empty line, and the page.",
          "A request for / is waiting. Put the reply on the sheet, change the words, send it.",
          "The page in the visitor's window is what you typed. Take out the empty line and try again: "
          "the browser then reads your page as more notes and shows nothing.",
          [_source(9112, "2.1"), _source(9110, "15.3.1")],
          [("The reply", OK + "\n<h1>Good evening</h1>\n<p>There is no program here. I typed this.</p>\n")],
          go="/", seen=_hello),
    _deed("first", "plain", "Make it show the bones of a page",
          "A browser does not look at a page to find out what it is. It believes the note that says so. This is why "
          "a wrongly set up server shows code, or offers a page as a download.",
          "Send a page, but call it text/plain.",
          "The angle brackets are on show. The letters are the same as before; only your note changed.",
          [_source(9110, "8.3")],
          [("The reply", "HTTP/1.1 200 OK\nContent-Type: text/plain; charset=utf-8\n\n<h1>Good evening</h1>\n")],
          go="/bones", eyes=_sent(lambda r: r.get("Content-Type").startswith("text/plain") and b"<" in r.body)),
    _deed("first", "letters", "Turn é into Ã©",
          "You have seen this in e-mails and old web shops. Nothing is damaged: the sender wrote in one alphabet "
          "table and the reader looked the letters up in another.",
          "This desk always writes in UTF-8. Tell the browser it was windows-1252.",
          "Each accented letter became two odd ones, because UTF-8 uses two bytes for it and the old table one byte "
          "for every letter. Send it again with charset=utf-8 to heal it.",
          [_source(9110, "8.3.2"), ["Encoding Standard, WHATWG", "https://encoding.spec.whatwg.org/"]],
          [("The reply", "HTTP/1.1 200 OK\nContent-Type: text/html; charset=windows-1252\n\n"
                         "<h1>Café Müller, crème brûlée</h1>\n")],
          go="/menu", eyes=_sent(lambda r: "windows-1252" in r.get("Content-Type").lower()
                                 and any(byte > 127 for byte in r.body))),
    _deed("first", "picture", "Be asked twice for one page",
          "A page is not one thing. It is a text that names other things, and the browser comes back for each. "
          "News pages cause hundreds of such visits, many to companies you never heard of.",
          "Send a page that names a picture. The browser knocks again at once, for /sun. Draw it: a picture of the "
          "SVG kind is written in letters.",
          "Two letters for one page. The second one says in Accept that it hopes for a picture.",
          [["HTML Standard, the img element", "https://html.spec.whatwg.org/multipage/embedded-content.html"]],
          [("First, the page", OK + '\n<h1>My window</h1>\n<img src="/sun" width="200" alt="The sun">\n'),
           ("Then, the picture", "HTTP/1.1 200 OK\nContent-Type: image/svg+xml\n\n"
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">\n'
            '  <circle cx="50" cy="50" r="30" fill="orange"/>\n</svg>\n')],
          go="/window", seen=_picture),
    _deed("first", "live", "Write a page while it is being read",
          "A reply need not come in one piece. This is why long pages appear from the top, and how an answer can grow "
          "word by word in front of a reader.",
          "Send the first piece with 'Send and stay on the line'. Then type a line, send it the same way, and another. "
          "Hang up when the story is over.",
          "The page grows in the visitor's window with each piece, and the browser says it is still loading until you "
          "hang up.",
          [_source(9112, "6.3")],
          [("The beginning", OK + "\n<h1>A story</h1>\n<p>It was a wet evening, and nobody had come to the inn.</p>\n"),
           ("Another piece", "<p>Then somebody knocked.</p>\n")],
          go="/story", seen=_live),
    _deed("first", "download", "Make it save instead of show",
          "The same page, but it lands in the downloads folder under a name you chose. The name is only your "
          "suggestion, so a file called invoice.pdf may be anything at all.",
          "Send a text with a Content-Disposition note.",
          "The window does not change, and a file recipe.txt appears among your downloads. If the small window "
          "refuses, open the visitor's window on its own.",
          [_source(6266, "4")],
          [("The reply", "HTTP/1.1 200 OK\nContent-Type: text/plain; charset=utf-8\n"
                         'Content-Disposition: attachment; filename="recipe.txt"\n\nTwo eggs, flour, patience.\n')],
          go="/recipe", eyes=_sent(lambda r: r.get("Content-Disposition").lower().startswith("attachment"))),
    _deed("first", "nothing", "Say yes and show nothing",
          "Some buttons do their work and leave the page as it is. The server said: done, and there is nothing to show.",
          "First give the browser some page. Then let it go to /quiet and answer 204.",
          "The old page stays, as if nobody had answered. But you did.",
          [_source(9110, "15.3.5")],
          [("The reply", "HTTP/1.1 204 No Content\n\n")],
          go="/quiet", eyes=_sent(lambda r: r.status == 204)),

    _deed("away", "elsewhere", "Send the browser somewhere else",
          "Short links work this way, and so does nearly every address that you typed without www. The browser obeys "
          "without asking the person: that is why a link may end where its text did not say.",
          "Answer /old with a 302 and a Location. A moment later the browser stands before you again, asking for "
          "/new. Give it a page.",
          "Two letters, and the second one was your idea. The address in a browser's bar changes too.",
          [_source(9110, "15.4.3"), _source(9110, "10.2.2")],
          [("Answer for /old", "HTTP/1.1 302 Found\nLocation: /new\nContent-Length: 0\n\n"),
           ("Answer for /new", OK + "\n<h1>We moved in here</h1>\n")],
          go="/old", seen=_elsewhere),
    _deed("away", "circles", "Send it round in circles",
          "\"The page isn't redirecting properly\", \"too many redirects\": somewhere two rules send visitors to each "
          "other. It is a common trouble after a move to https.",
          "Answer /round with a redirect to /round, and tick 'Keep this answer', because no hand is fast enough.",
          "Count the letters on the tape. Firefox and Chrome stop after about twenty; the standard names no number, only "
          "that a client should notice.",
          [_source(9110, "15.4")],
          [("Keep this one", "HTTP/1.1 302 Found\nLocation: /round\nContent-Length: 0\n\n")],
          go="/round", seen=_circles),
    _deed("away", "receipt", "Take an order so that a reload cannot repeat it",
          "\"Do not press reload or you may pay twice.\" That warning is on pages whose maker skipped this trick: answer "
          "the order with a place, not with a page.",
          "Show the form and press Order in the visitor's window. A letter with POST arrives, the cake inside it. "
          "Answer with 303 to /thanks, then answer /thanks.",
          "The browser came for /thanks with GET. Whoever reloads now asks for the thanks again, and not for a second cake.",
          [_source(9110, "15.4.4"), _source(9110, "9.3.3")],
          [("First, the form", FORM),
           ("Answer the order", "HTTP/1.1 303 See Other\nLocation: /thanks\nContent-Length: 0\n\n"),
           ("Then, the thanks", OK + "\n<h1>One walnut cake. Thank you.</h1>\n")],
          go="/shop", seen=_order(303, "GET")),
    _deed("away", "again", "Have an order carried to another desk",
          "With 303 the order stays with you. With 307 the browser picks it up and hands it in again elsewhere, "
          "unopened. The older 302 left it open which of the two happens, and so both numbers were added.",
          "Show the form again, press Order, and answer with 307 to /bakery.",
          "The second letter is a POST too, with the same cake in it.",
          [_source(9110, "15.4.8")],
          [("First, the form", FORM),
           ("Answer the order", "HTTP/1.1 307 Temporary Redirect\nLocation: /bakery\nContent-Length: 0\n\n"),
           ("Then, at the bakery", OK + "\n<h1>Got it, here at the bakery.</h1>\n")],
          go="/shop", seen=_order(307, "POST")),
    _deed("away", "returns", "Make it come back by itself",
          "Departure boards and waiting rooms on the web do this without any program in the page. No standard for HTTP "
          "ever defined the note; browsers understand it all the same, and HTML describes how.",
          "Send a page with Refresh: 3. Then keep your hands still.",
          "Three seconds later there is a new letter, though nobody touched the browser.",
          [["HTML Standard, the Refresh header", "https://html.spec.whatwg.org/multipage/document-lifecycle.html"
                                                 "#the-refresh-header"]],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nRefresh: 3\n\n<h1>The train is late</h1>\n"
                         "<p>This page asks again by itself.</p>\n")],
          go="/board", seen=_returns),
    _deed("away", "forgood", "Move away for ever",
          "302 means: today over there. 301 means: always over there, and a browser may stop asking at the old door. A "
          "slip in a 301 is famous for haunting a site long after the server was mended.",
          "Answer /street with 301 to /avenue and serve /avenue. Then go to /street once more.",
          "The second time nobody knocks for /street: the letter is for /avenue at once. The browser remembers it, even "
          "tomorrow. To see it again from the start, use another name than /street.",
          [_source(9110, "15.4.2")],
          [("Answer for /street", "HTTP/1.1 301 Moved Permanently\nLocation: /avenue\nContent-Length: 0\n\n"),
           ("Answer for /avenue", OK + "\n<h1>Our new address</h1>\n")],
          go="/street", eyes=_moved_for_good),

    _deed("memory", "cookie", "Recognise somebody",
          "This is all a cookie is: a note you give the visitor, which the browser shows you at every later visit. "
          "Without it no site could tell two clicks of the same person apart, and no basket would stay full.",
          "Send a page with a Set-Cookie note. Then let the browser ask for anything.",
          "Look for the line Cookie in the next letter. The person at the browser was never asked.",
          [_source(6265, "4.1"), _source(6265, "4.2")],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nSet-Cookie: guest=number-7; Path=/; SameSite=Lax\n\n"
                         "<h1>Welcome. You are guest number 7.</h1>\n"),
           ("At the next visit", OK + "\n<h1>There you are again, number 7.</h1>\n")],
          go="/hall", seen=_remembered),
    _deed("memory", "forget", "Forget them again",
          "\"Log out\" is often just this: the server asks the browser to throw the note away. There is no command for "
          "deleting; you hand out the same note with no time left to live.",
          "After 'Recognise somebody', send the same cookie with Max-Age=0. Then let the browser ask once more.",
          "The letter after that has no Cookie line.",
          [_source(6265, "4.1.2.2")],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nSet-Cookie: guest=; Path=/; Max-Age=0\n\n<h1>Good-bye, number 7.</h1>\n")],
          go="/bye", seen=_forgotten),
    _deed("memory", "cache", "Answer once and not be asked again",
          "Most of the web is fast because nobody asks. It is also why you were told to empty your cache: your browser "
          "was still content with an old answer.",
          "Answer /poem with Cache-Control: max-age=60. Go somewhere else and back to /poem within the minute, with the "
          "Go button or a link, not with reload.",
          "The page is there and no letter came. After a minute one comes again.",
          [_source(9111, "5.2.2.1"), _source(9111, "4.2")],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nCache-Control: max-age=60\n\n<h1>A poem</h1>\n"
                         "<p>Ask me once and keep me for a minute.</p>\n")],
          go="/poem", eyes=_sent(lambda r: "max-age=" in r.get("Cache-Control").lower())),
    _deed("memory", "unchanged", "Say: you have it already",
          "You give each version of a page a mark, and the browser asks: is it still that one? A yes takes a hundred "
          "bytes instead of the whole page. The mark can also be used to recognise a person who refuses cookies.",
          "Send /news with an ETag, and do not keep the answer. Ask for /news again: the letter has If-None-Match. "
          "Answer 304 with nothing after it.",
          "The browser shows the old page, which you did not send.",
          [_source(9110, "8.8.3"), _source(9110, "13.1.2"), _source(9110, "15.4.5"), _source(9110, "17.14")],
          [("The first time", f'HTTP/1.1 200 OK\n{HTML}\nETag: "monday"\nCache-Control: no-cache\n\n<h1>Monday\'s news</h1>\n'),
           ("The second time", 'HTTP/1.1 304 Not Modified\nETag: "monday"\n\n')],
          go="/news", seen=_unchanged),
    _deed("memory", "password", "Bring up the grey password box",
          "Routers and printers still ask like this. The box belongs to the browser, and what is typed into it travels in "
          "every later letter, hardly disguised. Over plain http, everybody on the way can read it.",
          "Answer /cellar with 401. Type an invented name and password into the box; never a real one.",
          "The next letter has a line Authorization: Basic. Click it and this desk reads it out. If the small "
          "window shows no box, open the visitor's window on its own.",
          [_source(9110, "11.6.1"), _source(7617, "2"), _source(7617, "4")],
          [("The reply", 'HTTP/1.1 401 Unauthorized\nWWW-Authenticate: Basic realm="The cellar"\nContent-Length: 0\n\n'),
           ("When the password came", OK + "\n<h1>Come down, mind the step.</h1>\n")],
          go="/cellar", seen=_password),
    _deed("memory", "referer", "Learn where somebody came from",
          "A browser tells a site which page the link was on. Whole addresses once went to strangers that way, search "
          "words and all. The word is misspelt in the standard since 1996 and stays so.",
          "Send a page with a link, click it in the visitor's window, and read the letter.",
          "The line Referer names the page before. To other sites, browsers today send only the name of the site.",
          [_source(9110, "10.1.3"), ["Referrer Policy, W3C", "https://www.w3.org/TR/referrer-policy/"]],
          [("The reply", OK + '\n<h1>My diary</h1>\n<p><a href="/shop-window">A nice shop</a></p>\n')],
          go="/diary", seen=_referred),
    _deed("memory", "unreferred", "Send somebody off without a trace",
          "The page that has the link decides what the browser may tell the next site. Every mail program on the web and "
          "every forum for a delicate matter should have this line.",
          "Send the same diary with Referrer-Policy: no-referrer and click the link again.",
          "The line Referer is gone.",
          [["Referrer Policy, W3C", "https://www.w3.org/TR/referrer-policy/#referrer-policy-no-referrer"]],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nReferrer-Policy: no-referrer\n\n<h1>My diary</h1>\n"
                         '<p><a href="/shop-window">A nice shop</a></p>\n')],
          go="/diary", seen=_unreferred),

    _deed("length", "twice", "Take two letters on one line",
          "Calling takes time, so programs like to ask several things in one call. That works only if they can tell where "
          "your first answer ends without your hanging up.",
          "Ring for the guest. Answer /one and /two, each with a Content-Length that is right. The box 'Count for me' "
          "does the counting.",
          "Both letters carry the same line number. Leave the length out and the guest has to call a second time.",
          [_source(9112, "9.3"), _source(9110, "8.6")],
          [("For each letter", "HTTP/1.1 200 OK\nContent-Type: text/plain\nContent-Length: 5\n\nHello")], guest="pair"),
    _deed("length", "toomuch", "Promise more than you send",
          "The download that stops at 99 percent. The browser counts, and it holds you to your word.",
          "Send the reply below. You promised 500 bytes, so the line stays open. Wait a little, then hang up.",
          "Chrome shows an error in place of the page or part of it; Firefox shows what it has, or a complaint. "
          "They do not agree, which is a lesson too.",
          [_source(9112, "8"), _source(9112, "6.3")],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nContent-Length: 500\n\n<h1>And now the most important thing:</h1>\n")],
          go="/promise", eyes=_sent(lambda r: r.get("Content-Length").isdigit() and r.body
                                    and int(r.get("Content-Length")) > len(r.body))),
    _deed("length", "toolittle", "Promise less than you send",
          "A page that breaks off in the middle of a word, though the file on the server is whole. Often somebody counted "
          "letters where bytes were meant: é is one letter and two bytes.",
          "Send the reply below as it is.",
          "The browser took 30 bytes and dropped the rest without a word of complaint.",
          [_source(9110, "8.6")],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nContent-Length: 30\n\n<h1>The murderer was the gardener</h1>\n")],
          go="/crime", eyes=_sent(lambda r: r.get("Content-Length").isdigit()
                                  and int(r.get("Content-Length")) < len(r.body))),
    _deed("length", "chunks", "Send parcels when you do not know the length",
          "A page made on the spot has no length yet. So it goes out in parcels: each begins with its size, and a parcel "
          "of size nothing says that this was all.",
          "Send the reply below. The sizes are written the way programmers count: 1b is twenty-seven and f is fifteen. Change a text and its "
          "size has to change too.",
          "The browser shows the texts joined together, and the sizes nowhere.",
          [_source(9112, "7.1")],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nTransfer-Encoding: chunked\n\n"
                         "1b\n<h1>First parcel</h1><p>And\nf\n the second</p>\n0\n\n")],
          go="/parcels", seen=_chunks),
    _deed("length", "resume", "Carry on where it broke off",
          "A film you jump about in, a download that goes on after the train left the tunnel: both ask for a piece, "
          "counted in bytes.",
          "Ring for the guest. It has the first bytes of a story and asks for the rest. Answer 206, name the piece in "
          "Content-Range, and send only what is missing.",
          "The guest reads out the story it has put together.",
          [_source(9110, "14.2"), _source(9110, "15.3.7")],
          [("The reply", "HTTP/1.1 206 Partial Content\nContent-Type: text/plain\nContent-Range: bytes 26-48/49\n\n"
                         "lived with seven cats.\n")], guest="resume"),
    _deed("length", "head", "Describe a page without sending it",
          "Programs that watch whether a site is alive do not want your page. They ask with HEAD: everything you would "
          "say about the page, and not the page.",
          "Ring for the watchman and answer with a head and nothing after the empty line.",
          "The watchman says whether your site is up. Try 500, and hear the alarm.",
          [_source(9110, "9.3.2")],
          [("The reply", f"HTTP/1.1 200 OK\n{HTML}\nContent-Length: 1200\n\n")], guest="watch"),

    _deed("who", "tongues", "Greet three people in their own language",
          "Every browser sends along which languages its owner reads, in order of liking. Few sites look. It also helps "
          "others to tell you apart from the crowd.",
          "Ring for the three travellers. All ask for /welcome. Read Accept-Language and greet each in a language they "
          "read; say which one in Content-Language.",
          "Each traveller says whether they understood you.",
          [_source(9110, "12.5.4"), _source(9110, "8.5")],
          [("In German", "HTTP/1.1 200 OK\nContent-Type: text/plain; charset=utf-8\nContent-Language: de\nVary: Accept-Language\n\n"
                         "Guten Abend, treten Sie ein.\n"),
           ("In Portuguese", "HTTP/1.1 200 OK\nContent-Type: text/plain; charset=utf-8\nContent-Language: pt\nVary: Accept-Language\n\n"
                             "Boa noite, entre, por favor.\n"),
           ("In Swahili", "HTTP/1.1 200 OK\nContent-Type: text/plain; charset=utf-8\nContent-Language: sw\nVary: Accept-Language\n\n"
                          "Karibu sana.\n")], guest="tongues"),
    _deed("who", "doors", "Keep two shops behind one door",
          "Thousands of small sites live on one machine with one number. What tells them apart is a single line in the "
          "letter: Host. If it is missed, one shop shows the goods of the other.",
          "Ring for the guest, who asks for / twice. Read the line Host: once it is the bakery's, once the florist's. "
          "Offer bread to one and flowers to the other.",
          "The guest says whether it stood in the right shop: it looks for the word bread or the word flowers.",
          [_source(9110, "7.2")],
          [("For the bakery", "HTTP/1.1 200 OK\nContent-Type: text/plain\n\nFresh bread since five o'clock.\n"),
           ("For the florist", "HTTP/1.1 200 OK\nContent-Type: text/plain\n\nCut flowers and quiet advice.\n")],
          guest="doors"),
    _deed("who", "card", "Fill the little card in a chat",
          "Paste a link into a chat and a card appears. The chat's own program ran to the site and read a few lines that "
          "no visitor sees. Whoever writes them decides what your friends think is behind the link.",
          "Ring for the guest and give it a page with og:title and og:description.",
          "The guest draws the card. Now write a title that has nothing to do with the page, and see how little protects you.",
          [["The Open Graph protocol", "https://ogp.me/"]],
          [("The reply", OK + '\n<title>Cottage</title>\n<meta property="og:title" content="The cottage by the lake">\n'
                              '<meta property="og:description" content="Sleeps four. The stove has moods.">\n<h1>Cottage</h1>\n')],
          guest="card"),
    _deed("who", "feed", "Serve a reader that comes every hour",
          "Podcasts and blogs are fetched by programs that come again and again. A server that cannot say 'nothing new' "
          "sends the same thing all day and pays for it.",
          "Ring for the feed reader. Give it the list with an ETag. It comes back at once, and this time you may answer 304.",
          "The reader says how much it had to carry the second time.",
          [_source(9110, "13.1.2"), ["The Atom format, RFC 4287", "https://www.rfc-editor.org/rfc/rfc4287"]],
          [("The first time", 'HTTP/1.1 200 OK\nContent-Type: application/atom+xml\nETag: "3"\n\n'
            '<feed xmlns="http://www.w3.org/2005/Atom">\n  <title>News from the cottage</title>\n'
            "  <entry><title>The stove works again</title></entry>\n</feed>\n"),
           ("The second time", 'HTTP/1.1 304 Not Modified\nETag: "3"\n\n')], guest="feed"),
    _deed("who", "robot", "Tell a robot what is private",
          "Search engines ask for one page before all others: the house rules. They are a request, not a lock. A polite "
          "robot keeps to them, and a rude one reads there what you would rather hide.",
          "Ring for the robot. Give it rules that close /private/, then answer what it still asks for.",
          "The robot tells you what it left alone.",
          [_source(9309, "2.2.2"), _source(9309, "3")],
          [("The house rules", "HTTP/1.1 200 OK\nContent-Type: text/plain\n\nUser-agent: *\nDisallow: /private/\n"),
           ("A page", OK + "\n<h1>Cottage</h1>\n")], guest="robot"),
    _deed("who", "1991", "Answer as in 1991",
          "The first web had no status, no notes and no cookies. A letter was one line. The answer was the page, and "
          "hanging up meant: that was all.",
          "Ring for the old browser. Type only the page: no first line, no notes, no empty line.",
          "The old browser reads it to you. Send it a modern reply and it reads the notes out too, for it does not know them.",
          [["The original HTTP as defined in 1991, W3C", "https://www.w3.org/Protocols/HTTP/AsImplemented.html"],
           _source(1945, "4.1")],
          [("The reply", "<TITLE>Hello</TITLE>\n<H1>Hello from the future</H1>\n")], guest="old"),

    _deed("night", "burglar", "Send a burglar away",
          "A new server gets such visits soon after it goes up, from programs that try every address on the internet. They "
          "do not mean you. They ask for files that careless people leave lying about.",
          "Ring for the burglar. It rattles at four doors. Refuse every one with 404 or 403.",
          "The burglar notes that nothing is to be had. Then do it again and answer one of them with 200.",
          [_source(9110, "15.5.5"), _source(9110, "17.3")],
          [("The refusal", "HTTP/1.1 404 Not Found\nContent-Length: 0\n\n")], guest="burglar"),
    _deed("night", "slowdown", "Ask somebody to slow down",
          "A program that asks too often may not mean harm. There is a number for this, 429, and a note that says when to "
          "come back. Well-made programs obey it.",
          "Ring for the eager guest. Answer 429 with Retry-After: 4. It really waits; then serve it.",
          "Look at the times on the tape: the guest kept away for four seconds.",
          [_source(6585, "4"), _source(9110, "10.2.3")],
          [("Not so fast", "HTTP/1.1 429 Too Many Requests\nRetry-After: 4\nContent-Length: 0\n\n"),
           ("Now then", "HTTP/1.1 200 OK\nContent-Type: text/plain\n\nHere are your numbers: 4, 8, 15.\n")], guest="eager"),
    _deed("night", "slow", "Get rid of the one who never finishes",
          "A letter that arrives one line at a time and never ends keeps your line busy. A few hundred of those once "
          "silenced large servers. The cure is simple: patience with an end.",
          "Ring for the slow guest and watch the letter grow. Hang up on it.",
          "Your line is free again. Real servers do this by the clock; it is the setting called request timeout.",
          [_source(9112, "9.5"), _source(9110, "15.5.9")], guest="slow"),
    _deed("night", "cakes", "Bake one cake for an impatient customer",
          "The answer got lost, so the customer's program sends the order again. If you take each letter for a new order, "
          "you bake twice. Shops and banks give each order a mark so that the second letter is known for what it is.",
          "Ring for the customer and let the first letter lie until it gives up, about 20 seconds. The same order "
          "comes again. Compare Idempotency-Key, and confirm it as order number 1.",
          "The customer says whether it now has one cake or two.",
          [_source(9110, "9.2.2"), ["The Idempotency-Key field, IETF draft",
                                    "https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/"]],
          [("The confirmation", "HTTP/1.1 201 Created\nContent-Type: text/plain\n\nOrder number 1: one walnut cake.\n")],
          guest="cakes"),
    _deed("night", "joker", "Print what a joker wrote, harmlessly",
          "If a visitor may write on your page, a visitor may write code on it, and it then runs in the browser of everybody "
          "who reads the page. It is one of the most common holes on the web, and it closes with two replacements.",
          "Ring for the joker, who signs your guest book. Take the entry with 303 to /guestbook. Then show the book with the "
          "entry in it, but write every < as &lt; and every & as &amp;.",
          "The joker looks whether the entry stands there as text or has become part of the page.",
          [["HTML Standard, escaping a string", "https://html.spec.whatwg.org/multipage/parsing.html#escapingString"],
           ["Cross-site scripting, OWASP", "https://owasp.org/www-community/attacks/xss/"]],
          [("Take the entry", "HTTP/1.1 303 See Other\nLocation: /guestbook\nContent-Length: 0\n\n"),
           ("Show the book", OK + "\n<h1>Guest book</h1>\n<p>PUT THE ENTRY HERE, MADE HARMLESS</p>\n")], guest="joker"),
    _deed("night", "csp", "Forbid your own page to run code",
          "A second lock behind the first: even if a joker got code onto the page, the browser will not run it, because you "
          "said beforehand that this page has none.",
          "Send the page below as it is and see the heading change. Then ask again and add the note "
          "Content-Security-Policy: script-src 'none'.",
          "With the note, the heading stays as you wrote it.",
          [["Content Security Policy, W3C", "https://www.w3.org/TR/CSP3/#directive-script-src"]],
          [("Without the lock", OK + "\n<h1>All quiet</h1>\n<script>document.querySelector('h1').textContent = 'I was here'</script>\n"),
           ("With the lock", f"HTTP/1.1 200 OK\n{HTML}\nContent-Security-Policy: script-src 'none'\n\n<h1>All quiet</h1>\n"
            "<script>document.querySelector('h1').textContent = 'I was here'</script>\n")],
          go="/quiet-night", eyes=_sent(lambda r: "script-src 'none'" in r.get("Content-Security-Policy")
                                        and b"<script" in r.body)),
    _deed("night", "stream", "Whisper into an open page",
          "Scores and prices that move on a page without reloading: one way to do it is a reply that never ends. The page "
          "listens, and you add a line whenever something happens.",
          "Give the browser the page. It calls again for /ticker. Send the beginning with 'Send and stay on the line', then "
          "more lines, each starting with data: and followed by an empty line.",
          "Every line you send appears on the page at once.",
          [["HTML Standard, server-sent events", "https://html.spec.whatwg.org/multipage/server-sent-events.html"]],
          [("First, the page", OK + "\n<h1>Match report</h1>\n<ol></ol>\n<script>\nnew EventSource('/ticker').onmessage = e => {\n"
            "  document.querySelector('ol').append(Object.assign(document.createElement('li'), {textContent: e.data}))\n}\n</script>\n"),
           ("Then, the beginning", "HTTP/1.1 200 OK\nContent-Type: text/event-stream\nCache-Control: no-cache\n\ndata: The teams are on the pitch\n\n"),
           ("Another line", "data: Goal!\n\n")], go="/match", seen=_stream),
]
BY_ID = {deed["id"]: deed for deed in DEEDS}


def happened(history, done):
    """Deeds the traffic itself proves, apart from those already done."""
    return [d["id"] for d in DEEDS if d["seen"] and d["id"] not in done and d["seen"](history)]


def delivered(history):
    """Deeds whose reply went out, so that the person may say they saw what it did."""
    return [d["id"] for d in DEEDS if d["eyes"] and d["eyes"](history)]


def for_reading():
    return {"rooms": ROOMS, "deeds": [{**{k: v for k, v in d.items() if k not in ("seen", "eyes")},
                                       "eyes": bool(d["eyes"])} for d in DEEDS]}
