"""One given copy as pages: for the reading room, as an EPUB for e-readers, and for a printer."""

import io
import re
import zipfile
from datetime import datetime, timezone
from html import escape

# Private-use letters, which no real text contains, hold a dot's place until the HTML is escaped.
START, STOP = chr(0xE000), chr(0xE001)


def _para(text: str, dots: list[int]) -> str:
    for at in sorted(dots, reverse=True):
        text = text[:at] + START + text[at] + STOP + text[at + 1 :]
    html = escape(text, quote=False)
    html = re.sub(r"_([^_]+)_", r"<em>\1</em>", html).replace("_", "")
    html = html.replace(START, '<i class="dot">').replace(STOP, "</i>")
    return html.replace("\n", "<br/>")


def clue(find: dict) -> str:
    """What the giver wrote, or the sentence with a hole in it."""
    if find["riddle"]:
        return escape(find["riddle"], quote=False)
    return (escape(find["before"], quote=False) + '<span class="hole">&#160;</span>'
            + escape(find["after"], quote=False))


def chapter(book: dict, finds: list[dict], number: int, blanks: bool = False) -> str:
    """One chapter's inside. A dot stands under a word's first letter; the other words are asked
    for at the end of the chapter."""
    here = [(n, f) for n, f in enumerate(finds) if f["c"] == number]
    asked = [(n, f) for n, f in here if f["kind"] == "gap" or f["riddle"]]
    html = []
    for p, para in enumerate(book["chapters"][number]["paras"]):
        dots = [f["at"] for _, f in here if f["p"] == p and f["kind"] == "dot" and not f["riddle"]]
        verse = ' class="verse"' if "\n" in para else ""
        html.append(f'<p id="p{p}"{verse}>{_para(para, dots)}</p>')
    if asked:
        html.append('<div class="lost"><h3>'
                    + ("A word is" if len(asked) == 1 else "Some words are")
                    + " missing here. Did you read it?</h3><ol>")
        for n, find in asked:
            # The reading room puts a field here instead.
            field = f' <span class="blank">(word {n + 1})</span>' if blanks else ""
            html.append(f'<li id="w{n}" value="{n + 1}">{clue(find)}{field}</li>')
        html.append("</ol></div>")
    return "\n".join(html)


def how(gift: dict) -> str:
    """What the reader has to do, in the front of the book."""
    way = {
        "dots": "Here and there the first letter of a word is dotted underneath. "
                "Write that word down.",
        "gaps": "At the end of a chapter you may find a sentence with a word missing. The whole "
                "sentence is somewhere in that chapter. Write the missing word down.",
        "both": "Here and there the first letter of a word is dotted underneath. And at the end "
                "of a chapter you may find a sentence with a word missing; the whole sentence is "
                "somewhere in that chapter. Write all these words down.",
    }[gift["style"]]
    return (f"This book is hollow. Something real is hidden inside, and 24 words of the story, in "
            f"the order in which you meet them, open it. {way}")


def _leaf(gift: dict) -> str:
    """The last leaf: how to open the treasure with any Monero wallet, now or in thirty years."""
    lines = "".join(f"<li>{'' if n < 24 else f'the same as word {gift['repeat'] + 1}'}</li>"
                    for n in range(25))
    ask = ""
    if gift["question"]:
        ask = (f"<p>One more thing is needed, and it is not in the book: "
               f"<b>{escape(gift['question'])}</b> Type the answer in small letters where the "
               "wallet asks for a “passphrase” or “seed offset”.</p>")
    when = datetime.fromtimestamp(gift["made"], timezone.utc).strftime("%d %B %Y").lstrip("0")
    return (
        "<h2>How to open this book</h2>"
        "<p>Write the words here, small or large, as you find them. The 25th is one that you "
        f'already have.</p><ol class="key">{lines}</ol>'
        "<p>What you have now is the key to a purse of Monero, which is money on the internet that "
        "needs no bank. If the person who gave you this book also gave you a reading link, open it "
        "and type the words there. Without a link, take any Monero wallet, for example Feather on "
        "a computer or Cake Wallet on a phone, choose “restore from seed” or “restore from "
        "keys/words”, and type the 25 words in order. If it asks when the wallet began, answer "
        f"{when}, or block height {gift['height']}. Then send the coins to a wallet of your own."
        f"</p>{ask}<p><b>Whoever has these words has the money.</b> Keep the book like a purse, and "
        "never type the words into a web page that you do not know.</p>")


