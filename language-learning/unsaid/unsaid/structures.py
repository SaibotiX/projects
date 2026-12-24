"""What counts as a structure of English, defined over a Universal Dependencies parse.

A structure is a name, a plain description, and a test that finds its heads in one sentence. The same
parser and the same tests read natives and learners, so a blind spot of the parser lowers both sides.
"""

from dataclasses import dataclass, field
from typing import Callable

MODALS = {"can", "could", "may", "might", "must", "shall", "should", "will", "would", "'ll", "'d"}
# Who a text is about decides these, not what its writer can say.
PERSONAL = {"me", "my", "mine", "we", "us", "our", "ours", "you", "your", "yours", "he", "him", "his",
            "she", "her", "hers", "it", "its", "they", "them", "their", "theirs"}
WORD_CLASSES = {"ADP", "SCONJ", "CCONJ", "ADV", "PRON", "DET", "AUX", "PART"}


@dataclass
class Token:
    id: int
    form: str
    lemma: str
    upos: str
    xpos: str
    feats: dict
    head: int
    deprel: str


@dataclass
class Sentence:
    text: str
    tokens: list
    children: dict = field(default_factory=dict)

    def __post_init__(self):
        for t in self.tokens:
            self.children.setdefault(t.head, []).append(t)
        self.by_id = {t.id: t for t in self.tokens}

    def kids(self, t, *rels):
        return [k for k in self.children.get(t.id, []) if not rels or k.deprel in rels]

    def words(self):
        return [t for t in self.tokens if t.upos not in ("PUNCT", "SYM")]


@dataclass(frozen=True)
class Structure:
    id: str
    about: str
    find: Callable
    parent: str = ""


STRUCTURES: dict[str, Structure] = {}


def structure(id, about, parent=""):
    def keep(find):
        STRUCTURES[id] = Structure(id, about, find, parent)
        return find
    return keep


def each(id, about, test, parent=""):
    """Registers a structure whose test looks at one token at a time."""
    STRUCTURES[id] = Structure(id, about, lambda s: [t for t in s.tokens if test(s, t)], parent)


# The verb group: every tense and mood of English is a chain of auxiliaries and a last verb form.

def aux(s, t):
    return s.kids(t, "aux", "aux:pass")


def low(t):
    return t.form.lower().replace("’", "'")


def is_have(t):
    return t.lemma == "have" or low(t) in ("'ve", "ve")


def is_past_have(t):
    return is_have(t) and (low(t) == "had" or t.xpos == "VBD")


def modal(t):
    return t.xpos == "MD" or low(t) in MODALS


def perfect(s, t):
    """The 'have' of a perfect, when no modal stands before it."""
    group = aux(s, t)
    if any(modal(a) and low(a) != "'d" for a in group):
        return None
    if t.xpos not in ("VBN", "VBG", "VBD") and not s.kids(t, "cop"):
        return None
    return next((a for a in group if is_have(a)), None)


def progressive(s, t):
    return t.xpos == "VBG" and next((a for a in aux(s, t) if a.lemma == "be" and low(a) != "been"),
                                    None)


def subordinate_word(s, t, *forms):
    return any(low(k) in forms for k in s.kids(t, "mark", "advmod", "case", "obl", "obj", "nsubj"))


def past_like(s, t):
    group = aux(s, t) + s.kids(t, "cop")
    if any(modal(a) for a in group):
        return False
    return t.xpos == "VBD" or any(a.xpos == "VBD" or low(a) in ("were", "was", "had", "did")
                                  for a in group)


def if_clauses(s, head):
    return [c for c in s.kids(head, "advcl") if subordinate_word(s, c, "if")]


each("past-simple", "past simple: I went, she was",
     lambda s, t: t.xpos == "VBD" and t.deprel not in ("aux", "aux:pass"))
