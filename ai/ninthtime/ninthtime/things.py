"""Finds, among all events, the things somebody forgets: asked, left alone, and asked again.

What counts is not how often but how often after a pause. Eight searches in one afternoon are a
project; eight searches over two years are something that will not stay in the head."""

import datetime
import hashlib
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from urllib.parse import parse_qsl, urlencode, urlsplit

from . import measures

PAUSE = 6          # days without asking, after which asking again means it was forgotten
RETURNS = 2        # returns after a pause that make a thing (a page needs one more)
LANDING = 15 * 60  # seconds after a search in which an opened page can be its answer
PATIENCE = 21      # days a sheet must hang before silence means anything

STOP = set("""how what when where which who why is are was were be do does did the a an to for of in
on at by with from my your i you it its and or can could should would will much many long there this
that these s t me get wie was wann wo wer warum ist sind der die das den dem ein eine einen zu zum zur
fur von vom im am auf mit und oder man kann viel viele lange ich mein que como cuando donde el la los
las un una de del y en para es por le les des du et est quoi comment quand o os as um uma e do da no
na com qual""".split())
CHANGES = re.compile(r"\b(weather|forecast|wetter|news|nachrichten|score|scores|results?|ergebnis\w*|"
                     r"today|tonight|tomorrow|heute|morgen|traffic|stau|price of|share price|kurs|"
                     r"aktie\w*|stock price|exchange rate|bitcoin|btc|xmr|lottozahlen|tiempo|"
                     r"m[ée]t[ée]o|(?:usd|eur|gbp|chf|jpy) (?:to |in |nach )?(?:usd|eur|gbp|chf|jpy))\b",
                     re.I)
COVER = re.compile(r"pregnan|abortion|miscarr|fertil|depress|suicid|self.?harm|anxiety|panic attack|"
                   r"alcohol|drinking|drunk|addict|rehab|overdos|divorc|affair|cheat(ing|ed) on|"
                   r"\bsex|porn|\bstd\b|\bsti\b|\bhiv\b|herpes|erect|\bdebt|bankrupt|payday|evict|"
                   r"lawyer|arrest|symptom|cancer|tumou?r|\brash\b|medicat|dosage|\bmg\b|therap|"
                   r"abus|bipolar|adhd|schwanger|abtreib|selbstmord|alkohol|s[uü]chtig|scheidung|"
                   r"schulden|insolvenz|anwalt|krebs|ausschlag|tablette|psych|\bgay\b|\blesbian\b|"
                   r"\btrans(gender)?\b|h[aä]morrh|hemorrh|\bwarts?\b|\bwarze|suicidio|embaraz|enceinte", re.I)
APPS = re.compile(r"(^|\.)(facebook|instagram|twitter|x|tiktok|reddit|youtube|netflix|spotify|twitch|"
                  r"linkedin|whatsapp|discord|slack|pinterest|amazon|ebay|paypal|live|office|outlook|"
                  r"gmail|chatgpt|openai|claude|zoom|notion|trello|bsky|mastodon|booking|airbnb|"
                  r"pornhub|xvideos|xhamster|xnxx|onlyfans)\.[a-z.]+$|^(mail|accounts?|login|signin|"
                  r"calendar|drive|meet|maps|photos|web|app|my|cloud|auth|sso|id)\.|^docs\.google\.")
DOORS = re.compile(r"/(login|signin|sign-in|logout|cart|checkout|account|auth|oauth|admin|settings|"
                   r"inbox|dashboard|search|feed)\b", re.I)


def tokens(text):
    flat = "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))
    return [_stem(w) for w in re.findall(r"[\w+#]+", flat) if w not in STOP]


def _stem(word):
    if len(word) == 4 and word[-1] == "s" and word[-2] != "s":
        return word[:-1]
    if len(word) > 4 and word.isalpha():
        for end in ("ing", "ed", "es", "s", "en", "e"):
            if word.endswith(end) and len(word) - len(end) >= 3:
                return word[:-len(end)]
    return word