def _title_page(gift: dict, book: dict) -> str:
    note = "".join(f"<p>{escape(line)}</p>" for line in gift["dedication"].split("\n") if line)
    giver = f'<p class="from">{escape(gift["from"])}</p>' if gift["from"] else ""
    to = f'<p class="to">For {escape(gift["to"])}</p>' if gift["to"] else ""
    return (f'<div class="title"><h1>{escape(book["title"])}</h1>'
            f'<p class="by">{escape(book["author"])}</p>{to}'
            f'<div class="note">{note}{giver}</div><p class="how">{how(gift)}</p></div>')


BOOK_CSS = """
body { font-family: serif; line-height: 1.5; margin: 0 4%; }
p { margin: 0; text-indent: 1.3em; } h1, h2, h3 { text-align: center; font-weight: normal; }
h2 { margin: 3em 0 2em; } h2 + p, .title p, .lost p, .leaf p { text-indent: 0; }
.leaf p { margin: .8em 0; } .verse { margin: 1em 0 1em 2.6em; text-indent: 0; }
.dot { font-style: normal; border-bottom: 2px dotted; }
.hole { display: inline-block; width: 4.5em; border-bottom: 1px solid; }
.lost { margin: 3em 0 1em; padding-top: 1em; border-top: 1px solid; page-break-inside: avoid; }
.lost li { margin: .8em 0; } .blank { font-size: .75em; font-style: italic; }
.title { text-align: center; } .title h1 { font-size: 2.2em; margin: 1.5em 0 .3em; }
.to { font-size: 1.3em; margin-top: 2em; } .note, .by, .from { font-style: italic; }
.note { margin: 1em 0 3em; } .how { border-top: 1px solid; padding-top: 1em; text-align: left; }
.key { columns: 2; column-gap: 3em; } .key li { border-bottom: 1px dotted; margin: .55em 0; min-height: 1.3em; }
"""


