"""What only the practice town has: play money, a practice wallet and scripted people.

Everything scripted is marked so in the database and shown with a label.
"""

from .chain import Chain
from .monero import to_pico
from .purse import Purse
from .rooms import Rooms

_VOICES = (
    ("a", "It is one year later and you took “{a}”. What is the first thing you do on an ordinary "
          "Tuesday? If that picture came easily, you may already know."),
    ("b", "Suppose “{a}” was struck off the list an hour ago. Were you relieved, or did you start "
          "looking for a way to get it back? Relief is a vote for “{b}”."),
    ("none", "Which of the two could you undo within three months? If only one can be undone, "
             "trying that one first is cheap."),
    ("a", "Who would be disappointed by “{a}”, and is that person going to live with the result? "
          "If not, their vote is lighter than it feels."),
    ("b", "Say “I chose {b}” out loud, in the past tense, to somebody. Then watch what you add "
          "after the word “because”."),
)

_TRAIN = {
    "ask": {
        "question": "Vienna in February: night train or plane?", "a": "Night train", "b": "Plane",
        "story": "Four days with my sister, who has never been. The train is 13 hours and costs "
                 "60 more each. I sleep badly in trains, but I hate airports.",
        "name": "Lea", "start": 55, "hours": 24, "purse": "0.6", "listed": True,
    },
    "talk": (
        ("Rusty Kettle", "a", "The flight is two hours, but door to door it is seven, and you "
         "arrive on an airport bus. The train leaves after dinner and you wake up in the middle "
         "of the city.", 69, False),
        ("Wry Badger", "b", "Thirteen hours is the timetable. In February I had three hours of "
         "delay in the snow, twice. With four days, that is a morning gone.", 53, False),
        ("Rusty Kettle", "a", "Book the two-bed cabin. It is the only place on this trip where "
         "your sister cannot look at her phone, because there is no signal in the mountains.",
         76, False),
        ("Jolly Gull", "b", "That train was cancelled for the whole of February, I read it "
         "yesterday.", 40, True),
        ("Quiet Otter", "a", "Not cancelled. That was the Zürich line, and it is running again. "
         "Take earplugs and the lower bed.", 82, False),
    ),
    "end": ("a", "The cabin with my sister and no signal. That was what I wanted all along, I had "
                 "only been counting hours."),
    "later": "We were 40 minutes late and I slept four hours. We talked until two. I would do it "
             "again.",
}

_PIANO = {
    "ask": {
        "question": "Grandmother’s piano: keep it or give it away?", "a": "Keep it",
        "b": "Give it away",
        "story": "It is out of tune, nobody here plays, and it fills half the small room. I "
                 "learned my first song on it. The movers come on Saturday.",
        "name": "Jonas", "start": 50, "hours": 72, "purse": "0.8", "listed": True,
    },
    "talk": (
        ("Hazel Moth", "b", "A piano that nobody plays dies slowly. Dry air cracks the "
         "soundboard. Given to a school, it is played every day.", 37, False),
        ("Odd Violin", "a", "You can give away a piano on any Saturday for the rest of your life. "
         "You can take this one back on none of them.", 59, False),
        ("Plum Anchor", "none", "What was the song? And could you still play it tonight?", None,
         False),
    ),
}


class Demo:
    def __init__(self, chain: Chain, rooms: Rooms, purse: Purse):
        self._chain, self._rooms, self._purse = chain, rooms, purse
        self._account = rooms.remember(
            "practice account",
            lambda: chain.pocket.call("create_account", label="practice")["account_index"])
        self.chair = rooms.remember("chair", self._seed)

    def pay(self, room: str) -> None:
        """Put the missing part of a purse into a waiting room."""
        found = self._rooms.room(room)
        missing = found["purse"] + found["postage"] - found["received"]
        if found["state"] == "waiting" and missing > 0:
            self._chain.give(found["address"], missing)
        self._purse.nudge()

    def wallet(self) -> str:
        return self._chain.pocket.call("create_address", account_index=self._account)["address"]

    def received(self, address: str) -> int:
        pocket = self._chain.pocket
        pocket.call("refresh")
        index = pocket.call("get_address_index", address=address)["index"]
        if index["major"] != self._account:
            raise ValueError("not a practice wallet")
        found = pocket.call("get_balance", account_index=self._account,
                            address_indices=[index["minor"]])
        return sum(each["balance"] for each in found.get("per_subaddress", []))

    def voices(self, room: str) -> None:
        """Three scripted guests with questions that fit any two answers."""
        found = self._rooms.room(room)
        here = sum(p["scripted"] for p in self._rooms.view(room)["people"])
        for step in range(3):
            side, text = _VOICES[(here + step) % len(_VOICES)]
            key = self._rooms.join(room, scripted=True)["key"]
            self._rooms.set_address(room, key, self.wallet())
            self._rooms.say(room, key, text.format(a=found["a"], b=found["b"]), side)

    def _seed(self) -> dict:
        self._play(_TRAIN)
        return self._play(_PIANO)

    def _play(self, script: dict) -> dict:
        wish = script["ask"] | {"purse": to_pico(script["ask"]["purse"])}
        made = self._rooms.ask(wish, self._purse.address, self._purse.postage(), scripted=True)
        room, key = made["id"], made["key"]
        self.pay(room)
        self._purse.tick()
        guests: dict[str, str] = {}
        for name, side, text, to, untrue in script["talk"]:
            if name not in guests:
                guests[name] = self._rooms.join(room, name, scripted=True)["key"]
                self._rooms.set_address(room, guests[name], self.wallet())
            entry = self._rooms.say(room, guests[name], text, side)
            if to is not None:
                self._rooms.move(room, key, to, entry)
            if untrue:
                self._rooms.strike(room, key, entry)
        if "end" in script:
            self._rooms.close(room, key, *script["end"], None)
            self._purse.tick()
            self._rooms.later(room, key, script["later"])
        return made
