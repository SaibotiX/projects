"""Builds soundlaw/words.tsv from the published data sets. Usage: make_list.py <folder of downloads>

Expects <name>.tsv of lingpy/supervised-reconstruction-paper and wikihan-ipa.tsv of cmu-llab/wikihan.
"""
import csv
import hashlib
import re
import sys
import unicodedata
from pathlib import Path

MOST = 2500     # pairs in a book; which ones is decided by a hash, not by us
TONE = re.compile(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+$")
SETS = [        # file, family, ancestor, daughters in the order in which they may cite each other
    ("meloniromance", "romance", "Latin", "Italian Spanish Portuguese French Romanian"),
    ("hillburmish", "burmish", "ProtoBurmish", "OldBurmese Rangoon AchangLongchuan Xiandao Lashi Atsi Bola Maru"),
    ("wangbai", "bai", "ProtoBai", "Jinxing Dashi Zhoucheng Jinman Tuoluo Gongxing Enqi Ega Mazhelong"),
    ("yanglalo", "lalo", "ProtoLalo", "Qingyun Diaocao Shuizhuping Yijiacun Xuzhang Yangliu Mangdi"),
    ("carvalhopurus", "purus", "ProtoPurus", "Yine Inapari Apurina"),
]
HAN = "Cantonese Hakka Gan Mandarin Jin Xiang Wu Hokkien"


def sound(token):
    """Data sets write "found/standard". Tones keep what was found, all else takes the standard."""
    if "/" in token and len(token) > 1:
        found, standard = token.split("/", 1)
        return found if TONE.match(standard) and not found.isdigit() else standard
    return token


def segment(word):
    """Cuts a word in IPA into sounds: a letter with its marks, two letters under a tie, a tone."""
    out, tied = [], False
    for c in unicodedata.normalize("NFD", word):
        tone = c in "˥˦˧˨˩"
        if out and (tied or unicodedata.combining(c) or c in "ːʰʷʲˠˤ" or tone and out[-1][-1] in "˥˦˧˨˩"):
            out[-1] += c
        else:
            out.append(c)
        tied = unicodedata.name(c).startswith("COMBINING DOUBLE INVERTED")
    return " ".join(out)


def morphemes(row):
    parts = " ".join(row["TOKENS"].split()).split(" + ")
    ids = row["COGIDS"].split()
    if len(parts) == len(ids):
        for part, i in zip(parts, ids):
            yield i, " ".join(sound(t) for t in part.split() if t not in "+_-")


def book(out, key, family, ancestor, daughter, pairs):
    pairs = sorted(set(pairs), key=lambda p: hashlib.sha256("\t".join([key, *p[:2]]).encode()).digest())
    seen, kept = set(), []
    for old, new, meaning in pairs:
        if (old, new) not in seen and old and new:
            seen.add((old, new))
            kept.append((old, new, meaning))
    out.append(f"= {key}\t{family}\t{ancestor}\t{daughter}")
    out += ["\t".join(p) for p in kept[:MOST]]
    print(key, len(kept), file=sys.stderr)


def main(folder):
    out = []
    for name, family, ancestor, daughters in SETS:
        old, new = {}, {}
        for row in csv.DictReader(open(folder / f"{name}.tsv", encoding="utf-8"), delimiter="\t"):
            meaning = "" if row["CONCEPT"].startswith("concept_") else row["CONCEPT"].replace("\t", " ")
            for i, form in morphemes(row):
                if row["DOCULECT"] == ancestor:
                    old.setdefault(i, (form, meaning))
                else:
                    new.setdefault(row["DOCULECT"], []).append((i, form, meaning))
        for d in daughters.split():
            pairs = [(old[i][0], form, meaning or old[i][1]) for i, form, meaning in new[d] if i in old]
            book(out, f"{family}-{d.lower()}", family, re.sub(r"(?<=[a-z])(?=[A-Z])", "-", ancestor), d, pairs)
    rows = list(csv.DictReader(open(folder / "wikihan-ipa.tsv", encoding="utf-8"), delimiter="\t"))
    for d in HAN.split():
        pairs = []
        for row in rows:
            old, new = (re.split(r"[/,]", row[c] or "")[0].strip() for c in ("Middle Chinese (Baxter and Sagart 2014)", d))
            if old not in ("", "-") and new not in ("", "-"):
                pairs.append((segment(old), segment(new), row["Character"]))
        book(out, f"chinese-{d.lower()}", "chinese", "Middle-Chinese", d, pairs)
    Path(__file__).parent.parent.joinpath("soundlaw", "words.tsv").write_text(
        unicodedata.normalize("NFD", "\n".join(out)) + "\n", encoding="utf-8")


main(Path(sys.argv[1]))
