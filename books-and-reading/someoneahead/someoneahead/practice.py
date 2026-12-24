"""Made-up people for the practice. Every text of theirs is marked as an example wherever it is shown."""

import random
import secrets

from .place import stretch_of

NOTES = {
    "loss": [
        (1, "You will be asked what you want for lunch. You are allowed not to know."),
        (3, "Let somebody else hold the list. There is always one person who asks how they can help and means it. Give them the list."),
        (6, "I laughed at something today and then felt terrible. My aunt said she laughed on day two. So."),
        (12, "Everybody went back to work. The house got loud with nobody in it. I put the radio on in the kitchen and left it on for a month."),
        (13, "The letters addressed to him keep coming. I made a pile and opened one a day, with tea. That was manageable."),
        (30, "A month. I had thought it would be a line and that something would be on the other side of it. It is a day. But I slept."),
        (45, "I wore her jumper to the shop. Nobody can see it is hers. That helped more than I can explain."),
        (100, "First time I told a story about him and it was just a story, all the way to the end."),
        (365, "I was afraid of today for weeks. The weeks were worse than the day."),
    ],
    "diagnosis": [
        (0, "Do not look it up tonight. I did. It was all old, and it was about other people."),
        (2, "Write your questions on paper before the next appointment. In the room my head was white."),
        (12, "You do not have to tell everybody. I told three people and asked one of them to tell the rest."),
        (21, "I was angry at a man for whistling. If you are angry at strangers today: yes, day 21 has that."),
        (60, "It has become a thing I have, among others. On day 12 I would not have believed this sentence."),
    ],
    "drink": [
        (1, "Tonight is only tonight. I went to bed at eight, with ice cream."),
        (3, "This was my worst one. It was not like this on day five."),
        (6, "Change the way home. Mine led past the shop, and the shop was winning."),
        (12, "Nobody at the party noticed what was in my glass. I had practised a whole speech."),
        (14, "I am sleeping. I had forgotten that it is supposed to work like this."),
        (40, "Bored. So bored. It turned out that I had been bored the whole time and drinking on it. I bought a bicycle."),
        (90, "Slipped on day 61 last year and thought it had all been for nothing. It had not. The second time I knew the road."),
    ],
    "baby": [
        (2, "Nobody told me about day two. You cry, the baby cries, the midwife says it is the milk. She was right."),
        (9, "Sleep when the baby sleeps, they say. I say: eat when the baby sleeps. Then sleep."),
        (12, "We take turns from midnight to four and from four to eight. Four hours in one piece make you a person."),
        (42, "First smile that was not wind. I was sitting there with a cold coffee and forgot the coffee."),
        (120, "I miss my old life and I would not give this one back. Both, before breakfast."),
    ],
    "away": [
        (1, "Buy bread, find out which window gets sun, and call nobody until you have done both."),
        (12, "I had a whole conversation at the bakery. It was about bread. I was proud all day."),
        (15, "Everything is a little wrong: the light switches, the milk. It is not you. It is two hundred small things."),
        (80, "Today someone asked me the way, and I knew it."),
        (200, "I went back for a visit. The light switches were wrong there too."),
    ],
    "money": [
        (0, "Do nothing tonight. Nothing you can sign tonight is good."),
        (5, "I opened all the envelopes with a friend beside me. It was a smaller number than the one in my head at night."),
        (12, "Call them before they call you. The voice on the telephone was a person called Denise and she had a form for this."),
        (33, "I told my son we cannot. He said all right and went to play. I had been afraid of that for a month."),
    ],
    "waiting": [
        (4, "Take a photograph of everything you sent, with the date. You will want to look at it, and it stops you."),
        (12, "I look at the letter box twice a day now. I set myself a rule: once, after lunch."),
        (31, "Rang them. They cannot say anything. But I know now that the file exists, and I slept."),
        (55, "Plan something for the week after next that you will do whether it came or not."),
        (70, "It came on a Tuesday, in a thin envelope. All the time I had been sure it would be thick."),
    ],
}
ASKED = [
    ("loss", 9, "When did you stop reaching for the telephone to tell them something?",
     [(120, "I have not. But at some point it started to make me smile first."),
      (400, "Around the third month. Then I missed the reaching.")]),
    ("loss", 3, "Is it wrong to go back to work already? I cannot sit in this house.", []),
    ("drink", 10, "Does the hour after work ever become an ordinary hour?",
     [(65, "Yes. I filled it with cooking for the first weeks, badly. Now it is just six o'clock.")]),
    ("drink", 5, "What did you say when people asked why?", []),
    ("diagnosis", 8, "How did you tell your children?", [(75, "In the car. Nobody has to look at anybody in a car.")]),
    ("away", 20, "How did you make the first friend who is not from home?", [(150, "I joined a choir. I cannot sing. It did not matter.")]),
    ("waiting", 10, "Did any of you hear something before the letter, or is it silent until the end?",
     [(63, "Silent. Then everything in one week.")]),
    ("waiting", 5, "Is it all right to write to them and ask?", []),
]


def fill(place):
    """Once, into an empty place: example notes, questions, and people who wait."""
    store, chance = place.store, random.Random(12)
    today = place.today()
    with store.together():
        for road, notes in NOTES.items():
            for day, text in notes:
                store.run("INSERT INTO note VALUES (?,?,?,?,?,1,?,0,1)", secrets.token_hex(8), road, day, text, today, chance.randrange(1, 9))
        for road, day, text, answers in ASKED:
            asked = secrets.token_hex(8)
            store.run("INSERT INTO question VALUES (?,?,?,?,1,0,1)", asked, road, stretch_of(day), text)
            for later, words in answers:
                store.run("INSERT INTO answer VALUES (?,?,?,?,?,1,0,1)", secrets.token_hex(8), road, asked, stretch_of(later), words)
        for _ in range(240):
            came_here = max(0, int(chance.gauss(6, 10)))
            wait = int(chance.lognormvariate(3.9, 0.55))
            seen_until = int(chance.uniform(5, 160))
            leaves = min(wait, seen_until)
            if leaves > came_here:
                place._count("waiting", "in", came_here, 1)
                place._count("waiting", "end" if wait <= seen_until else "out", leaves, 1)
        store.set("examples", 1)
