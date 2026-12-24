"""The words of the game with their definitions from Webster's dictionary of 1913, wording unchanged."""

import re
from pathlib import Path

LITTLE = set("a an the of in on or and to by for with from is are was be been being which that it its "
             "who has have had as at into upon any some such other one what each where when whose this one's "
             "another's own so if than would may there their them it's his her in-to very being both either".split())
ALSO = {"plough": {"plow"}, "rumor": {"rumour"}, "dice": {"die"}}


def big_words(text):
    """The words that can be cut. The little ones fall off by themselves, and so does a repeated one."""
    out = []
    for word in re.findall(r"[a-z'-]+", text.lower()):
        if word not in LITTLE and word not in out:
            out.append(word)
    return out


HOW = set("bold brittle clever clumsy cruel faint familiar generous gentle gloomy greedy humble lazy polite rare rude "
          "shallow slippery sly stubborn sudden timid".split())


def kind(word):
    """The one thing a stranger is told besides the strip."""
    return "an adjective" if word in HOW else "a verb" if CARDS[word].startswith("To ") else "a noun"


def load():
    lines = (Path(__file__).parent / "cards.txt").read_text().splitlines()
    return {word: text for word, _, text in (line.partition("|") for line in lines)}


CARDS = load()


def same(guess, word):
    """Whether a guess is the word: a plural, an article or an ending does not matter, another word does."""
    guess = re.sub(r"^(a|an|the|to) ", "", guess.strip().lower())
    forms = {word} | ALSO.get(word, set())
    return any(guess in (f, f + "s", f + "es", f + "ing", f + "ed", f + f[-1] + "ing") or guess + "s" == f for f in forms)