each("present-progressive", "present progressive: I am waiting",
     lambda s, t: (a := progressive(s, t)) and a.xpos in ("VBP", "VBZ")
     and not (low(t) == "going" and s.kids(t, "xcomp")))
each("past-progressive", "past progressive: I was waiting when it happened",
     lambda s, t: (a := progressive(s, t)) and a.xpos == "VBD")
each("perfect", "any perfect tense: have done, had done",
     lambda s, t: perfect(s, t) is not None)
each("present-perfect", "present perfect: I have never seen it",
     lambda s, t: (a := perfect(s, t)) and not is_past_have(a) and low(a) != "'d", "perfect")
each("past-perfect", "past perfect: she had already left",
     lambda s, t: (a := perfect(s, t)) and is_past_have(a), "perfect")
each("perfect-progressive", "perfect progressive: I have been living here for years",
     lambda s, t: perfect(s, t) and t.xpos == "VBG" and any(low(a) == "been" for a in aux(s, t)),
     "perfect")
each("will", "future or willingness with will: I'll call you",
     lambda s, t: t.xpos == "MD" and low(t) in ("will", "'ll", "wo", "ll"))
each("going-to", "future with going to: I'm going to try",
     lambda s, t: low(t) in ("going", "gon") and any(k.upos in ("VERB", "NOUN", "ADJ", "AUX")
                                                     for k in s.kids(t, "xcomp")))
each("would", "would: I would like, he would say",
     lambda s, t: t.xpos == "MD" and low(t) in ("would", "'d"))
each("could", "could: we could try", lambda s, t: t.xpos == "MD" and low(t) == "could")
each("should", "should: you should ask", lambda s, t: t.xpos == "MD" and low(t) == "should")
each("may-might", "may or might: it might rain",
     lambda s, t: t.xpos == "MD" and low(t) in ("may", "might"))
each("modal-perfect", "modal plus perfect: you should have told me, it must have been him",
     lambda s, t: any(modal(a) for a in aux(s, t)) and any(is_have(a) for a in aux(s, t)))
each("have-to", "obligation with have to: I have to go",
     lambda s, t: t.lemma == "have" and t.upos == "VERB"
     and any(subordinate_word(s, k, "to") for k in s.kids(t, "xcomp")))
each("used-to", "past habit with used to: we used to live there",
     lambda s, t: low(t) == "used" and t.xpos in ("VBD", "VBN") and not aux(s, t)
     and not s.kids(t, "nsubj:pass", "cop") and any(subordinate_word(s, k, "to") for k in s.kids(t, "xcomp")))
each("passive", "passive: it was built in 1900, I got fired",
     lambda s, t: bool(s.kids(t, "aux:pass")) or t.xpos == "VBN"
     and any(k.lemma == "be" for k in s.kids(t, "aux", "cop")))
each("negation", "negated verb: I don't know",
     lambda s, t: low(t) in ("not", "n't", "nt") and t.upos == "PART")
each("do-emphasis", "do for emphasis: I do like it",
     lambda s, t: t.xpos == "VB" and any(a.lemma == "do" for a in aux(s, t))
     and not any(low(k) in ("not", "n't", "nt", "never") for k in s.kids(t))
     and not any(k.xpos in ("WP", "WRB", "WDT") for k in s.kids(t))
     and not s.text.rstrip().endswith("?"))
each("imperative", "imperative: try it, don't worry",
     lambda s, t: t.xpos == "VB" and t.feats.get("Mood") == "Imp")

# Clauses inside clauses.

RELATIVE = {"who", "whom", "whose", "which", "that", "where", "when", "why"}


# The parser takes "Yesterday we had lunch" for a noun with a relative clause.
TIMES = {"yesterday", "today", "tomorrow", "tonight", "monday", "tuesday", "wednesday", "thursday",
         "friday", "saturday", "sunday"}


def relative(s, t):
    return t.deprel == "acl:relcl" and not (
        low(s.by_id[t.head]) in TIMES and relative_word(s, t) is None)


