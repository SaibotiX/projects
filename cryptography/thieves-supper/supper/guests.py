"""The computer guests: they reason only from what anybody at the table can see.

Each has one nervous habit. It shows now and then in any guest, but more often in a guilty one, so
a person who comes back learns to read them. Their guilt never leaves this module.
"""

import random

from . import hand

NERVOUS, CALM = 0.6, 0.16  # how often the habit shows when guilty and when innocent

GUESTS = [
    {"name": "Aunt Odile", "greed": 0.13, "about": "offers food when things get awkward", "habit": [
        "Nobody has touched the soup. Eat, eat, it is getting cold.",
        "Before we shout at each other: who wants more bread?",
        "I made a plum cake. Shall I fetch it? I could fetch it now.",
        "You are all so thin. Take a potato."]},
    {"name": "Father Benedikt", "greed": 0.09, "about": "has a proverb for everything", "habit": [
        "The wicked flee when no man pursueth. So I shall stay seated.",
        "Judge not, that ye be not judged. It seems a good evening for it.",
        "A full purse is a heavy pillow, as my mother said.",
        "He who points one finger points three at himself. Count them."]},
    {"name": "Captain Rook", "greed": 0.19, "about": "gets loud", "habit": [
        "OUTRAGEOUS! In my regiment we would have searched everyone!",
        "I demand order at this table! ORDER!",
        "In thirty years at sea I never saw such cheek!",
        "Bolt the door! Nobody leaves! NOBODY!"]},
    {"name": "Madame Vesper", "greed": 0.16, "about": "says little and tidies her cutlery", "habit": [
        "*straightens her fork*", "*folds her napkin into a smaller square*",
        "*moves the salt an inch to the left*", "*lines up her knife with the edge of the table*"]},
    {"name": "Doctor Quill", "greed": 0.14, "about": "calculates", "habit": [
        "Statistically, each of us is about equally likely. I include myself, for rigour.",
        "Let us be scientific. The purse weighs four hundred grams. Who has large pockets?",
        "I make it a one in five chance, give or take. Mostly give.",
        "The probability of my being the thief is not zero. That is just mathematics."]},
    {"name": "Young Tamsin", "greed": 0.2, "about": "giggles", "habit": [
        "Hihi. Sorry. It's just so quiet.", "Haha, your faces! You should see your faces!",
        "Hihihi. No, nothing. Nothing!", "I always laugh when it's serious, haha, ignore me."]},
    {"name": "Uncle Igor", "greed": 0.12, "about": "tells old stories", "habit": [
        "This reminds me of the winter of the two bears. Long story. Very long.",
        "My cousin once lost a horse at such a supper. Did I tell you about the horse?",
        "When I was young, we stole only apples. The apples of that time!",
        "There was a purse like this one in Odessa. But that is another story."]},
]

SAYINGS = {
    "theft": ["Well, it was not me.", "Somebody here has warm pockets.", "I heard a chair creak.",
              "I kept my hands on my knees the whole time.", "That was quick. Too quick.",
              "So. Who is suddenly not hungry?", "I felt a sleeve brush past me.",
              "Look at each other, people. Someone is smiling."],
    "accuse": ["I am looking at you, {x}.", "{x} is far too calm for my taste.",
               "I say we search {x}.", "It was {x}. I feel it in my knee.",
               "Would {x} care to explain that face?", "My finger goes to {x}."],
    "deny": ["Me? I was holding my spoon!", "Search me if you like, you will be embarrassed.",
             "That is exactly what the thief would say.", "I take that as an insult. A small one.",
             "Why does it always have to be me?", "Look at yourself first, {x}."],
    "clash": ["I felt fingers! Cold fingers!", "Two thieves at one table. Charming.",
              "At least two of you. I shall count my cutlery.", "Oh, this is getting good."],
    "quiet": ["Honest people! I am almost disappointed.", "Still there. How boring. How nice.",
              "Good. Let us keep it like that.", "I did not expect that from you."],
    "caught": ["I knew it!", "And with such an innocent face.", "Shame! Pass the wine."],
    "clean": ["Oh. My apologies, {x}.", "Then it was someone else. Hm.", "Clean hands, {x}. My mistake."],
    "over": ["What an evening. Same time next week?", "I have counted my spoons. One is missing.",
             "I will never tell.", "Good night. Mind your pockets."],
}

NOTES = ["I saw whose hand it was. I will not say.", "It was me, and I would do it again.",
         "Watch the quiet one.", "The host knows more than they admit.", "Do not trust the soup.",
         "Next round it is mine.", "Somebody kicked me under the table.", "I am sorry. I needed it."]


