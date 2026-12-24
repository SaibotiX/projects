"""The practice flat: made-up things that live by the clock, and buttons that make time pass."""

import calendar
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from .internet import PLACES, PORT

DOOR, QUESTIONS, LETTERS = "127.0.0.1", 29701, 29702
HOUR, DAY, WEEK = 3600, 86400, 7 * 86400
THINGS = {  # id: name, kind, room
    "127.66.0.11": ("Television", "television", "Living room"), "127.66.0.12": ("Speaker", "speaker", "Living room"),
    "127.66.0.13": ("Vacuum robot", "robot", "Hall"), "127.66.0.14": ("Fridge", "fridge", "Kitchen"),
    "127.66.0.15": ("Camera", "camera", "Child’s room"), "127.66.0.17": ("Your phone", "phone", "Bedroom")}
TV, SPEAKER, ROBOT, FRIDGE, CAMERA, LAMP, PHONE = [f"127.66.0.{n}" for n in range(11, 18)]
SOCKET = "socket:lamp"
MB = 10**6
SLOW = {"night": 600, "week": 3600}  # when time is made to pass, whoever chatters all the time does so less often, to keep the wait short


def sunday():
    """Midnight of the last Sunday, in the flat's own time."""
    today = time.gmtime()
    return calendar.timegm((today.tm_year, today.tm_mon, today.tm_mday - (today.tm_wday + 1) % 7, 0, 0, 0))


