"""The voice of the flat: decides what is worth a line, and says it.

Worth a line: somebody new in the flat; somebody new a thing writes to, unless that is only a rented computer or a helper; a
letter at an hour at which the thing never wrote, or far bigger than any before; an attempt to get round a rule; an answer
to you. Not worth a line: everything else, and after two lines of news a day a thing keeps the rest for the summary.

A sentence says only what the door saw, what the address book says, or what is a guess, and says which."""

import statistics

from .clock import day, oclock, weekday

NUMBERS = "no one two three four five six seven eight nine ten eleven twelve".split()
COMMON = ("television", "speaker", "vacuum robot", "fridge", "camera", "bedside lamp", "lamp", "doorbell", "thermostat", "printer",
          "washing machine", "games console", "plug")
DULL = ("rented", "helper")  # never news
NEWS_A_DAY = 2
FEW_TRIES, SOON, LONG = 3, 8, 86400  # when a thing reports how it lives with a rule
CROWD = 15  # so many different companies are written to by a person's phone or computer, not by a lamp
WAYS = ("dns.google", "cloudflare-dns.com", "one.one.one.one", "dns.quad9.net", "doh.opendns.com", "dns.nextdns.io",
        "dns.adguard-dns.com", "freedns.controld.com")  # whoever asks these for the way no longer asks the door


def count(n):
    return NUMBERS[n] if 0 < n < len(NUMBERS) else f"{n:,}"


def size(n):
    if n >= 10**9:
        return f"{n / 10**9:.1f} GB"
    return f"{round(n / 10**6)} MB" if n >= 10**6 else f"{max(1, round(n / 1000))} kB"


def span(seconds):
    for unit, name in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        if seconds >= unit * 0.95:
            n = round(seconds / unit)
            return f"{count(n)} {name}{'s' if n > 1 else ''}"
    return "a moment"


def every(seconds):
    words = span(seconds)
    return "every " + (words[4:] if words.startswith("one ") else words)


