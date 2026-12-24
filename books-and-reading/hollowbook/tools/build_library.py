"""Turns raw public-domain texts into the library: build_library.py <folder with <number>.txt files>.

The raw files are Project Gutenberg's plain-text editions, named by their number. Its name and
licence text are cut away, because the licence asks for that when a text is passed on alone.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from hollowbook.books import library, paragraphs  # noqa: E402
from hollowbook.cover import cover  # noqa: E402

ROMAN = r"[IVXL]+"
# slug, number, title, author, language, blurb, start (first chapter), end, chapter heading, tidy title
BOOKS = [
    ("alice", 11, "Alice’s Adventures in Wonderland", "Lewis Carroll", "en",
     "A white rabbit, a bad-tempered queen and a girl who asks questions.",
     r"\nCHAPTER I\.\nDown", r"\n\s*THE END", r"\nCHAPTER (?P<n>" + ROMAN + r")\.\n(?P<t>[^\n]+)\n"),
    ("treasure-island", 120, "Treasure Island", "Robert Louis Stevenson", "en",
     "A map, a mutiny and a cook with one leg.",
     r"\nI\nThe Old Sea-dog", None, r"\n(?P<n>" + ROMAN + r")\n(?P<t>[^\n]+)\n"),
    ("willows", 289, "The Wind in the Willows", "Kenneth Grahame", "en",
     "Messing about in boats with Mole, Rat, Badger and the dreadful Toad.",
     r"\nI\.\nTHE RIVER BANK", None, r"\n(?P<n>" + ROMAN + r")\.\n\s*(?P<t>[^\n]+)\n"),
    ("sherlock", 1661, "The Adventures of Sherlock Holmes", "Arthur Conan Doyle", "en",
     "Twelve cases for someone who notices small things.",
     r"\nI\. A SCANDAL IN BOHEMIA\n", None, r"\n(?P<n>" + ROMAN + r")\. (?P<t>[A-Z][^\n]+)\n"),
    ("happy-prince", 902, "The Happy Prince and Other Tales", "Oscar Wilde", "en",
     "Five fairy tales, one for each evening of a school week.",
     r"\nThe Happy Prince\.\n\n\n", None,
     r"\n(?P<n>)(?P<t>The (?:Happy Prince|Nightingale and the Rose|Selfish Giant|Devoted Friend|"
     r"Remarkable Rocket))\.\n\n"),
    ("karawane", 6638, "Die Karawane", "Wilhelm Hauff", "de",
     "Kalif Storch, der kleine Muck und ein Gespensterschiff, am Lagerfeuer erzählt.",
     r"\nMärchen als Almanach\n\nWilhelm", None,
     r"\n\n\n(?P<n>)(?P<t>Märchen als Almanach|Die Karawane|Kalif Storch|Die Geschichte [^\n]+|"
     r"Die Errettung Fatmes|Das Märchen vom falschen Prinzen)\n\n"),
    ("quatre-vingts-jours", 800, "Le tour du monde en quatre-vingts jours", "Jules Verne", "fr",
     "Un pari, un horaire et un domestique qui voulait une vie tranquille.",
     r"\nI\n\n[A-Z]", r"\n\s*FIN\b", r"\n(?P<n>" + ROMAN + r")\n\n(?P<t>[A-ZÀ-Ý][^a-zà-ÿ]+?)\n\n"),
    ("pinocchio", 52484, "Le avventure di Pinocchio", "Carlo Collodi", "it",
     "Un pezzo di legno che dice bugie e vuole diventare un ragazzo.",
     r"\nI\.\n", r"\n\s*FINE\.", r"\n(?P<n>" + ROMAN + r")\.\n\n(?P<t>(?:[^\n]+\n)+)\n"),
    ("quijote", 2000, "Don Quijote: los molinos de viento", "Miguel de Cervantes", "es",
     "La primera salida del caballero, hasta los gigantes que eran molinos.",
     r"\nCapítulo primero\. Que trata", r"\nCapítulo IX\.",
     r"\nCapítulo (?P<n>primero|" + ROMAN + r")\. (?P<t>(?:[^\n]+\n)+)"),
]


def sentence_case(title: str) -> str:
    title = " ".join(title.split()).strip(" .")
    if title.isupper():
        title = title.title() if len(title) < 45 else title.capitalize()
        title = title.replace("’S", "’s").replace(" And ", " and ").replace(" Of ", " of ")
        title = title.replace(" The ", " the ").replace(" In ", " in ").replace(" At ", " at ")
        for name in ("Phileas Fogg", "Passepartout", "Fix", "Inde", "Japon"):
            title = re.sub(rf"\b{name}\b", name, title, flags=re.I)
    return title


def build(raw: Path, spec: tuple) -> dict:
    slug, number, title, author, lang, blurb, start, end, heading = spec
    text = (raw / f"{number}.txt").read_text(encoding="utf8").replace("\r", "")
    text = text[text.index("\n", text.index("*** START")) : text.index("*** END")]
    text = re.sub(r"\nPART [A-Z]+--[^\n]+", "", text)
    text = text[re.search(start, text).start() :]
    if end:
        text = text[: re.search(end, text).start()]
    marks = list(re.finditer(heading, text))
    chapters = []
    for mark, after in zip(marks, [*marks[1:], None]):
        body = text[mark.end() : after.start() if after else len(text)]
        name = sentence_case(mark["t"])
        numeral = {"primero": "I"}.get(mark["n"], mark["n"])
        chapters.append({"title": f"{numeral}. {name}" if numeral else name,
                         "paras": paragraphs(body)})
    return {"slug": slug, "title": title, "author": author, "lang": lang, "blurb": blurb,
            "source": f"Public domain. Text from Project Gutenberg’s ebook {number}, "
                      "with its wrapping removed.",
            "chapters": chapters}


if __name__ == "__main__":
    for spec in BOOKS:
        book = build(Path(sys.argv[1]), spec)
        target = HERE / "library" / f"{book['slug']}.json"
        target.write_text(json.dumps(book, ensure_ascii=False, indent=0), encoding="utf8")
        words = sum(len(p.split()) for c in book["chapters"] for p in c["paras"])
        print(book["slug"], len(book["chapters"]), "chapters", words, "words")
    (HERE / "library" / "covers").mkdir(exist_ok=True)
    for slug, book in library().items():
        (HERE / "library" / "covers" / f"{slug}.jpg").write_bytes(
            cover(slug, book["title"], book["author"]))
