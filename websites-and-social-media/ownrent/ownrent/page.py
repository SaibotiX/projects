"""What a page may be, and which versions of it are genuine.

The *terms* name the pens that may change the page, the hosts that may keep it, the rent, where the
coins go if every host drops it, and the hash of the first version. The hash of the terms is the
page's address, so none of that can be changed later, and a visitor can check a version with nothing
but the address: it must be signed by a pen that the terms name."""

import base64
import html
import json
import re

from .keys import digest, signed

KEEPERS, SIGNERS = 3, 2
LIMIT_BODY, LIMIT_TEXT, LIMIT_TITLE, LIMIT_PICTURE, LIMIT_PICTURES = 900_000, 40_000, 80, 150_000, 4
LIMIT_WORD = 80
MAGIC = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}


class NotAPage(Exception):
    """The message is for the person who sent it."""


def _content(says):
    title, text, pictures = says.get("title"), says.get("text"), says.get("pictures")
    if not isinstance(title, str) or not 3 <= len(title.strip()) <= LIMIT_TITLE or "\n" in title:
        raise NotAPage(f"Give the page a name of 3 to {LIMIT_TITLE} letters.")
    if not isinstance(text, str) or not text.strip() or len(text) > LIMIT_TEXT:
        raise NotAPage(f"The page needs some text, at most {LIMIT_TEXT:,} letters.")
    if not isinstance(pictures, list) or len(pictures) > LIMIT_PICTURES:
        raise NotAPage(f"A page holds at most {LIMIT_PICTURES} pictures.")
    for picture in pictures:
        if not isinstance(picture, dict) or set(picture) != {"alt", "type", "data"}:
            raise NotAPage("A picture is not in the right form.")
        if not isinstance(picture["alt"], str) or len(picture["alt"]) > 200:
            raise NotAPage("Describe each picture in at most 200 letters.")
        try:
            data = base64.b64decode(picture["data"], validate=True)
        except (ValueError, TypeError):
            raise NotAPage("A picture is damaged.") from None
        if picture["type"] not in MAGIC or not data.startswith(MAGIC[picture["type"]]) or len(data) > LIMIT_PICTURE:
            raise NotAPage(f"Pictures are PNG or JPEG, at most {LIMIT_PICTURE // 1000} kB each.")


def _object(text, limit):
    if not isinstance(text, str) or len(text.encode()) > limit:
        raise NotAPage("The page is too large.")
    try:
        says = json.loads(text)
    except ValueError:
        says = None
    if not isinstance(says, dict):
        raise NotAPage("This is not a page.")
    return says


def _keys(value, least, most):
    return (isinstance(value, list) and least <= len(value) <= most and len(set(map(str, value))) == len(value)
            and all(isinstance(k, str) and re.fullmatch("[0-9a-f]{64}", k) for k in value))


def terms(text):
    """(address of the page, its terms)"""
    says = _object(text, 4000)
    if set(says) != {"pens", "hosts", "rent", "heir", "made", "first"}:
        raise NotAPage("These are not the terms of a page.")
    if not _keys(says["pens"], 1, 9):
        raise NotAPage("A page needs one to nine pens.")
    if not _keys(says["hosts"], KEEPERS, 12):
        raise NotAPage(f"Choose at least {KEEPERS} hosts.")
    if type(says["rent"]) is not int or not 0 < says["rent"] < 10**15 or type(says["made"]) is not int:
        raise NotAPage("The rent is not a number.")
    if not _keys([says["first"]], 1, 1) or (says["heir"] is not None and not _keys([says["heir"]], 1, 1)):
        raise NotAPage("The terms name something that is not a page.")
    return digest(text), says


def version(page, agreed, body, by, sig):
    """A version of the page with this address and these terms."""
    says = _object(body, LIMIT_BODY)
    if by not in agreed["pens"]:
        raise NotAPage("That key is not one of this page's pens.")
    if not signed(by, body, sig):
        raise NotAPage("The signature does not fit the text.")
    if set(says) != {"page", "n", "before", "title", "text", "pictures"} or type(says["n"]) is not int or says["n"] < 1:
        raise NotAPage("This is not a version of a page.")
    if (digest(body) != agreed["first"]) if says["n"] == 1 else (says["page"] != page):
        raise NotAPage("This version belongs to another page.")
    _content(says)
    return says


def word(text):
    """A word left with a gift: text from a stranger, shown to strangers."""
    text = " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())
    if len(text) > LIMIT_WORD:
        raise NotAPage(f"Keep the word to {LIMIT_WORD} letters.")
    if re.search(r"https?:|www\.|://|@|\w\.[a-z]{2,}\b|\w{25,}|(\d[\s\-./()]*){7,}", text, re.I):
        raise NotAPage("No links, addresses or telephone numbers in the word, please.")
    return text


def blocks(text):
    """The few forms a text knows: '# heading', 'left | right', '[picture 1]', and paragraphs."""
    out, lines = [], []

    def flush():
        if lines:
            out.append(("p", " ".join(lines)))
            lines.clear()
    for line in map(str.strip, text.splitlines()):
        picture = re.fullmatch(r"\[picture (\d)\]", line)
        if not line:
            flush()
        elif line.startswith("# "):
            flush()
            out.append(("h", line[2:]))
        elif picture:
            flush()
            out.append(("i", int(picture[1])))
        elif " | " in line:
            flush()
            out.append(("r", line.split(" | ", 1)))
        else:
            lines.append(line)
    flush()
    return out


def plain(says):
    """The page as HTML without a script, for any browser."""
    parts, table = [f"<h1>{html.escape(says['title'])}</h1>"], False
    for kind, value in blocks(says["text"]):
        if (kind == "r") != table:
            table = not table
            parts.append("<table>" if table else "</table>")
        if kind == "r":
            parts.append(f"<tr><th>{html.escape(value[0])}</th><td>{html.escape(value[1])}</td></tr>")
        elif kind == "i":
            if 1 <= value <= len(says["pictures"]):
                p = says["pictures"][value - 1]
                parts.append(f'<img alt="{html.escape(p["alt"])}" src="data:{p["type"]};base64,{html.escape(p["data"])}">')
        else:
            tag = {"h": "h2", "p": "p"}[kind]
            parts.append(f"<{tag}>{html.escape(value)}</{tag}>")
    return "".join(parts) + ("</table>" if table else "")