def epub(gift: dict, book: dict, cover: bytes) -> bytes:
    def page(title: str, body: str, kind: str = "") -> str:
        return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
                f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book["lang"]}" '
                f'lang="{book["lang"]}"><head><title>{escape(title)}</title>'
                f'<link rel="stylesheet" href="book.css"/></head>'
                f'<body class="{kind}">{body}</body></html>')

    names = [c["title"] or f"Part {n + 1}" for n, c in enumerate(book["chapters"])]
    pages = [("cover", "Cover", '<div style="text-align:center"><img src="cover.jpg" '
              'alt="Marbled cover" style="max-width:100%;max-height:100%"/></div>', ""),
             ("title", "Title", _title_page(gift, book), "")]
    for n, name in enumerate(names):
        pages.append((f"c{n}", name,
                      f"<h2>{escape(name)}</h2>{chapter(book, gift['finds'], n, True)}", ""))
    pages.append(("leaf", "How to open this book", _leaf(gift), "leaf"))
    code = f"hollowbook-{gift['id']}"
    changed = datetime.fromtimestamp(gift["made"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = "".join(f'<item id="{i}" href="{i}.xhtml" media-type="application/xhtml+xml"/>'
                    for i, *_ in pages)
    package = (
        '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" '
        'version="3.0" unique-identifier="id"><metadata '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:identifier id="id">{code}</dc:identifier><dc:title>{escape(book["title"])}'
        f'</dc:title><dc:creator>{escape(book["author"] or "Unknown")}</dc:creator>'
        f'<dc:language>{book["lang"]}</dc:language><dc:rights>{escape(book["source"])}</dc:rights>'
        f'<meta property="dcterms:modified">{changed}</meta>'
        '<meta name="cover" content="cover-image"/></metadata><manifest>'
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        '<item id="css" href="book.css" media-type="text/css"/><item id="cover-image" '
        f'href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>{items}</manifest>'
        '<spine toc="ncx">' + "".join(f'<itemref idref="{i}"/>' for i, *_ in pages)
        + "</spine></package>")
    nav = ('<nav xmlns:epub="http://www.idpf.org/2007/ops" epub:type="toc"><h2>Contents</h2><ol>'
           + "".join(f'<li><a href="{i}.xhtml">{escape(t)}</a></li>' for i, t, *_ in pages[1:])
           + "</ol></nav>")
    ncx = ('<?xml version="1.0" encoding="utf-8"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/"'
           f' version="2005-1"><head><meta name="dtb:uid" content="{code}"/></head><docTitle><text>'
           f'{escape(book["title"])}</text></docTitle><navMap>'
           + "".join(f'<navPoint id="n{k}" playOrder="{k}"><navLabel><text>{escape(t)}</text>'
                     f'</navLabel><content src="{i}.xhtml"/></navPoint>'
                     for k, (i, t, *_) in enumerate(pages[1:], 1)) + "</navMap></ncx>")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as box:
        box.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        box.writestr("META-INF/container.xml",
                     '<?xml version="1.0"?><container version="1.0" '
                     'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile '
                     'full-path="EPUB/content.opf" media-type="application/oebps-package+xml"/>'
                     "</rootfiles></container>")
        box.writestr("EPUB/content.opf", package)
        box.writestr("EPUB/nav.xhtml", page("Contents", nav))
        box.writestr("EPUB/toc.ncx", ncx)
        box.writestr("EPUB/book.css", BOOK_CSS)
        box.writestr("EPUB/cover.jpg", cover)
        for name, title, body, kind in pages:
            box.writestr(f"EPUB/{name}.xhtml", page(title, body, kind))
    return out.getvalue()


def printed(gift: dict, book: dict) -> str:
    """One long page that a browser prints as an A5 book."""
    body = _title_page(gift, book)
    for n, part in enumerate(book["chapters"]):
        body += (f"<section><h2>{escape(part['title'] or f'Part {n + 1}')}</h2>"
                 f"{chapter(book, gift['finds'], n, True)}</section>")
    return (f'<!DOCTYPE html><html lang="{book["lang"]}"><head><meta charset="utf-8"/>'
            '<meta name="viewport" content="width=device-width, initial-scale=1"/>'
            f"<title>{escape(book['title'])}</title><style>"
            "@font-face { font-family: Fell; src: url(/static/fell.ttf); }"
            "@font-face { font-family: Literata; src: url(/static/literata.ttf); }"
            f"{BOOK_CSS}"
            "@page { size: A5; margin: 17mm 15mm 19mm; } body { font: 10pt/1.5 Literata, serif; "
            "max-width: 118mm; margin: 0 auto; padding: 0 4mm; text-align: justify; hyphens: auto; "
            "} h1, h2, h3 { font-family: Fell, serif; } .title, section { break-after: page; } "
            ".leaf { break-after: auto; text-align: left; } .tip { font: 11pt/1.5 Literata; "
            "background: #123f49; color: #fff; padding: 1em 1.2em; margin: 1em 0; text-align: left; "
            "text-indent: 0; } .dot { border: 0; position: relative; } .dot::after { content: ''; "
            "position: absolute; left: calc(50% - 1px); bottom: -.1em; border: 1px solid; "
            "border-radius: 50%; } @media print { .tip { display: none; } body { padding: 0; } }"
            "</style></head><body>"
            '<p class="tip">Press Ctrl+P (or ⌘P) to print this as a small A5 book. This note is not '
            f'printed.</p>{body}<section class="leaf">{_leaf(gift)}'
            f"<p><small>{escape(book['source'])}</small></p></section></body></html>")
