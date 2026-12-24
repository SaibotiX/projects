"""Pages a visitor of a house sees, and the reply made from plain words."""

import re
from html import escape
from urllib.parse import quote, unquote

STYLE = """
:root{color-scheme:light}*{box-sizing:border-box}
body{margin:0;background:#e3ece0;color:#1b2430;font:1.15rem/1.6 Georgia,'Times New Roman',serif}
main{max-width:38rem;margin:0 auto;min-height:100vh;padding:2.5rem 1.4rem;background:#fbfdf8;
border-left:.5rem solid #1f5a4c}
h1{font-size:2rem;line-height:1.2;margin:0 0 1.2rem}a{color:#a8291a}
form{margin-top:2.5rem;padding-top:1.2rem;border-top:2px dotted #9db5a4}
label{display:block;margin-bottom:.4rem}input{font:inherit;width:100%;padding:.6rem;border:2px solid #1f5a4c;
border-radius:4px;background:#fff}button{font:inherit;margin-top:.7rem;padding:.6rem 1.1rem;border:0;
border-radius:4px;background:#1f5a4c;color:#fff;cursor:pointer}small{color:#4c5b55}
"""
ASK = ('<form action="/.ask"><label for="q">Something else? Ask the house:</label>'
       '<input id="q" name="q" maxlength="120" required placeholder="How do I light the stove?">'
       "<button>Ask</button></form>")


def page(title, inside, ask=False):
    return (f'<!doctype html>\n<html lang="en">\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width">\n<title>{escape(title)}</title>\n'
            f"<style>{STYLE}</style>\n<main>\n{inside}\n{ASK if ask else ''}</main>\n</html>\n")


def reply(status, html, *headers):
    head = "\r\n".join([f"HTTP/1.1 {status}", "Content-Type: text/html; charset=utf-8",
                        f"Content-Length: {len(html.encode())}", "Referrer-Policy: no-referrer", *headers])
    return (head + "\r\n\r\n" + html).encode()


def target_of(question):
    """The address a question becomes: 'How do I light the stove?' is /How-do-I-light-the-stove."""
    words = re.sub(r"[\s/?#.\\\x00-\x1f]+", "-", question.strip()).strip("-")[:120]
    return "/" + quote(words)


def question_of(target):
    text = unquote(target.split("?")[0]).strip("/")
    return text.replace("-", " ").replace("_", " ") or "the front page"


def unasked(target):
    asked = escape(question_of(target))
    front = target.split("?")[0] == "/"
    title = "Nobody has written this front page yet" if front else "Nobody has asked this yet"
    lead = "" if front else f"<p>You asked: <strong>{asked}</strong></p>"
    return reply("404 Not Found", page(title, f"""<h1>{title}</h1>{lead}
<p>This site has no pages except the answers to what people asked. Ring, and the question lands on the
desk of the person who lives here.</p>
<p>Your browser will then seem to load for up to two minutes. That is real: somebody is writing, and
the page arrives on this very connection.</p>
<form method="post" action="/.ring"><input type="hidden" name="to" value="{escape(target)}">
<button>Ring and wait</button></form>
<p><small>A person answers, not a company. Never type a password or a card number here.</small></p>
""", ask=True), "Cache-Control: no-store")


def later(target):
    return reply("503 Service Unavailable", page("Nobody is at the desk yet", f"""<h1>Nobody is at the desk yet</h1>
<p>Your question <strong>{escape(question_of(target))}</strong> is lying there and will be seen.</p>
<p>Leave this page open: it rings again by itself every half minute. Or come back later to the same
address. Once it is answered, the answer stays there.</p>""", ask=True),
                 "Retry-After: 30", "Refresh: 30", "Cache-Control: no-store")


def notice(status, title, text):
    return reply(status, page(title, f"<h1>{escape(title)}</h1><p>{escape(text)}</p>"), "Cache-Control: no-store",
                 "Connection: close")


def _linked(text):
    """Escaped text in which web addresses and addresses of this site, such as /stove, can be clicked."""
    parts = re.split(r"(https?://[^\s<>\"]*[\w/]|(?<!\S)/[\w%-][\w%/-]*)", text)
    return "".join(f'<a href="{escape(p)}">{escape(p)}</a>' if i % 2 else escape(p) for i, p in enumerate(parts))


def from_plain(title, text, ask):
    """A whole reply from a title and paragraphs; lines that begin with '- ' become a list."""
    inside = [f"<h1>{escape(title.strip())}</h1>"] if title.strip() else []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        if all(line.startswith("- ") for line in lines):
            inside.append("<ul>" + "".join(f"<li>{_linked(line[2:])}</li>" for line in lines) + "</ul>")
        elif block.strip():
            inside.append("<p>" + "<br>".join(map(_linked, lines)) + "</p>")
    html = page(title.strip() or "An answer", "\n".join(inside), ask)
    return f"HTTP/1.1 200 OK\nContent-Type: text/html; charset=utf-8\n\n{html}"