def relative_word(s, t):
    stack, inside = [t], []
    while stack:
        node = stack.pop()
        for k in s.kids(node):
            if k.deprel in ("advcl", "acl:relcl", "ccomp", "conj", "parataxis"):
                continue
            inside.append(k)
            stack.append(k)
    return next((k for k in inside if low(k) in RELATIVE and k.xpos in ("WP", "WDT", "WP$", "WRB")),
                None)


each("relative-clause", "relative clause: the man who called, a place I like",
     relative)
each("relative-without-pronoun", "relative clause with no pronoun: the book I bought",
     lambda s, t: relative(s, t) and relative_word(s, t) is None, "relative-clause")
each("relative-which-who", "relative clause opened by who or which",
     lambda s, t: relative(s, t) and (r := relative_word(s, t)) is not None
     and low(r) in ("who", "which", "whom", "whose"), "relative-clause")
each("relative-where", "relative clause of place or time: the town where I grew up",
     lambda s, t: relative(s, t) and (r := relative_word(s, t)) is not None
     and low(r) in ("where", "when", "why"), "relative-clause")
each("if-clause", "condition with if: if it rains, we stay",
     lambda s, t: t.deprel == "advcl" and subordinate_word(s, t, "if"))
each("unreal-if", "unreal condition: if I had time, I would come",
     lambda s, t: any(low(a) in ("would", "'d", "could", "might") for a in aux(s, t))
     and any(past_like(s, c) for c in if_clauses(s, t)), "if-clause")
each("because-clause", "reason with because",
     lambda s, t: t.deprel == "advcl" and subordinate_word(s, t, "because", "cause", "'cause"))
each("concession-clause", "concession: although, though, even though, while",
     lambda s, t: t.deprel == "advcl" and subordinate_word(s, t, "although", "though", "whereas"))
each("when-clause", "time clause with when or while",
     lambda s, t: t.deprel == "advcl" and subordinate_word(s, t, "when", "while", "whenever"))
each("time-clause", "time clause with before, after, until, since, once",
     lambda s, t: t.deprel == "advcl"
     and subordinate_word(s, t, "before", "after", "until", "till", "since", "once"))
each("that-clause", "reported thought or speech with that: I think that it works",
     lambda s, t: t.deprel == "ccomp" and subordinate_word(s, t, "that"))
each("bare-that-clause", "the same without that: I think it works",
     lambda s, t: t.deprel == "ccomp" and s.by_id.get(t.head) and s.by_id[t.head].id < t.id
     and not s.kids(t, "mark") and any(k.deprel.startswith("nsubj") for k in s.kids(t))
     and not any(k.xpos in ("WP", "WRB", "WDT") for k in s.kids(t)))
each("question-inside-sentence", "question inside a sentence: I don't know what he wants",
     lambda s, t: t.deprel == "ccomp" and not s.kids(t, "mark")
     and any(k.xpos in ("WP", "WRB", "WDT") and k.id < t.id for k in s.kids(t)))
each("whether-clause", "open question inside a sentence: I wonder if, whether it works",
     lambda s, t: t.deprel == "ccomp" and subordinate_word(s, t, "if", "whether"))
each("purpose-infinitive", "purpose with to: I called to ask",
     lambda s, t: t.deprel == "advcl" and t.xpos == "VB" and subordinate_word(s, t, "to"))
each("noun-infinitive", "noun plus infinitive: something to eat, time to go",
     lambda s, t: t.deprel == "acl" and t.xpos == "VB")
each("verb-object-infinitive", "verb, person, infinitive: I want you to stay",
     lambda s, t: t.deprel in ("xcomp", "ccomp") and t.xpos == "VB"
     and subordinate_word(s, t, "to") and s.by_id.get(t.head)
     and any(k.id < t.id for k in s.kids(s.by_id[t.head], "obj", "iobj")))