class Guest:
    def __init__(self, number, rng=random):
        self.character, self._rng = GUESTS[number], rng
        self._secret = hand.new_key()
        self.key, self.address = hand.public(self._secret), hand.new_address()[1]
        self.seat = None  # given by the table
        self._shared, self._moment, self._plan = None, None, []
        self._loot, self._take, self._note, self._slip = {}, None, "", None

    def act(self, table, now):
        """Do what is due now. Called a few times each second."""
        if not self.seat.present:
            return
        moment = (table.phase, table.round, table.attempt)
        if moment != self._moment:
            self._moment, self._plan = moment, []
            getattr(self, "_" + table.phase, lambda *_: None)(table, now)
        due = [step for step in self._plan if step[0] <= now]
        self._plan = [step for step in self._plan if step[0] > now]
        for _, do in sorted(due, key=lambda step: step[0]):
            do()

    def _later(self, now, low, high, do):
        self._plan.append((now + self._rng.uniform(low, high), do))

    def _speak(self, table, kind, **words):
        table.say(self.seat, self._rng.choice(SAYINGS[kind]).format(**words))

    def _guilty(self, table):
        """Whether the theft now discussed was this guest's."""
        return self._loot.get(table.round) == table.record[-1]["what"] == hand.THEFT

    # The dark.

    def _dark(self, table, now):
        self._take = hand.new_address()[1] if self._rng.random() < self._temptation(table) else None
        self._note = self._rng.choice(NOTES) if self._rng.random() < 0.09 else ""
        self._later(now, 1, 5, lambda: table.choose(self.seat))

    def _temptation(self, table):
        if self.seat.mark:
            return 0
        fair = len(table.seats) * table.stake * 10**12 / 5
        wish = self.character["greed"] * (table.purse / fair) ** 0.7
        if table.round == 5:
            wish *= 1.5
        if any(not l.returned for l in table.loot if l.round in self._loot):
            wish *= 0.5
        return min(wish, 0.6)

    def _sealing(self, table, now):
        if self._shared is None:
            self._shared = hand.shared_secrets(self._secret, [s.key for s in table.seats])
        context = hand.round_context(table.evening, table.round, table.attempt, table.ring)
        slip = hand.write_slip(self._secret, self._shared, table.ring, context, self._take, self._note)
        self._slip = slip, hand.new_key().to_bytes(32, "little")
        if self._take:
            self._loot[table.round] = hand.THEFT
        table.lay_seal(self.seat, table.attempt, hand.seal(*self._slip))

    def _opening(self, table, now):
        table.lay_slip(self.seat, table.attempt, *self._slip)

    # The light.

    def _talk(self, table, now):
        nervous = self._rng.random() < (NERVOUS if self._guilty(table) else CALM)
        if nervous:
            self._later(now, 1, 8, lambda: table.say(self.seat, self._rng.choice(self.character["habit"])))
        elif self._rng.random() < 0.55:
            self._later(now, 1, 8, lambda: self._speak(table, "theft"))
        self._later(now, 9, 17, lambda: self._accuse(table))

    def _accuse(self, table):
        suspicion = self._suspicion(table)
        if not suspicion:
            table.point(self.seat, -1)
            return
        number = max(suspicion, key=suspicion.get)
        table.point(self.seat, number)
        if self._rng.random() < 0.5:
            self._speak(table, "accuse", x=table.seats[number].name)

    def _suspicion(self, table):
        said = [line for line in table.talk if line["round"] == table.round and "who" in line]
        suspicion = {}
        for number, seat in enumerate(table.seats):
            if seat is self.seat or seat.mark or not seat.present:
                continue
            own = [line["text"] for line in said if line["who"] == number]
            score = self._rng.random() * 1.6
            score += 0.25 * sum(other.vote == number for other in table.seats)
            score += 0.2 * sum(seat.name.lower() in line["text"].lower() for line in said)
            if seat.computer:
                habit = next(g["habit"] for g in GUESTS if g["name"] == seat.name)
                noticed = any(text in habit for text in own)
                score += 0.35 if noticed and not self._guilty(table) else 0
            elif not own:
                score += 0.25  # a person who says nothing at all
            suspicion[number] = score
        return suspicion

    def heard(self, table, speaker, text, now):
        """A person said something. Answer if it was meant for this guest."""
        name = self.character["name"].lower()
        if name in text.lower() or name.split()[-1] in text.lower():
            who = speaker.name
            self._later(now, 1.5, 4, lambda: self._speak(table, "deny", x=who))

    def _calm(self, table, now):
        what = table.record[-1]["what"]
        if table.searched is not None:
            searched = table.seats[table.searched]
            what = "caught" if searched.caught else "clean"
            if searched is self.seat:
                return
            name = searched.name
        else:
            name = ""
        if what in SAYINGS and what != "theft" and self._rng.random() < 0.35:
            self._later(now, 1, 5, lambda: self._speak(table, what, x=name))

    def _search(self, table, now):
        if table.seats[table.searched] is self.seat:
            proof = hand.show_mark(self._secret, table.evening, table.round)
            self._later(now, 2, 3.5, lambda: table.show(self.seat, proof, now + 3))

    def _over(self, table, now):
        if self._rng.random() < 0.6:
            self._later(now, 1, 6, lambda: self._speak(table, "over"))
        if self._rng.random() < 0.3 and not self.seat.mark:
            proof = hand.show_mark(self._secret, table.evening, hand.CONFESSION)
            self._later(now, 10, 25, lambda: table.show(self.seat, proof, now))