def signature(event):
    if event.kind == "page":
        return "page " + address(event.url)
    if event.kind == "word":
        return "word " + " ".join(event.text.casefold().split())
    found = measures.parse(event.text)
    if found:
        return "measure " + " ".join(sorted(found[:2]))
    words = sorted(set(tokens(event.text)))
    return "ask " + " ".join(words) if words else ""


def address(url):
    parts = urlsplit(url)
    kept = [(k, v) for k, v in parse_qsl(parts.query)
            if not re.match(r"utm_|fbclid|gclid|ref$|source$|hl$", k)]
    host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    return host + parts.path.rstrip("/") + ("?" + urlencode(kept) if kept else "")


def day(t):
    return datetime.date.fromtimestamp(t).toordinal()


class Thing:
    def __init__(self, kind):
        self.kind = kind
        self.events = []
        self.sigs = set()
        self.landings = Counter()

    def absorb(self, other):
        self.events += other.events
        self.sigs |= other.sigs
        self.landings += other.landings

    @property
    def id(self):
        return hashlib.sha1(min(self.sigs).encode()).hexdigest()[:12]

    @property
    def days(self):
        return sorted({day(e.t) for e in self.events})

    @property
    def returns(self):
        return sum(b - a >= PAUSE for a, b in zip(self.days, self.days[1:]))

    @property
    def gap(self):
        """The usual pause, in days, between forgetting and asking again."""
        pauses = [b - a for a, b in zip(self.days, self.days[1:]) if b - a >= PAUSE]
        return statistics.median(pauses) if pauses else 0

    @property
    def label(self):
        counts = Counter(e.text for e in self.events)
        latest = {e.text: e.t for e in self.events}
        return max(counts, key=lambda s: (counts[s], latest[s])) or address(self.events[-1].url)

    @property
    def page(self):
        """The page the searching ended on most often."""
        if self.landings:
            return self.landings.most_common(1)[0][0]
        return next((e.url for e in reversed(self.events) if e.url and e.kind != "search"), "")

    @property
    def covered(self):
        return any(COVER.search(e.text) for e in self.events)

    @property
    def group(self):
        if self.kind == "ask" and any(CHANGES.search(e.text) for e in self.events):
            return "changes"
        return {"ask": "questions", "measure": "measures", "word": "words", "page": "pages"}[self.kind]

    def forgotten(self):
        need = RETURNS + (self.kind == "page")
        if self.returns < need or self.returns < .3 * (len(self.days) - 1):
            return False
        if self.kind == "page":
            parts = urlsplit(self.events[0].url)
            return bool(parts.path.strip("/")) and not APPS.search(parts.hostname or "") \
                and not DOORS.search(parts.path)
        return not self.is_address()

    def is_address(self):
        """Typing "gmail" into a search field is going somewhere, not asking something."""
        if self.kind != "ask":
            return False
        short = ["".join(re.findall(r"\w", e.text.casefold())) for e in self.events
                 if len(e.text.split()) <= 3]
        hosts = "".join((urlsplit(u).hostname or "").replace("-", "") + " " for u in self.landings)
        named = sum(bool(s) and (s in hosts or bool(APPS.search(s + ".com"))
                                 or bool(re.search(r"(www|\.\w{2,3}$|login)", e.text)))
                    for s, e in zip(short, self.events))
        return len(short) == len(self.events) and named * 2 >= len(short)


def gather(events):
    """Every event in exactly one Thing, including those asked only once."""
    events = sorted(events, key=lambda e: e.t)
    spelled = _spelling(events)
    exact = {}
    by_source = defaultdict(list)
    for e in events:
        sig = signature(e)
        if not sig:
            continue
        if sig.startswith("ask "):
            sig = "ask " + " ".join(sorted({spelled.get(w, w) for w in sig[4:].split()}))
        thing = exact.setdefault(sig, Thing(sig.split(" ", 1)[0]))
        thing.events.append(e)
        thing.sigs.add(sig)
        by_source[e.source].append((e, thing))
    for row in by_source.values():
        _land(row)
    asks = [t for t in exact.values() if t.kind == "ask"]
    return _same_page(_alike(asks)) + [t for t in exact.values() if t.kind != "ask"]