each("make-let-do", "make, let, help or have someone do: it made me laugh",
     lambda s, t: t.xpos == "VB" and t.deprel in ("xcomp", "ccomp") and s.by_id.get(t.head)
     and s.by_id[t.head].lemma in ("make", "let", "help", "have", "see", "hear", "watch")
     and not s.kids(t, "mark"))
each("verb-ing", "verb plus -ing: I enjoy reading, keep trying",
     lambda s, t: t.deprel in ("xcomp", "ccomp") and t.xpos == "VBG" and not aux(s, t))
each("preposition-ing", "preposition plus -ing: thanks for coming, without asking",
     lambda s, t: t.xpos == "VBG" and t.deprel in ("advcl", "acl") and bool(s.kids(t, "mark")))
each("ing-clause", "-ing clause with no linking word: he sat there reading",
     lambda s, t: t.xpos == "VBG" and t.deprel == "advcl" and not s.kids(t, "mark", "advmod")
     and not aux(s, t))
each("reduced-clause", "participle after a noun: people living here, a car made in Italy",
     lambda s, t: t.xpos in ("VBG", "VBN") and t.deprel == "acl" and not s.kids(t, "mark"))
each("ing-subject", "-ing form or clause as subject: living alone is hard",
     lambda s, t: t.deprel in ("csubj", "csubj:pass") and t.xpos == "VBG")

# Around the noun, comparison, and ways to arrange a sentence.

each("there-is", "existence with there: there are two of them", lambda s, t: t.xpos == "EX")
each("it-is-to", "it as placeholder: it's hard to say, it seems that",
     lambda s, t: low(t) == "it" and t.deprel == "expl")
each("comparative", "comparative: better, more useful",
     lambda s, t: t.xpos in ("JJR", "RBR"))
each("than-clause", "comparison with than: taller than me",
     lambda s, t: low(t) == "than", "comparative")
each("superlative", "superlative: the best, most useful", lambda s, t: t.xpos in ("JJS", "RBS"))
each("possessive-s", "possessive 's: my sister's car", lambda s, t: t.xpos == "POS")
each("reflexive", "reflexive pronoun: myself, themselves",
     lambda s, t: t.upos == "PRON" and low(t).endswith(("self", "selves")))
each("one-ones", "one or ones for a noun: the red one",
     lambda s, t: low(t) in ("one", "ones") and t.xpos in ("NN", "NNS"))
each("indefinite-article", "a or an", lambda s, t: low(t) in ("a", "an") and t.upos == "DET")
each("definite-article", "the", lambda s, t: low(t) == "the" and t.upos == "DET")
each("phrasal-verb", "phrasal verb: find out, give up",
     lambda s, t: t.deprel == "compound:prt")
each("two-objects", "verb with two objects: give me the book",
     lambda s, t: t.deprel == "iobj")
each("question", "question",
     lambda s, t: t.head == 0 and s.text.rstrip().endswith("?"))
each("wh-question", "question with a question word",
     lambda s, t: t.head == 0 and s.text.rstrip().endswith("?")
     and any(k.xpos in ("WP", "WRB", "WDT") for k in s.tokens[:3]), "question")
each("stranded-preposition", "preposition left at the end: someone to talk to, what it's about",
     lambda s, t: t.upos == "ADP" and t.deprel in ("obl", "nmod", "case") and t.id > 1
     and (t.id == s.tokens[-1].id or (nxt := s.by_id.get(t.id + 1)) is not None
          and nxt.upos == "PUNCT" and nxt.form in ".,?!;"))


def find(sentence):
    """Structures and small words in one sentence, as {id: [Token, ...]}."""
    found = {}
    for one in STRUCTURES.values():
        hits = one.find(sentence)
        if hits:
            found[one.id] = hits
    for t in sentence.tokens:
        word = low(t)
        if t.upos in WORD_CLASSES and word.isalpha() and len(word) > 1 and word not in PERSONAL:
            found.setdefault("word:" + word, []).append(t)
    return found
