"""Nora, who does not exist. Her history is written into real files, a Firefox database, a Kindle
vocabulary and a ChatGPT export, and read back by the same code that reads anybody's.

After a sheet hangs, ten weeks can be let pass. What she looks up in them is decided here: things on
the sheet stay away, except two that she keeps looking up although they hang there."""

import json
import os
import random
import sqlite3

from . import sources, things

DAY = 86400
G = "https://www.google.com/search?q="
WIKI = "https://en.wikipedia.org/wiki/"
# wordings, page the search ends on, its title, days before today; days after today, stubborn
SEARCHES = [
    (["how long to boil an egg", "how long boil eggs", "boiled egg minutes", "how long to boil a egg"],
     WIKI + "Boiled_egg", "Boiled egg - Wikipedia",
     [702, 640, 561, 498, 402, 330, 221, 131, 24], [9, 41, 66], False),
    (["180 c to f", "350 f to c", "200 celsius to fahrenheit", "220 c in f", "180 c to f"],
     "", "", [688, 610, 517, 433, 371, 290, 188, 96, 60, 17], [6, 30, 58], False),
    (["1 cup in ml", "3/4 cup to ml", "how many ml in a cup", "2 cups in ml"],
     "", "", [655, 520, 377, 268, 140, 52], [12, 35, 61], True),
    (["python strftime month name", "strftime month name python", "python strftime month"],
     "https://docs.python.org/3/library/datetime.html", "datetime — Basic date and time types",
     [590, 541, 460, 381, 300, 214, 150, 88, 31], [5, 28, 50], False),
    (["git undo last commit keep changes", "undo last git commit keep changes"],
     "https://git-scm.com/docs/git-reset", "Git - git-reset Documentation",
     [540, 470, 361, 247, 163, 70, 12], [15, 47], False),
    (["affect or effect", "affect vs effect", "effect vs affect"],
     WIKI + "List_of_commonly_misused_English_words",
     "List of commonly misused English words - Wikipedia",
     [677, 604, 533, 420, 312, 230, 171, 109, 73, 38, 9], [8, 29, 55], True),
    (["a5 paper size mm", "size of a5 paper in mm"], WIKI + "ISO_216", "ISO 216 - Wikipedia",
     [480, 350, 205, 66], [40], False),
    (["how to tie a bowline", "bowline knot"], WIKI + "Bowline", "Bowline - Wikipedia",
     [700, 420, 338, 55], [64], False),
    (["am i drinking too much", "how much drinking is too much"], WIKI + "Alcohol_(drug)", "",
     [310, 255, 190, 121, 45], [20], False),
    (["weather porto tomorrow", "weather porto"], "https://www.ipma.pt/en/", "IPMA - Weather",
     [500, 410, 280, 199, 90, 33, 3], [10, 44], False),
    (["gmail"], "https://mail.google.com/mail/u/0/", "Inbox",
     list(range(700, 0, -9)), list(range(1, 70, 9)), False),
    (["night train lisbon porto", "porto apartment two nights", "porto what to see",
      "porto luggage storage", "porto francesinha best", "porto bridge walk"],
     "https://en.wikivoyage.org/wiki/Porto", "Porto – Travel guide at Wikivoyage",
     [92, 92, 91, 91, 91, 90, 90], [], False),
]
WORDS = [("devagar", "https://en.wiktionary.org/wiki/devagar", [410, 333, 240, 160, 95, 40], [22, 60])]
KINDLE = [
    ("countenance", [360, 322, 171, 80], [33], [
        "Bingley was good-looking and gentlemanlike: he had a pleasant countenance, and easy, "
        "unaffected manners.",
        "Nothing but concern for Elizabeth could enable Bingley to keep his countenance."]),
    ("felicity", [352, 300, 84], [], [
        "If the dispositions of the parties are ever so well known to each other, or ever so similar "
        "beforehand, it does not advance their felicity in the least."]),
    ("civility", [350], [], ["Collins allowed him to speak, replied with an air of distant civility."]),
]
CHATS = [
    (["what does chmod 644 mean", "chmod 644 meaning?"],
     "Each digit is a person: owner, group, everyone else.\n"
     "**chmod 644: the owner may read and write, everyone else may only read.**\n"
     "4 is read, 2 is write, 1 is run; add them up.",
     [330, 251, 142, 76, 20], [25, 57], False),
    (["which side does the fork go on", "which side does the fork go"],
     "The fork goes on the left, knife and spoon on the right, with the blade of the knife towards "
     "the plate.",
     [361, 260, 130, 8], [], False),
]