class Program:
    """A thing as a running program."""

    def __init__(self, address):
        self.address = address
        self.process = subprocess.Popen(
            [sys.executable, Path(__file__).with_name("thing.py"), address, DOOR, str(QUESTIONS), str(LETTERS), str(PORT)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def write(self, **wish):
        try:
            print(json.dumps(wish), file=self.process.stdin, flush=True)
            return json.loads(self.process.stdout.readline() or "{}").get("arrived", False)
        except (OSError, ValueError):
            return False  # its plug was pulled in the middle of it

    def stop(self):
        self.process.terminate()
        self.process.wait()


class Flat:
    def __init__(self, house, talk, internet):
        self.house, self.talk, self.clock, self.internet = house, talk, house.clock, internet
        self.lock = threading.RLock()  # one thing after the other
        self.running, self.off = {}, None
        self.stopped = False
        self.passing = None  # while time is made to pass: where it goes
        self.facts = house.facts
        self.last = self.clock.now()

    def start(self):
        """The first time, the flat lives a week with a door that only listens. That week is as real as the rest."""
        for address in (*THINGS, LAMP):
            self.running[address] = Program(address)
        if "began" in self.facts:
            return
        began, house = sunday() - WEEK + 12 * HOUR, self.house
        evening = sunday() + 20 * HOUR + 30 * 60
        self.facts |= {"began": began, "since": began, "listen_until": evening + 11 * 60, "lamp_from": evening + 11.6 * 60 + 6,
                       "through_door": True, "refused_since": {}}
        for address, (name, kind, room) in THINGS.items():
            house.things[address] = {"id": address, "name": name, "kind": kind, "number": address.split(".")[-1], "room": room, "first": began,
                                     "last": began, "person": kind == "phone", "introduced": False, "by_hand": kind == "fridge"}
        self._live(began, evening, SLOW["night"])
        self._live(evening, evening + 11.6 * 60, 1)
        self.last = evening + 11.6 * 60
        self.clock.set(self.last)
        self.talk.tick()
        self.facts |= {"letters": house.letters, "refused": house.refused, "lines": house.count}
        house.save()

    # What the things do, by the clock

    def _schedule(self, start, end, slow):
        """(moment, thing, to, bytes out, bytes in) of everything that is due after start and until end."""
        midnight = start - start % DAY
        while midnight < end:
            weekday = time.gmtime(midnight).tm_wday
            plan = [(20.5, 0, 1, TV, "hello.vestra.example", 2000, 500), (20.5, 2.25, 3, TV, "notes.admira.example", 300, 20),
                    (20.5, 2.25, 6, TV, "films.kinolino.example", 800, 400000), (20.64, 0, 1, ROBOT, "maps.dustin.example", 41 * MB // 10, 100),
                    (7.35, 0.6, 60, SPEAKER, "music.sonaro.example", 500, 90000), (18.2, 0.6, 60, SPEAKER, "music.sonaro.example", 500, 90000),
                    (0.78, 23.2, HOUR, CAMERA, "alive.peekline.example", 200, 50)]
            plan += [(7.02 + n, 16.2 - n, 4 * HOUR, PHONE, f"{name}.example", 1500, 20000)
                     for n, name in enumerate(("mail", "news", "weather", "friends"))]
            for when, looked in ((13 + 5 / 60, weekday == 1), (12 + 31 / 60, weekday == 3), (3 + 12 / 60, midnight - DAY // 2 - WEEK == self.facts["began"])):
                if looked:
                    plan.append((when, 0.0595, 30, CAMERA, "relay.peekline.example", 6 * MB, 100))
                    if when > 6:
                        plan.append((when, 0.0595, 30, PHONE, "relay.peekline.example", 300, 6 * MB))
            if midnight - WEEK - WEEK + 12 * HOUR == self.facts["began"]:
                plan.append((11 + 20 / 60, 0, 1, FRIDGE, "hello.frostline.example", 3000, 100))
            for hour, length, every, thing, to, out, back in plan:
                step = max(every, slow) if every < 30 or every == 60 else every
                moment, last = midnight + hour * HOUR, midnight + (hour + length) * HOUR
                while moment <= last:
                    if start < moment <= end:
                        yield moment, thing, to, out, back
                    moment += step
            midnight += DAY
        moment, step = self.facts["lamp_from"], max(5, slow)
        if end > moment:
            moment = max(moment, start - (start - moment) % step + step if start > moment else moment)
            while moment <= end:
                if moment > start:
                    yield moment, LAMP, "here.lumo.example", 40, 10
                moment += step

    def _send(self, thing, to, out, back):
        """One letter of one thing, now."""
        program = self.running.get(thing)
        if not program:
            return False
        wish = {"to": to, "up": out, "down": back, "through_door": self.facts["through_door"]}
        key, since = f"{thing} {to}", self.facts["refused_since"]
        if thing == TV and "admira" in to and self.clock.now() - since.get(key, self.clock.now()) > DAY:
            wish["by_heart"] = PLACES["admira.example"]  # after a day of refusals the television remembers another way
        arrived = program.write(**wish)
        if arrived and "by_heart" not in wish:
            since.pop(key, None)
        else:
            since.setdefault(key, self.clock.now())
        return arrived

    def _live(self, start, end, slow, pause=0):
        for moment, *letter in sorted(self._schedule(start, end, slow)):
            if self.stopped:
                return
            self.clock.set(moment)
            self._send(*letter)
            self.talk.tick()
            if pause:
                time.sleep(pause)

    def run(self):
        """Ordinary time, until the program ends."""
        while not self.stopped:
            time.sleep(0.25)
            with self.lock:
                if self.stopped:
                    return
                now = self.clock.now()
                for _, *letter in sorted(self._schedule(self.last, now, 1)):
                    self._send(*letter)
                self.last = now
                self.talk.tick()
                self._sockets()
                self.facts["now"] = now

    # What the buttons do

    def _sockets(self):
        """During hot and cold the lamp's plug can be seen, and a plug goes back in once the answer has come."""
        with self.house.lock:
            self._sockets_now(self.talk.hunt, self.house.things)

    def _sockets_now(self, hunt, things):
        if hunt and SOCKET not in things:
            things[SOCKET] = {"id": SOCKET, "name": "Bedside lamp", "kind": "lamp", "number": "", "room": "Bedroom", "person": False,
                              "first": self.clock.now(), "last": self.clock.now(), "introduced": True, "socket": True}
            self.house.touch()
        elif not hunt and SOCKET in things:
            del things[SOCKET]
            self.house.touch()
        if self.off and not (hunt and hunt["plug"]):
            address = LAMP if self.off == SOCKET else self.off
            self.running[address] = Program(address)
            self.off = None
            self.house.touch()

    def pull(self, who):
        """Really stops the program behind the plug."""
        with self.lock:
            name = self.house.things[who]["name"]
            address = LAMP if who == SOCKET else who
            if address in self.running and self.talk.pull(name, who):
                self.running.pop(address).stop()
                self.off = who
                self.house.touch()

    def pass_time(self, where):
        """'night': to ten past seven tomorrow morning. 'week': to Sunday evening."""
        if self.passing:
            return
        self.passing = where
        threading.Thread(target=self._pass_time, args=(where,), daemon=True).start()

    def _pass_time(self, where):
        with self.lock:
            now = self.clock.now()
            midnight = now - now % DAY
            if where == "night":
                goal = midnight + 7 * HOUR + 600
                goal += DAY if goal <= now else 0
            else:
                goal = sunday_after(midnight) + 20 * HOUR + 45 * 60
            if self.talk.hunt:
                self.talk.give_up()
                self._sockets()
            self.clock.hold()
            letters, refused, lines, arrived = self.house.letters, self.house.refused, self.house.count, self.internet.arrived["admira.example"]
            events = sum(1 for _ in self._schedule(now, goal, SLOW[where]))
            self._live(now, goal, SLOW[where], min(0.04, 5 / max(1, events)))
            self.clock.set(goal)
            self.last = goal
            self.talk.tick()
            rule = self.house.rule_for(TV, "notes.admira.example")
            slipped = self.internet.arrived["admira.example"] - arrived
            told = self.house.count > lines
            self.talk.digest(letters, refused, told)
            if rule and slipped and not self.facts["through_door"]:
                self.house.line("flat", f"Only because this flat is made up can we tell you: the television still wrote to Admira {slipped} times. It "
                                "remembered an address by heart and did not ask the way. A door that sees only names cannot notice that.")
            self.clock.run()
            self.house.save()
            self.passing = None
            self.house.touch()

    def through_door(self, yes):
        """Do letters pass through the door, or does it only hear whose way is asked, as in most homes?"""
        with self.lock, self.house.lock:
            if self.facts["through_door"] == yes:
                return
            self.facts["through_door"] = yes
            for thing in self.house.things.values():
                thing["passes"] = yes and thing.get("passes", True)
            self.house.line("flat", "From now on the letters pass through the door too. It also sees how much is sent, and can stop an address known by heart." if yes else
                            "From now on it is as in most homes: the door only hears whose way is asked. It can still refuse the way, but no longer sees how much is sent.")

    def try_out(self, what):
        """Things you do in the flat to see for yourself what still works."""
        with self.lock:
            if what == "look":
                came = [self._send(CAMERA, "relay.peekline.example", 2 * MB, 100) and self._send(PHONE, "relay.peekline.example", 300, 2 * MB) for _ in range(2)]
                self.house.line("flat", "You are out and look through the camera with your phone. " +
                                ("The picture comes." if all(came) else "No picture comes. At home, without going outside, it still would."))
            elif what == "clean":
                came = self._send(ROBOT, "maps.dustin.example", 41 * MB // 10, 100)
                self.house.line("flat", "You send the robot round. It cleans. " + ("The map is in Dustin’s app." if came else "Dustin’s app shows no new map."))
            elif what == "play":
                came = self._send(SPEAKER, "music.sonaro.example", 500, 900000)
                self.house.line("flat", "You ask the speaker for a song. " + ("It plays." if came else "It stays silent."))
            elif what == "film":
                came = self._send(TV, "films.kinolino.example", 800, 900000)
                self.house.line("flat", "You start a film on the television. " + ("It plays." if came else "The screen stays dark."))

    def stop(self):
        self.stopped = True
        with self.lock:
            for program in self.running.values():
                program.stop()


def sunday_after(midnight):
    ahead = (6 - time.gmtime(midnight).tm_wday) % 7
    return midnight + (ahead or 7) * DAY

