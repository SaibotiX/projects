"""Books: the library on disk, texts people bring themselves, and where the words are in them."""

import io
import json
import re
import unicodedata
import zipfile
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

LIBRARY = Path(__file__).resolve().parent.parent / "library"
WORD = re.compile(r"[^\W\d_]+")
LONGEST_TEXT = 4_000_000

LANGUAGES = {"en": "English", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
             "nl": "Dutch", "pt": "Portuguese", "eo": "Esperanto"}
COMMON = {
    "en": "the and of to was he she that it with his her for said",
    "de": "der die das und nicht ich er sie ein war mit den zu ist",
    "fr": "le les des et est une dans que qui il elle pas vous du",
    "es": "el los las y que una por con no su del se lo era",
    "it": "il che di gli una non per con era si della è lo mi",
    "nl": "de het een en van ik niet dat zijn hij was op ze met",
    "pt": "o os as que não uma do da em um com para ele era",
    "eo": "la kaj ne mi estas en li ĝi ŝi de por tio estis al",
}


class BadBook(ValueError):
    """The text cannot be used; the message says why and what to do."""


def paragraphs(text: str) -> list[str]:
    """Blank lines part paragraphs. Verse and letters, set in from the margin, keep their lines."""
    found = []
    for block in re.split(r"\n\s*\n", unicodedata.normalize("NFC", text).replace("--", "—")):
        lines = [line for line in block.split("\n") if line.strip()]
        if not lines or re.match(r"\s*\[(Illustra|Picture|Abbildung)", lines[0]):
            continue
        if not WORD.search(block):
            continue
        if len(lines) > 1 and all(line.startswith("  ") for line in lines):
            found.append("\n".join(line.strip() for line in lines))
        else:
            found.append(" ".join(" ".join(lines).split()))
    return found


def _guess_language(text: str) -> str:
    words = [w.lower() for w in WORD.findall(text[:60_000])]
    return max(COMMON, key=lambda lang: sum(w in COMMON[lang].split() for w in words))


def _from_plain(text: str) -> list[dict]:
    heading = re.compile(
        r"^(?:(?:chapter|part|kapitel|teil|chapitre|partie|capítulo|capitolo|hoofdstuk)\b.{0,70}"
        r"|[IVXL]{1,7}(?:\.\s.{1,70}|\.)?|\d{1,3}\.?(?:\s.{1,70})?)$", re.I)
    chapters = [{"title": "", "paras": []}]
    for block in paragraphs(text):
        if heading.match(block):
            chapters.append({"title": block, "paras": []})
        else:
            chapters[-1]["paras"].append(block)
    return [c for c in chapters if c["paras"]]


class _PageText(HTMLParser):
    BLOCKS = {"p", "div", "li", "blockquote", "h1", "h2", "h3", "h4", "section", "body", "tr"}

    def __init__(self) -> None:
        super().__init__()
        self.title, self.paras, self._now, self._quiet, self._heading = "", [], "", 0, False

    def _end(self) -> None:
        text, self._now = " ".join(self._now.split()), ""
        if not text:
            return
        if self._heading and not self.paras:
            self.title = f"{self.title} {text}".strip()
        else:
            self.paras.append(text)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.BLOCKS:
            self._end()
        self._heading = tag in {"h1", "h2", "h3"} or (self._heading and tag not in self.BLOCKS)
        if tag in {"script", "style", "head"}:
            self._quiet += 1
        if tag == "br":
            self._now += " "

    def handle_endtag(self, tag: str) -> None:
        if tag in self.BLOCKS:
            self._end()
            self._heading = False
        if tag in {"script", "style", "head"}:
            self._quiet = max(0, self._quiet - 1)

    def handle_data(self, data: str) -> None:
        if not self._quiet:
            self._now += data.replace("_", " ")


def _from_epub(data: bytes) -> tuple[list[dict], str, str]:
    """Reads the pages in the order the book's own spine gives; nothing is written to disk."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as box:
            if sum(item.file_size for item in box.infolist()) > 200_000_000:
                raise BadBook("That EPUB unpacks to something far too large.")
            rootfile = re.search(rb'full-path="([^"]+)"', box.read("META-INF/container.xml"))
            root = rootfile[1].decode()
            raw = box.read(root)
            if b"<!ENTITY" in raw:
                raise BadBook("That EPUB is built in an unsafe way and was not opened.")
            package = ElementTree.fromstring(raw)
            names = {"o": "http://www.idpf.org/2007/opf", "d": "http://purl.org/dc/elements/1.1/"}
            pages = {i.get("id"): i.get("href") for i in package.iterfind(".//o:item", names)}
            chapters, total = [], 0
            for step in package.iterfind(".//o:itemref", names):
                inside = (Path(root).parent / pages[step.get("idref")]).as_posix()
                page = _PageText()
                page.feed(box.read(inside).decode("utf8", "replace"))
                page.close()
                page._end()
                total += sum(map(len, page.paras))
                if total > LONGEST_TEXT:
                    raise BadBook("That book is too long. Four million letters is the limit.")
                if page.paras:
                    chapters.append({"title": page.title[:120], "paras": page.paras})
            title = package.findtext(".//d:title", "", names)
            return chapters, title, package.findtext(".//d:creator", "", names)
    except (KeyError, TypeError, zipfile.BadZipFile, ElementTree.ParseError, NotImplementedError,
            RuntimeError):
        raise BadBook("That file could not be read as an EPUB. If the shop locked it (DRM), it "
                      "cannot be used; a plain text file always works.") from None


def bring(data: bytes, title: str, author: str, slug: str) -> dict:
    """Makes a book of a text somebody brings: an EPUB, or plain text."""
    if data[:2] == b"PK":
        chapters, own_title, own_author = _from_epub(data)
    else:
        try:
            text = data.decode("utf-8-sig").replace("\r\n", "\n")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace").replace("\r\n", "\n")
        if len(text) > LONGEST_TEXT:
            raise BadBook("That text is too long. Four million letters is the limit.")
        chapters, own_title, own_author = _from_plain(text), "", ""
    if not chapters:
        raise BadBook("There was no text in that file.")
    for chapter in chapters:
        chapter["title"] = unicodedata.normalize("NFC", chapter["title"])
        chapter["paras"] = [unicodedata.normalize("NFC", p) for p in chapter["paras"]]
    sample = " ".join(p for c in chapters for p in c["paras"][:40])
    return {"slug": slug, "title": (title or own_title or "An untitled book")[:120],
            "author": (author or own_author)[:120], "lang": _guess_language(sample),
            "blurb": "", "source": "Brought by the giver.", "chapters": chapters}


@lru_cache
def library() -> dict[str, dict]:
    shelf = {}
    story = (LIBRARY / "the-library-boat.txt").read_text(encoding="utf8")
    title, _, rest = story.partition("\n")
    shelf["library-boat"] = bring(rest.encode(), title, "Hollowbook", "library-boat") | {
        "blurb": "A yellow rowboat, a green book, and a girl who sees the dots.",
        "source": "Written for Hollowbook. Free to use for anything.",
    }
    for path in sorted(LIBRARY.glob("*.json")):
        book = json.loads(path.read_text(encoding="utf8"))
        shelf[book["slug"]] = book
    return shelf


def length(book: dict) -> int:
    return sum(len(p.split()) for c in book["chapters"] for p in c["paras"])