def _spelling(events):
    """Rare long words one letter away from a common one are taken for that one."""
    seen = Counter(w for e in events if e.kind in ("search", "ask") for w in set(tokens(e.text)))
    near = defaultdict(set)
    for w in seen:
        if len(w) >= 7 and w.isalpha():
            for cut in {w} | {w[:i] + w[i + 1:] for i in range(len(w))}:
                near[cut].add(w)
    right = {}
    for group in near.values():
        if 1 < len(group) < 20:
            best = max(sorted(group), key=seen.get)
            for w in group:
                if seen[best] >= 3 * seen[w]:
                    right[w] = best
    return right


def _land(row):
    for i, (e, thing) in enumerate(row):
        if e.kind != "search":
            continue
        last = None
        for after, _ in row[i + 1:]:
            if after.kind == "search" or after.t - e.t > LANDING:
                break
            last = after
        if last:
            thing.landings[last.url.split("#")[0]] += 1


def _alike(things):
    """The most asked wording leads; other wordings join the leader they resemble most."""
    leaders, index = [], defaultdict(list)
    for thing in sorted(things, key=lambda t: (-len(t.events), min(t.sigs))):
        words = set(min(thing.sigs).split()[1:])
        shared = Counter(i for w in words for i in index[w][:400])
        best, score = None, 0
        for i, n in shared.items():
            other = leaders[i][1]
            if n < 2 or {w for w in words ^ other if re.search(r"\d", w)}:
                continue
            likeness = max(n / len(words | other), .6 if n == min(len(words), len(other))
                           and n / max(len(words), len(other)) >= .5 else 0)
            if likeness >= .6 and likeness > score:
                best, score = i, likeness
        if best is None:
            for w in words:
                index[w].append(len(leaders))
            leaders.append((thing, words))
        else:
            leaders[best][0].absorb(thing)
    return [t for t, _ in leaders]


def _same_page(things):
    """Two wordings that share a word and keep ending on the same page are one question."""
    by_page = defaultdict(list)
    for t in things:
        for url, n in t.landings.items():
            if n >= 2 and urlsplit(url).path.strip("/"):
                by_page[url].append(t)
    gone = {}
    for group in by_page.values():
        first = group[0]
        while id(first) in gone:
            first = gone[id(first)]
        for other in group[1:]:
            if other is not first and id(other) not in gone and \
                    _words(first) & _words(other):
                first.absorb(other)
                gone[id(other)] = first
    return [t for t in things if id(t) not in gone]


def _words(thing):
    return {w for s in thing.sigs for w in s.split()[1:]}


def forgotten(things):
    found = [t for t in things if t.forgotten()]
    # A page that is already the answer to a question is not listed a second time.
    answers = {address(u) for t in found if t.kind == "ask" for u in t.landings}
    found = [t for t in found if t.kind != "page" or address(t.events[0].url) not in answers]
    return sorted(found, key=lambda t: (-t.returns, -len(t.days), t.label))


def verdict(card, things, coverage, now):
    """What the history says about a hanging card. coverage: source -> (first, last) event time."""
    missing = [s for s in card["sources"] if s not in coverage]
    if missing:
        return {"say": "unknown", "missing": missing}
    hung = card["hung"]
    seen_from = max([hung] + [coverage[s][0] for s in card["sources"]])
    seen_to = min([now] + [coverage[s][1] for s in card["sources"]])
    watched = max(0, int((seen_to - seen_from) / 86400))
    sigs = set(card["sigs"])
    since = {day(e.t) for t in things if t.sigs & sigs for e in t.events
             if e.t > hung and day(e.t) != day(hung)}
    need = int(max(PATIENCE, min(180, 2 * card["gap"])))
    say = "again" if since else "known" if watched >= need else "early"
    return {"say": say, "since": len(since), "watched": watched, "need": need}