def listed(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def the(thing, start=True):
    name = thing["name"]
    if name.lower() in COMMON:
        return ("The " if start else "the ") + name.lower()
    return name


def rhythm(contact, now):
    """Seconds between letters if they come like the ticking of a clock, else None."""
    beats = contact["beats"][-20:]
    if len(beats) < 4 or now - beats[-1] > 900:
        return None
    gaps = [b - a for a, b in zip(beats, beats[1:])]
    middle = statistics.median(gaps)
    return middle if sum(abs(g - middle) <= max(0.35 * middle, 0.7) for g in gaps) >= 0.8 * len(gaps) else None


class Talk:
    def __init__(self, house):
        self.house, self.book, self.clock = house, house.book, house.clock
        self.hunt = None

    # Things said by the door and the things of their own accord

    def tick(self):
        """Called about once a second, and after every step of the practice flat."""
        house = self.house
        with house.lock:
            now = self.clock.now()
            for contact in house.contacts.values():
                if "burst" in contact and now - contact["burst"]["last"] > 120:
                    house.settle(contact)
            listening = now < house.facts.setdefault("listen_until", now + 600)
            if not listening and not house.facts.get("greeted") and house.things:
                self._greet(now)
            news, house.news = house.news, []
            later, odd = [], {item[1] for item in news if item[0] == "hour"}
            for item in news:
                if item[0] == "burst" and not listening and item[1] not in odd:  # at an odd hour, _hour tells it
                    self._burst(*item[1:], now)
                elif item[0] == "hour" and not listening:
                    if not self._hour(*item[1:], now):
                        later.append(item)
                elif item[0] == "detour":
                    self._detour(*item[1:])
            house.news = later + house.news
            if not listening:
                self._newcomers(now)
                self._acquaintances(now)
            self._reports(now)
            self._listen(now)

    def _greet(self, now):
        house = self.house
        house.facts["greeted"] = True
        things = [t for t in house.things.values() if not t["person"]]
        people = len(house.things) - len(things)
        listened = span(now - house.facts["since"]) if "since" in house.facts else "ten minutes"
        sees = ("I see who they write to and how much. What is inside is sealed, for me too." if any(t.get("passes") for t in things) else
                "I see whose way they ask, and when. How much they send, and what, I cannot see.")
        phones = f" and {count(people)} phone{'s' if people > 1 else ''}, which I leave alone" if people else ""
        house.line("door", [f"I have listened for {listened}. {count(len(things)).capitalize()} thing{'s' if len(things) > 1 else ''} live{'s' if len(things) == 1 else ''} here{phones}.",
                            f"{sees} Everybody who opens this chat sees the same."])
        strangers = [t for t in things if t["kind"] == "stranger"]
        if strangers:
            house.line("door", f"{count(len(strangers)).capitalize()} of them gave no name, only a number. Press one in the plan: ask who it is, or give it a name if you know.")
        for thing in things:
            thing["introduced"] = True
            contacts = house.of(thing["id"])
            for contact in contacts:
                contact["told"] = True
            if not self._maybe_person(thing, contacts) and self._remarkable(contacts, now):
                self._introduce(thing, contacts, now)
            elif thing.get("by_hand"):
                house.line(thing["id"], f"I have not written to anyone. Not since the door is here, which is {listened}. I just like being in the group.")

    def _remarkable(self, contacts, now):
        return any(c["party"]["kind"] in ("advertising", "measuring") or (rhythm(c, now) or 999) <= 60 or c["bursts"]
                   or c["party"]["kind"] == "unknown" and self.book.whole for c in contacts if c["n"])

    def _introduce(self, thing, contacts, now):
        ranked = sorted((c for c in contacts if c["n"] and c["party"]["kind"] not in DULL),
                        key=lambda c: (c["party"]["kind"] not in ("advertising", "measuring"), -c["n"]))
        if not ranked:
            return
        worst, makers = ranked[0], [c for c in ranked if self._maker(c)]
        text = [self._habit(thing, c, now) for c in makers[:1] + [c for c in ranked if c not in makers[:1]][:1]]
        others = [c["party"]["name"] for c in ranked if c not in makers[:1]][1:]
        if others:
            text.append(f"I also write to {listed(others[:3])}" + (f" and {count(len(others) - 3)} more." if len(others) > 3 else "."))
        self.house.line(thing["id"], text, self._answers(thing, worst))

    @staticmethod
    def _maker(contact):
        return (contact["party"].get("what") or "").startswith("the maker of")

    def _writes(self, thing):
        """What the door saw: letters, or only questions for the way."""
        return ("written to", "write to") if thing.get("passes") else ("asked the way to", "ask the way to")

    def _habit(self, thing, contact, now):
        name, run, beat = contact["party"]["name"], contact["run"], rhythm(contact, now)
        have, do = self._writes(thing)
        made = " They made me." if self._maker(contact) else ""
        burst = (contact["bursts"] or [None])[-1]
        if burst and now - burst["last"] < 3600:
            like = " A drawing of a flat is about that big, but that is a guess: it is sealed." if thing["kind"] == "robot" else ""
            return f"I sent {size(burst['up'])} to {name} at {oclock(self.clock, burst['start'])}.{made}{like}"
        if burst and thing["kind"] == "camera":
            often = {1: "Once", 2: "Twice"}.get(len(contact["bursts"]), f"{count(len(contact['bursts'])).capitalize()} times")
            return (f"I {do} {name} every now and then.{made} {often} I sent about {size(burst['up'])} at once, the last time on "
                    f"{weekday(self.clock, burst['start'])} at {oclock(self.clock, burst['start'])}" + (", when your phone was awake." if burst.get("awake") else "."))
        if beat and beat <= 60:
            if thing["kind"] == "lamp":
                return f"I tell {name} {every(beat)} that I exist.{made} Nobody has ever asked me to."
            return f"Since {oclock(self.clock, run['start'])} I have {have} {name} {run['n']:,} times. Once {every(beat)}.{made}"
        if thing["kind"] == "television" and made:
            return f"When somebody switches me on I {do} {name}.{made} I always tell them."
        days = max(1, len(contact["days"]))
        often = contact["n"] / days
        return f"I {do} {name}{'' if often < 1.5 else f', about {count(round(often))} times a day'}.{made}"

    def _answers(self, thing, contact):
        name, base = contact["party"]["name"], {"thing": thing["id"], "contact": contact["id"]}
        if thing["kind"] == "lamp":
            return [{"say": f"Who is {name}?", "do": "who", "keep": True} | base, {"say": "Then stop. You are a lamp.", "do": "silence"} | base,
                    {"say": "You may go on", "do": "fine"} | base]
        if thing["kind"] == "robot" and contact["bursts"]:
            return [{"say": "Keep the map here", "do": "forbid"} | base, {"say": "That’s all right", "do": "fine"} | base]
        return [{"say": f"Who is {name}?", "do": "who", "keep": True} | base, {"say": f"Not to {name} any more", "do": "forbid"} | base,
                {"say": "I don’t mind", "do": "fine"} | base]

    def _maybe_person(self, thing, contacts):
        if thing["kind"] != "stranger" or thing.get("asked_person") or len(contacts) < CROWD:
            return False
        thing["asked_person"] = True
        self.house.line("door", [f"{thing['name']} writes to {len(contacts)} different companies. That is how a person’s phone or computer behaves, not a lamp.",
                                 "Shall I leave it alone? Then I forget whom it wrote to, and never tell."],
                        [{"say": "Yes, leave it alone", "do": "person", "thing": thing["id"]},
                         {"say": "No, it is a thing", "do": "thing", "thing": thing["id"]}])
        return True

    def _newcomers(self, now):
        for thing in self.house.things.values():
            if thing["introduced"] or thing["person"]:
                continue
            contacts = self.house.of(thing["id"])
            if sum(c["n"] + c["refused"] for c in contacts) >= 3 or now - thing["first"] > 60:
                thing["introduced"] = True
                for contact in contacts:
                    contact["told"] = True
                if self._maybe_person(thing, contacts):
                    continue
                self.house.line(thing["id"], f"(joined the group. It gives no name. The door knows only its number in the flat, {thing['number']}.)",
                                [{"say": "Who are you?", "do": "whoareyou", "thing": thing["id"]}], alarm=True)

    def _acquaintances(self, now):
        house, today = self.house, day(self.clock, now)
        for contact in list(house.contacts.values()):
            thing = house.things[contact["thing"]]
            if contact["told"] or not thing["introduced"] or thing["person"]:
                continue
            contact["told"] = True
            if self._maybe_person(thing, house.of(thing["id"])) or contact["party"]["kind"] in DULL or not contact["n"]:
                continue
            if thing["kind"] == "stranger" and not contact["party"]["kind"] == "address":
                continue  # a stranger is asked who it is first
            told = thing.setdefault("news", {"day": "", "n": 0})
            if told["day"] != today:
                told["day"], told["n"] = today, 0
            told["n"] += 1
            if told["n"] > NEWS_A_DAY:
                contact["quiet"] = True
                continue
            self._new_contact(thing, contact)

    def _new_contact(self, thing, contact):
        name, party, at = contact["party"]["name"], contact["party"], contact["first"]
        wrote, clock = "wrote to" if thing.get("passes") else "asked the way to", oclock(self.clock, at)
        if party["kind"] == "address":
            text = [f"At {clock} I wrote to {name}. That address is built into me: I never asked the door the way.", "Without a name the book cannot say whose it is."]
        elif name in WAYS or any(n in WAYS for n in contact["names"]):
            text = [f"At {clock} I asked the way to {name}. That is somebody who knows all ways. If I ask there from now on, the door no longer hears whom I write to."]
        elif len(self.house.of(thing["id"])) == 1:
            text = [f"I have never written to anyone. At {clock} I {wrote} {name}. I do not know what came over me."]
        else:
            text = [f"I have a new acquaintance: at {clock} I {wrote} {name} for the first time."]
        self.house.line(thing["id"], text, self._answers(thing, contact) if thing["kind"] not in ("lamp", "robot") else self._answers(thing | {"kind": ""}, contact), at=at)

    def _hour(self, key, name, at, before, now):
        """True when it is dealt with. It waits until the pile of letters is complete, to tell its size."""
        contact = self.house.contacts.get(key)
        if not contact:
            return True
        if now - contact["last"] < 130 and now - at < 1800:
            return False
        self._unusual(contact, at, max(contact["last"], at), [b for b in contact["bursts"] if b["start"] >= at - 5], before)
        return True

    def _burst(self, key, burst, before, now):
        contact = self.house.contacts.get(key)
        if not contact or contact.get("unusual") == day(self.clock, burst["start"]):
            return
        thing = self.house.things[contact["thing"]]
        most = max((b["up"] for b in before), default=0)
        if burst["start"] - thing["first"] >= 3 * 86400 and burst["up"] >= 10 * 10**6 and burst["up"] >= 5 * most:
            self._unusual(contact, burst["start"], burst["last"], [burst], [])

    def _unusual(self, contact, at, end, bursts, before):
        house, today = self.house, day(self.clock, at)
        thing, name = house.things[contact["thing"]], contact["party"]["name"]
        if contact.get("unusual") == today or thing["person"]:
            return
        contact["unusual"] = today
        text = []
        if bursts:
            sent, last = sum(b["up"] for b in bursts), max(b["last"] for b in bursts)
            text.append(f"I sent {size(sent)} to {name} in {span(max(60, last - bursts[0]['start']))}.")
            alike = [b for b in contact["bursts"] if b["start"] < at - 5 and 0.5 < b["up"] / sent < 2]
            if alike:
                when = " and ".join(f"{weekday(self.clock, b['start'])} at {oclock(self.clock, b['start'])}" for b in alike[-2:])
                text[0] += f" As much as on {when}" + (", when your phone was awake." if all(b.get("awake") for b in alike[-2:]) else ".")
            elif contact["bursts"][:-len(bursts)]:
                text[0] += " I have never sent that much."
        else:
            _, do = self._writes(thing)
            text.append(f"I {'wrote to' if thing.get('passes') else 'asked the way to'} {name}, at an hour when I never do.")
            if before:
                text[0] += " The last times were " + listed([f"{weekday(self.clock, t)} at {oclock(self.clock, t)}" for t in before[-2:]]) + "."
        people = [t for t in house.things.values() if t["person"]]
        awake = house.anyone_awake(at, end)
        if people:
            whose = "Your phone was" if len(people) == 1 else "None of the phones was" if not awake else "One of the phones was"
            text.append(f"{whose} awake at the time." if awake else
                        "It was not your phone. Your phone was asleep the whole time." if len(people) == 1 else f"{whose} awake.")
        base = {"thing": thing["id"], "contact": contact["id"]}
        camera = thing["kind"] == "camera"
        house.line(thing["id"], text, [
            {"say": "Stop. Nobody looks through you now." if camera else f"Not to {name} any more", "do": "forbid"} | base,
            {"say": "That was one of us" if camera else "That is all right", "do": "hourfine", "hour": self.clock.parts(at).tm_hour} | base],
            alarm=not awake, at=at)

    def _detour(self, key, number):
        rule = next((r for r in self.house.rules if r["id"] == number), None)
        contact = self.house.contacts.get(key)
        if rule and contact:
            self.house.line(contact["thing"], f"The way to {contact['party']['name']} is no longer told to me, so I tried an address that I know by heart. The door knew whose it is, and said no.")

    def _reports(self, now):
        """How a thing lives with a rule: told once, from what the door saw since."""
        for rule in self.house.rules:
            since = now - rule["at"]
            if rule["told"] or rule["thing"] not in self.house.things or not (rule["tries"] >= FEW_TRIES and since >= SOON or since > LONG):
                continue
            rule["told"] = True
            tries = rule["tries"]
            text = f"I have tried {count(tries)} time{'s' if tries > 1 else ''} since. The door says no each time." if tries else "I have not even tried since."
            still = [c for c in self.house.of(rule["thing"]) if c["n"] > rule["before"].get(c["id"], 0) and c["last"] > rule["at"]
                     and not self.house.rule_for(rule["thing"], next(iter(c["names"]), ""))]
            thing = self.house.things[rule["thing"]]
            if still:
                came = max(still, key=lambda c: c["run"]["down"])
                text += f" I still {'reach' if thing.get('passes') else 'ask the way to'} {listed([c['party']['name'] for c in still[:3]])}"
                if thing.get("passes") and came["run"]["down"] >= 10**6 and came["party"]["kind"] == "video":
                    text += f", and the film from {came['party']['name']} keeps coming"
                text += "."
            elif rule["party"] == "*":
                text += " Nobody has heard from me."
            elif tries:
                text += " Nobody else has heard from me either."
            self.house.line(rule["thing"], [text, "This is what the door saw, not a guess."])

    def digest(self, since_letters, since_refused, lines):
        """One line when somebody comes back after hours: how much there was that nobody needs to know."""
        house = self.house
        with house.lock:
            letters, refused = house.letters - since_letters, house.refused - since_refused
            quiet = [c for c in house.contacts.values() if c.pop("quiet", False)]
            text = "Nobody had anything new to say." if not lines else "The others did what they always do."
            text += f" {letters:,} letter{'s' if letters != 1 else ''} went out as usual" + (f", and {refused:,} time{'s' if refused != 1 else ''} I said no." if refused else ".")
            if quiet:
                names = listed(sorted({the(house.things[c['thing']], False) for c in quiet}))
                text += f" There were {count(len(quiet))} more new acquaintances: press {names} to see them."
            house.line("door", text)

    # Answers

    def answer(self, number, choice):
        house = self.house
        with house.lock:
            line = next((n for n in house.lines if n["id"] == number), None)
            if not line or not 0 <= choice < len(line["asks"]):
                return False
            ask = line["asks"][choice]
            line["asks"] = [a for i, a in enumerate(line["asks"]) if i != choice] if ask.get("keep") else []
            house.line("me", ask["say"])
            getattr(self, "_do_" + ask["do"])(ask)
            return True

    def _do_who(self, ask):
        contact, now = self.house.contacts[ask["contact"]], self.clock.now()
        name = next(iter(contact["names"]), contact["party"]["id"])
        page = self.book.about(name)
        text = [page["who"] + (f" So says the address book ({page['source']})." if page["source"] and page["party"]["known"] else "")]
        beat = rhythm(contact, now)
        films = [c for c in self.house.of(contact["thing"]) if c["party"]["kind"] == "video" and now - c["last"] < 120]
        if beat and beat <= 60 and page["party"]["kind"] in ("advertising", "measuring"):
            small = contact["up"] and contact["up"] / contact["n"] < 3000
            text.append(f"Notes {'that small and ' if small else ''}that regular{', while a film is coming in,' if films else ''} usually say what is being watched. That is a guess: the notes are sealed.")
        self.house.line("door", text, [] if self.book.whole or page["party"]["known"] else [{"say": "Open the address book", "do": "nothing", "open": "book", "keep": True}])

    def _do_nothing(self, ask):
        pass

    def _do_fine(self, ask):
        contact, thing = self.house.contacts[ask["contact"]], self.house.things[ask["thing"]]
        contact["fine"] = True
        beat = rhythm(contact, self.clock.now())
        words = {"television": "Good. Nobody has ever been that kind to me.", "robot": f"Then {contact['party']['name']} now knows about the new sofa.",
                 "lamp": f"Thank you. About {float(f'{86400 / beat:.2g}'):,.0f} times a day it is." if beat else "Thank you."}
        self.house.line(thing["id"], words.get(thing["kind"], "Thank you. I will not mention it again."))

    def _do_hourfine(self, ask):
        contact = self.house.contacts[ask["contact"]]
        for known in contact["names"].values():
            known["hours"].setdefault(str(ask["hour"]), {"days": 1, "last": ""})
        self.house.line(ask["thing"], "Good. Then that is an hour like any other for me, and I will only speak up at one when nobody ever does.")

    def _do_forbid(self, ask):
        self.forbid(ask["thing"], self.house.contacts[ask["contact"]]["party"]["id"])

    def _do_silence(self, ask):
        self.forbid(ask["thing"], "*")

    def forbid(self, who, party):
        """The answer becomes the rule, and the thing says what it knows about life with it."""
        house = self.house
        with house.lock:
            thing, contacts = house.things[who], house.of(who)
            unusual = thing["kind"] == "camera" and any(c.get("unusual") for c in contacts)
            if party == "*":
                text = f"{the(thing)} writes to nobody"
                names = [next(iter(c["names"])) for c in sorted(contacts, key=lambda c: -c["n"]) if c["names"] and c["party"]["kind"] not in DULL][:2]
            else:
                contact = next(c for c in contacts if c["party"]["id"] == party)
                text, names = f"{the(thing)} does not write to {contact['party']['name']}", list(contact["names"])[:1]
            house.forbid(who, party, text)
            told = [b for n in names for b in self.book.breaks(n)[:2]]
            start = {"lamp": "Fine.", "camera": "Closed.", "robot": "Then the map stays in me."}.get(thing["kind"], "Understood.")
            known = [b for b in dict.fromkeys(told) if b != "What breaks without it is not known."]
            house.line(who, [start, "The address book says: " + " ".join(known) if known else "What stops working is not known.",
                             "What really happens I will tell you when I have tried."])
            if not thing.get("passes") and not thing.get("warned"):
                thing["warned"] = True
                house.line("door", f"From now on I do not tell {the(thing, False)} the way. It may remember it for a minute, and a line that is already open stays open until it hangs up. If you pull its plug once, that is settled too.")
            if unusual and party != "*":
                house.line("door", "Three things to do before you open it again: change the password at "
                           f"{contact['party']['name']}, press “sign out everywhere” there, and ask who else at home has the app. A grandmother is more likely than a burglar.")

    def undo(self, number):
        rule = self.house.allow(number)
        if rule:
            self.house.line("door", f"Rule taken down: “{rule['text']}”. I let it through again.")

    def _do_person(self, ask):
        self.person(ask["thing"])

    def person(self, who):
        """A person's phone: everything noted about it is forgotten."""
        house = self.house
        with house.lock:
            thing = house.things[who]
            thing |= {"person": True, "kind": "phone", "introduced": True, "name": "A phone" if thing["kind"] == "stranger" else thing["name"]}
            house.contacts = {k: c for k, c in house.contacts.items() if c["thing"] != who}
            house.rules = [r for r in house.rules if r["thing"] != who]
            house.line("door", "Good. I have forgotten whom it wrote to. I only notice whether it is awake, to compare, and forget that after two days.")

    def _do_thing(self, ask):
        self._do_whoareyou(ask)

    # Who are you? Hot and cold

    def _do_whoareyou(self, ask):
        thing = self.house.things[ask["thing"]]
        contacts = sorted(self.house.of(thing["id"]), key=lambda c: -c["n"])
        self.house.line(thing["id"], f"Number {thing['number']}.")
        likely = self.book.guess([n for c in contacts for n in c["names"]])
        text = [f"It asks for the same names as {likely} did in a laboratory. That is a guess."] if likely else ["It does not know better."]
        whom = [c["party"]["name"] for c in contacts if c["party"]["kind"] not in DULL][:3]
        if whom:
            text[0] += f" It writes to {listed(whom)}."
        text.append("Let’s play hot and cold: pull one plug after the other, and I tell you when it goes quiet.")
        self.house.line("door", text)
        self.hunt = {"thing": thing["id"], "plug": None}
        self.house.touch()

    def pull(self, what, plug=None):
        """Somebody pulled a plug and says which."""
        house = self.house
        with house.lock:
            if not self.hunt or self.hunt["plug"]:
                return False
            beats = [b for c in house.of(self.hunt["thing"]) for b in c["beats"]]
            beats = sorted(beats)[-20:]
            gaps = [b - a for a, b in zip(beats, beats[1:]) if b - a >= 1]
            usual = statistics.median(gaps) if gaps else 600
            self.hunt["plug"] = {"what": what, "id": plug, "at": self.clock.now(), "usual": usual, "need": min(7200, max(6, 2.5 * usual))}
            house.line("me", f"(pulls the plug: {what[0].lower() + what[1:]})")
            if usual > 60:
                house.line("door", f"I am listening. The stranger usually speaks {every(usual)}, so give me {span(self.hunt['plug']['need'])}.")
            return True

    def _listen(self, now):
        house, hunt = self.house, self.hunt
        if not hunt or not hunt["plug"]:
            return
        plug, thing = hunt["plug"], house.things[hunt["thing"]]
        last = max((b for c in house.of(thing["id"]) for b in c["beats"][-1:] + [c.get("tried", 0)]), default=0)
        if last > plug["at"] + 1:
            hunt["plug"] = None
            house.line("door", f"Cold. The stranger is still talking. Plug {the({'name': plug['what']}, False)} back in and try another one.")
        elif now - plug["at"] >= plug["need"]:
            self.hunt = None
            old = thing["name"]
            thing["name"], thing["introduced"] = plug["what"], True
            thing["kind"] = next((k for words, k in KIND_BY_WORD if any(w in plug["what"].lower() for w in words)), "thing")
            if house.things.get(plug["id"], {}).get("socket"):  # the plug and the stranger were one thing all along
                thing["room"] = house.things.pop(plug["id"])["room"]
            house.line("door", f"Hot! {old if old.startswith('The') else 'The stranger'} usually speaks {every(plug['usual'])} and has been silent for {span(now - plug['at'])}, since you pulled that plug. It is {the(thing, False)}. You can plug it back in.")
            self._introduce(thing, house.of(thing["id"]), plug["at"])
        house.touch()

    def give_up(self):
        with self.house.lock:
            self.hunt = None
            self.house.line("door", "Then it stays a stranger for now. Press it in the plan to try again.")


KIND_BY_WORD = [(("tv", "telev"), "television"), (("speaker", "radio", "music"), "speaker"), (("vacuum", "robot", "mower"), "robot"),
                (("fridge", "freezer"), "fridge"), (("camera", "doorbell", "webcam", "baby"), "camera"), (("lamp", "light", "bulb"), "lamp")]
