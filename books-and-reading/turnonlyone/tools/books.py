"""Turns plain texts of Project Gutenberg into web/books/<id>.json. Run once per change of the list:

    python3 tools/books.py <folder with <number>.txt files>

Each text begins at its first real sentence, so that no title page gives the book away.
"""
import json
import re
import sys
from pathlib import Path

# number: title, author, year of first publication, first words, words after the last page
BOOKS = {
    32: ("Herland", "Charlotte Perkins Gilman", 1915, "This is written from memory", None),
    35: ("The Time Machine", "H. G. Wells", 1895, "The Time Traveller (for so", None),
    43: ("Strange Case of Dr Jekyll and Mr Hyde", "Robert Louis Stevenson", 1886,
         "Mr. Utterson the lawyer", None),
    45: ("Anne of Green Gables", "L. M. Montgomery", 1908, "MRS. Rachel Lynde lived", None),
    113: ("The Secret Garden", "Frances Hodgson Burnett", 1911, "When Mary Lennox was sent", None),
    160: ("The Awakening", "Kate Chopin", 1899, "A green and yellow parrot", "BEYOND THE BAYOU"),
    209: ("The Turn of the Screw", "Henry James", 1898, "The story had held us", None),
    242: ("My Ántonia", "Willa Cather", 1918, "Last summer I happened", None),
    308: ("Three Men in a Boat", "Jerome K. Jerome", 1889, "There were four of us", None),
    558: ("The Thirty-Nine Steps", "John Buchan", 1915, "I returned from the City", None),
    974: ("The Secret Agent", "Joseph Conrad", 1907, "Mr Verloc, going out", None),
    1026: ("The Diary of a Nobody", "George and Weedon Grossmith", 1892, "My dear wife Carrie", None),
    1695: ("The Man Who Was Thursday", "G. K. Chesterton", 1908, "The suburb of Saffron Park", None),
    1874: ("The Railway Children", "E. Nesbit", 1906, "They were not railway children", None),
    2014: ("The Lodger", "Marie Belloc Lowndes", 1913, "Robert Bunting and Ellen", None),
    2360: ("The Riddle of the Sands", "Erskine Childers", 1903, "I have read of men who", None),
    2554: ("Crime and Punishment", "Fyodor Dostoevsky, in the English of Constance Garnett", 1914,
           "On an exceptionally hot evening", None),
    4517: ("Ethan Frome", "Edith Wharton", 1911, "I had the story, bit by bit", None),
    5164: ("The Beetle", "Richard Marsh", 1897, "‘No room!", None),
    5230: ("The Invisible Man", "H. G. Wells", 1897, "The stranger came early", None),
    10002: ("The House on the Borderland", "William Hope Hodgson", 1908,
            "Right away in the west", None),
    10007: ("Carmilla", "Joseph Sheridan Le Fanu", 1872, "In Styria, we",
            "Other books by J. Sheridan LeFanu"),
    16389: ("The Enchanted April", "Elizabeth von Arnim", 1922, "It began in a Woman", None),
}
HEADING = re.compile(r"(chapter|book|part|prologue|epilogue|introduction|conclusion)\b.{0,90}$|"
                     r"[IVXLC]+\.?$|[IVXLC]+\. .{1,80}$", re.I)


def paragraphs(text, first, after):
    text = text.replace("\r", "")
    body = text[re.search(r"\*\*\* ?START OF.*?\*\*\*", text, re.S).end():]
    body = body[:body.index("*** END OF")]
    start = body.index(first)
    body = body[start:]
    if after:
        body = body[:re.search(r"^\s*" + re.escape(after), body, re.M).start()]
    body = re.sub(r"\[Illustration[^\]]*\]|\[Transcriber[^\]]*\]", "", body, flags=re.I)
    out = []
    for block in re.split(r"\n\s*\n", body):
        lines = [" ".join(l.split()) for l in block.split("\n") if l.strip()]
        if not lines:
            continue
        verse = len(lines) > 1 and all(l.startswith("  ") for l in block.split("\n") if l.strip())
        p = ("\n" if verse else " ").join(lines)
        # An italic passage becomes italic words, so that a page can end inside it.
        p = re.sub(r"_([^_]+)_", lambda m: re.sub(r"[^ \n]+", r"_\g<0>_", m[1]), p)
        p = p.replace("--", "—")
        if re.fullmatch(r"\[?(the end|finis|end of text)\.?\]?", p.strip("_ "), re.I):
            continue
        heading = len(p) < 110 and (HEADING.match(p) or (p.isupper() and len(p) > 3))
        out.append("# " + p if heading and out else p)
    # The first word is set in capitals in some editions, which is a decoration of print.
    head, rest = out[0].split(" ", 1)
    out[0] = (head.capitalize() if len(head) > 2 and head.isupper() else head) + " " + rest
    return out


def main(folder):
    target = Path(__file__).parent.parent / "web" / "books"
    target.mkdir(parents=True, exist_ok=True)
    for number, (title, author, year, first, after) in BOOKS.items():
        text = (Path(folder) / f"{number}.txt").read_text(encoding="utf-8-sig")
        paras = paragraphs(text, first, after)
        book = {"id": number, "title": title, "author": author, "year": year, "paras": paras}
        (target / f"{number}.json").write_text(json.dumps(book, ensure_ascii=False), "utf-8")
        words = sum(len(p.split()) for p in paras)
        print(number, title, words, "|", paras[0][:50], "|", paras[-1][-60:])
    (target / "list.json").write_text(json.dumps(list(BOOKS)), "utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