def write_files(folder, today, later, hung):
    """hung: signatures of what is on a sheet. later: how many days have passed since today."""
    dice = random.Random(9)

    def moments(wordings, past, future, stubborn):
        texts = [wordings[i % len(wordings)] for i in range(len(past) + len(future))]
        known = hung & {things.signature(sources.Event(0, "ask", w)) for w in wordings}
        for i, (text, d) in enumerate(zip(texts, [-p for p in past] + future)):
            hour = (dice.randrange(8, 21) - 12) * 3600 + dice.randrange(3600)
            if d <= 0 or (d <= later and (not known or (stubborn and i % 2 == 0))):
                yield today + d * DAY + (hour if d < 0 or d > 1 else 60), text

    visits = []
    for wordings, page, title, past, future, stubborn in SEARCHES:
        for t, text in moments(wordings, past, future, stubborn):
            visits.append((t, G + text.replace(" ", "+"), text + " - Google Search"))
            if page:
                visits.append((t + 40, page, title))
    for word, page, past, future in WORDS:
        gone = {"word " + word} & hung
        visits += [(today + d * DAY, page, word + " - Wiktionary")
                   for d in [-p for p in past] + [f for f in future if f <= later and not gone]]
    # An ordinary visit at the very end shows up to when this browser has been watched.
    visits.append((today + later * DAY, WIKI + "Main_Page", "Wikipedia"))
    with sqlite3.connect(os.path.join(folder, "places.sqlite")) as db:
        db.execute("create table moz_places (id integer primary key, url text, title text)")
        db.execute("create table moz_historyvisits (place_id int, visit_date int, visit_type int)")
        for i, (t, url, title) in enumerate(visits):
            db.execute("insert into moz_places values (?,?,?)", (i, url, title))
            db.execute("insert into moz_historyvisits values (?,?,1)", (i, int(t * 1e6)))
    db.close()

    with sqlite3.connect(os.path.join(folder, "vocab.db")) as db:
        db.execute("create table WORDS (id text, word text, stem text, lang text)")
        db.execute("create table LOOKUPS (word_key text, usage text, timestamp int)")
        for word, past, future, usages in KINDLE:
            db.execute("insert into WORDS values (?,?,?,'en')", (word, word, word))
            future = [] if "word " + word in hung else [f for f in future if f <= later]
            for i, d in enumerate([-p for p in past] + future):
                db.execute("insert into LOOKUPS values (?,?,?)",
                           (word, usages[i % len(usages)], int((today + d * DAY) * 1000)))
        db.execute("insert into WORDS values ('whence','whence','whence','en')")
        db.execute("insert into LOOKUPS values ('whence','',?)", (int((today + later * DAY) * 1000),))
    db.close()

    chats = []
    for wordings, answer, past, future, stubborn in CHATS + [(["thank you"], "", [], [later], True)]:
        for t, text in moments(wordings, past, future, stubborn):
            chats.append({"title": text, "mapping": {
                "a": {"children": ["b"], "message": {"author": {"role": "user"}, "create_time": t,
                                                     "content": {"parts": [text]}}},
                "b": {"children": [], "message": {"author": {"role": "assistant"}, "create_time": t,
                                                  "content": {"parts": [answer]}}}}})
    with open(os.path.join(folder, "conversations.json"), "w", encoding="utf-8") as f:
        json.dump(chats, f)
    return [os.path.join(folder, n) for n in ("places.sqlite", "vocab.db", "conversations.json")]
