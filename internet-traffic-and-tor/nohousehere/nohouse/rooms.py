"""The rooms: what lies in each and what a guest may do there.

A guest learns of nothing but their own doors. Files are found by looking into the folder and comparing marks, never by
a name from a guest, so no name can lead out of a room. What guests bring is only ever offered for saving.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import threading
import time
from html import escape
from pathlib import Path

from PIL import Image, ImageOps

from . import draw, envelope, pages
from .house import HALL, OWNER, PLAN
from .vault import Memory, Mistake, letters, private_folder, tame_name
from .web import Answer, Silence, download, go

PICTURES = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
BRING_ONE, BRING_ALL, KEEP_FREE = 200 * 2**20, 2**30, 200 * 2**20


class Visit:
    """One request of one key in one room."""

    def __init__(self, request, who, key, room, still, home=False):
        self.request, self.who, self.key, self.room, self.still = request, who, key, room, still
        self.owner = who == OWNER
        self.may = self.owner or bool(key["rooms"].get(room))
        self.home = home  # the owner, at the computer itself or in the hall

    def number(self, name):
        try:
            return float(self.request.form.get(name, "").replace(",", "."))
        except ValueError:
            raise Mistake("That is not a number.") from None

    def must(self):
        if not self.may:
            raise Mistake("Your key is for looking here, not for changing things.")


def mark(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def found(folder, ends=None):
    """{mark: path} of the ordinary files that lie directly in this folder. Links and hidden files are not there."""
    try:
        entries = [e for e in os.scandir(folder) if e.is_file(follow_symlinks=False) and not e.name.startswith(".")]
    except FileNotFoundError:
        return {}
    entries.sort(key=lambda e: e.name.casefold())
    return {mark(e.name): Path(e.path) for e in entries if ends is None or Path(e.name).suffix.lower() in ends}


class Photos:
    def __init__(self, home):
        self.folder = private_folder(home / "rooms/photos")
        self._small = private_folder(home / "small")
        self._turn = threading.BoundedSemaphore(2)

    def _shown(self, path, side):
        """A copy without what a camera writes into its files, such as the place where the picture was taken."""
        about = path.stat()
        copy = self._small / f"{mark(path.name + str(about.st_mtime_ns) + str(about.st_size))}-{side}.jpg"
        if not copy.exists():
            with self._turn:
                try:
                    with Image.open(path) as image:
                        image.draft("RGB", (side, side))
                        image = ImageOps.exif_transpose(image).convert("RGB")
                        image.thumbnail((side, side))
                        clean = Image.new("RGB", image.size)
                        clean.paste(image)
                        out = io.BytesIO()
                        clean.save(out, "JPEG", quality=82)
                except (OSError, ValueError, Image.DecompressionBombError):
                    raise Mistake("This picture cannot be shown.") from None
                with open(os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as file:
                    file.write(out.getvalue())
        return Answer(copy.read_bytes(), "image/jpeg")

    def answer(self, visit):
        here, page = found(self.folder, PICTURES), visit.request.page
        if page == "":
            if not here:
                hint = f" Put pictures into the folder {self.folder}." if visit.home else ""
                return f"<p>No pictures hang here yet.{escape(hint)}</p>"
            return '<div class="wall">' + "".join(
                f'<a href="look?p={m}"><img loading="lazy" src="small?p={m}" alt="{escape(p.stem)}"></a>' for m, p in here.items()) + "</div>"
        chosen = visit.request.query.get("p", "")
        if chosen not in here:
            return None
        if page in ("small", "large"):
            return self._shown(here[chosen], 400 if page == "small" else 1600)
        if page == "original" and visit.may:
            return download(here[chosen], here[chosen].name, visit.request.head)
        if page == "look":
            order = list(here)
            at = order.index(chosen)
            turn = "".join(f'<a class="b" href="look?p={order[i]}">{w}</a>' for w, i in (("Previous", at - 1), ("Next", at + 1)) if 0 <= i < len(order))
            keep = f'<a class="b" href="original?p={chosen}">Save the original file</a>' if visit.may else ""
            return (f'<h2>{escape(here[chosen].stem)}</h2><p class="eyes">{turn}<a class="b" href="./">All pictures</a>{keep}</p>'
                    f'<img class="big" src="large?p={chosen}" alt="{escape(here[chosen].stem)}">')
        return None


class Shelf:
    """Files to fetch and, where the room allows it, to bring."""

    def __init__(self, home, name):
        self.folder = private_folder(home / "rooms" / name)
        self.brought = private_folder(home / "rooms" / f"{name}-brought") if PLAN[name][2] else None

    def answer(self, visit):
        page, here = visit.request.page, found(self.folder)
        mine = found(self.brought / visit.who) if self.brought and not visit.owner else {}
        if visit.owner and self.brought:
            mine = {m: p for d in os.scandir(self.brought) if d.is_dir(follow_symlinks=False) for m, p in found(d.path).items()}
        if page == "fetch":
            path = here.get(visit.request.query.get("f")) or mine.get(visit.request.query.get("f"))
            return download(path, path.name, visit.request.head) if path else None
        if page == "bring" and self.brought and visit.request.method == "POST":
            return self._bring(visit)
        if page == "burn" and visit.owner and visit.request.method == "POST":
            path = mine.get(visit.request.take().form.get("f"))
            if path:
                path.unlink()
            return go("./")
        if page:
            return None
        text = ""
        if visit.request.query.get("said") == "brought":
            text += '<p class="note" role="status">It has arrived. The owner will find it.</p>'
        if here:
            text += '<ul class="plain">' + "".join(
                f'<li class="row"><span>{escape(p.name)} <small>({pages.size(p.stat().st_size)})</small></span>'
                f'<a class="b" href="fetch?f={m}">Fetch</a></li>' for m, p in here.items()) + "</ul>"
        else:
            hint = f" Put them into the folder {self.folder}." if visit.home else ""
            text += f"<p>Nothing to fetch lies here.{escape(hint)}</p>"
        if visit.owner and mine:
            names = {who: k["name"] for who, k in [*visit.house.gone().items(), *visit.house.keys().items()]}
            text += ("<h3>Brought by guests</h3><p>Nobody has checked these files. Open only what you expected from this person. "
                     "A name that ends in “.unopened” was a kind of file that a computer might run or show as a page.</p><ul class=\"plain\">" + "".join(
                         f'<li class="row"><span>{escape(p.name)} <small>({pages.size(p.stat().st_size)}, from '
                         f'{escape(names.get(p.parent.name, "somebody whose key is gone"))})</small></span><span class="row">'
                         f'<a class="b" href="fetch?f={m}">Fetch</a><form method="post" action="burn"><button name="f" value="{m}">Throw away'
                         f'</button></form></span></li>' for m, p in mine.items()) + "</ul>")
        elif self.brought and visit.may and not visit.owner:
            text += (f'<h3>Bring a file</h3><form method="post" action="bring" enctype="multipart/form-data"><label>One or more files, '
                     f'together up to {BRING_ONE // 2**20} MB<br><input type="file" name="file" multiple required></label>'
                     '<button class="on">Bring it in</button></form>')
            if mine:
                text += "<p>You have brought: " + ", ".join(escape(p.name) for p in mine.values()) + "</p>"
        return text

    def _bring(self, visit):
        visit.must()
        folder = private_folder(self.brought / visit.who)
        room_left = shutil.disk_usage(folder).free - KEEP_FREE
        had = sum(p.stat().st_size for p in found(folder).values())
        if had > BRING_ALL or room_left < BRING_ONE:
            raise Mistake("There is no room for more files. Please tell the owner.")
        visit.request.take(BRING_ONE, folder, visit.still)
        if not visit.request.uploads:
            raise Mistake("Choose a file first.")
        for told, path in visit.request.uploads:
            name = tame_name(told)
            if (folder / name).exists():
                name = f"{time.strftime('%Y-%m-%d %H.%M.%S')} {letters(3)} {name}"
            os.rename(path, folder / name)
        return go("./?said=brought")


class Book:
    """The list for the house: things to do every day or once, and notes."""

    def __init__(self, home):
        self._kept = Memory(private_folder(home / "rooms") / "book.json", {"things": [], "notes": []})
        self._lock = threading.Lock()

    def start_with(self, things):
        if not self._kept["things"]:
            self._kept["things"] = [{"id": letters(6), "text": t, "daily": d, "done": None} for t, d in things]
            self._kept.keep()

    def answer(self, visit):
        page, today = visit.request.page, time.strftime("%Y-%m-%d")
        if page and visit.request.method == "POST":
            return self._change(visit, page, today)
        if page:
            return None
        names = {who: k["name"] for who, k in [*visit.house.gone().items(), *visit.house.keys().items()]}
        rows = ""
        with self._lock:
            things, notes = [dict(t) for t in self._kept["things"]], list(self._kept["notes"])
        for thing in things:
            done = thing["done"] and (not thing["daily"] or thing["done"]["day"] == today)
            by = ""
            if done:
                who = "you" if thing["done"]["who"] == visit.who else escape(names.get(thing["done"]["who"], "")) if visit.owner else ""
                by = f" at {thing['done']['time']}" + (f" by {who}" if who else "")
                by = f"<small> Done{by if thing['daily'] else ''}.</small>"
            word = "Undo" if done else "Done"
            buttons = f'<button name="id" value="{thing["id"]}" aria-label="{word}: {escape(thing["text"])}">{word}</button>' if visit.may else ""
            burn = (f'<form method="post" action="strike"><button name="id" value="{thing["id"]}" aria-label="Strike out: {escape(thing["text"])}">'
                    "Strike out</button></form>") if visit.owner else ""
            rows += (f'<li class="row"><span>{"☑" if done else "☐"} {escape(thing["text"])}{" <small>(every day)</small>" if thing["daily"] else ""}'
                     f'{by}</span><span class="row"><form method="post" action="tick">{buttons}</form>{burn}</span></li>')
        text = f'<ul class="plain">{rows}</ul>' if rows else "<p>Nothing is to be done.</p>"
        if visit.owner:
            text += ('<form method="post" action="add" class="paper gap"><h2>Write something on the list</h2><label>What<input type="text" name="text" '
                     'maxlength="200" required></label><label><input type="checkbox" name="daily" value="1">every day anew</label>'
                     '<button class="do">Write it down</button></form>')
        mine = [n for n in notes if visit.owner or n["who"] == visit.who]
        if visit.may and not visit.owner:
            text += ('<form method="post" action="note" class="paper gap"><h2>A note for the owner</h2><label>Only the owner and you will see it'
                     '<textarea name="text" maxlength="2000" required></textarea></label><button class="do">Leave the note</button></form>')
        if mine:
            text += "<h3>Notes</h3><ul class=\"plain\">" + "".join(
                f'<li>{escape(n["text"])}<br><small>{"you" if n["who"] == visit.who else escape(names.get(n["who"], "a key that is gone"))}, '
                f'{pages.moment(n["at"], time.time())}</small></li>' for n in reversed(mine)) + "</ul>"
        return text

    def _change(self, visit, page, today):
        visit.must()
        form = visit.request.take().form
        text = " ".join(form.get("text", "").split()) if page == "add" else form.get("text", "").strip()
        with self._lock:
            things = self._kept["things"]
            if page == "tick":
                for thing in things:
                    if thing["id"] == form.get("id"):
                        done = thing["done"] and (not thing["daily"] or thing["done"]["day"] == today)
                        thing["done"] = None if done else {"day": today, "time": time.strftime("%H:%M"), "who": visit.who}
            elif page == "add" and visit.owner and text:
                things.append({"id": letters(6), "text": text[:200], "daily": "daily" in form, "done": None})
            elif page == "strike" and visit.owner:
                self._kept["things"] = [t for t in things if t["id"] != form.get("id")]
            elif page == "note" and text:
                self._kept["notes"] = [*self._kept["notes"], {"who": visit.who, "at": time.time(), "text": text[:2000]}][-300:]
            else:
                return None
            self._kept.keep()
        return go("./")


class MadeUpHeating:
    """A boiler for practice: the room gets a tenth of the way warmer or colder every minute."""

    def __init__(self):
        self._now, self._goal, self._at = 16.4, 16.0, time.monotonic()

    def read(self):
        minutes, self._at = (time.monotonic() - self._at) / 60, time.monotonic()
        self._now += (self._goal - self._now) * (1 - .9 ** minutes)
        return {"now": round(self._now, 1), "goal": self._goal}

    def set(self, goal):
        self.read()
        self._goal = goal


class RealHeating:
    """A program of the owner's: "PROGRAM read" prints {"now": 19.5, "goal": 20}, "PROGRAM set 20.5" turns it."""

    def __init__(self, program):
        self._program = program

    def _run(self, *words):
        try:
            done = subprocess.run([self._program, *words], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
            if done.returncode:
                raise ValueError
            return done.stdout
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise Mistake("The heating does not answer. Please tell the owner.") from None

    def read(self):
        try:
            told = json.loads(self._run("read"))
            return {"now": round(float(told["now"]), 1), "goal": round(float(told["goal"]), 1)}
        except (ValueError, KeyError, TypeError):
            raise Mistake("The heating answers, but not in numbers. Please tell the owner.") from None

    def set(self, goal):
        self._run("set", f"{goal:.1f}")


class Heating:
    LOW, HIGH = 12.0, 23.0  # a guest cannot let the pipes freeze or heat the street

    def __init__(self, device):
        self._device, self._lock = device, threading.Lock()

    def answer(self, visit):
        if not self._device:
            return "<p>No heating is connected here yet.</p>" + ("<p>The help says how to connect one.</p>" if visit.home else "")
        with self._lock:
            if visit.request.page == "turn" and visit.request.method == "POST":
                visit.must()
                visit.request.take()
                goal = visit.number("goal")
                if not self.LOW <= goal <= self.HIGH:
                    raise Mistake(f"Between {self.LOW:.0f} and {self.HIGH:.0f} degrees, please.")
                self._device.set(round(goal * 2) / 2)
                return go("./")
            if visit.request.page:
                return None
            state = self._device.read()
        goal = state["goal"]
        text = f'<p class="warm">{state["now"]:.1f}°</p><p>It is set to <b>{goal:.1f}°</b>.</p>'
        if visit.may:
            steps = [("Nobody at home, 15°", 15), ("A little colder", goal - .5), ("A little warmer", goal + .5), ("Cosy, 20.5°", 20.5)]
            text += '<form method="post" action="turn" class="eyes">' + "".join(
                f'<button name="goal" value="{g:g}">{w}</button>' for w, g in steps if self.LOW <= g <= self.HIGH) + "</form>"
        return text


class Rooms:
    """All rooms, and the way through their doors."""

    def __init__(self, house, heating=None):
        self.house = house
        self.kinds = {"photos": Photos(house.home), "films": Shelf(house.home, "films"), "papers": Shelf(house.home, "papers"),
                      "book": Book(house.home), "heating": Heating(heating)}
        self.looking = letters(32)  # what our own look through somebody's eyes carries, so that it does not count as their visit

    def at_door(self, room):
        """The function that answers whoever comes through this room's own address."""
        def respond(request, parts):
            if parts == [""]:
                return Answer(HALF_ADDRESS), lambda: True
            word = parts[0]
            who = self.house.admit(room, word, count=request.head.get("Looking") != self.looking)
            if not who or len(parts) > 2:
                raise Silence
            if len(parts) == 1:
                return go(f"/{word}/"), lambda: True

            def still():
                return self.house.still(room, who, word)
            request.page = parts[1]
            return self.enter(request, who, room, still), still
        return respond

    def enter(self, request, who, room, still=lambda: True, home=False):
        key = self.house.guest(who)
        if not key:
            raise Silence
        visit = Visit(request, who, key, room, still, home)
        visit.house = self.house
        if request.page == "envelope" and not visit.owner:
            letter = envelope.page(self.house, key)
            return Answer(letter, "application/octet-stream", Content_Disposition='attachment; filename="sealed letter.html"') if letter else self._nothing()
        try:
            said = self.kinds[room].answer(visit)
        except Mistake as mistake:
            return Answer(self._page(visit, f'<p class="err" role="alert">{escape(str(mistake))}</p><p><a class="b" href="./">Back to the room</a></p>'), status=400)
        if said is None:
            return self._nothing()
        return said if isinstance(said, Answer) else Answer(self._page(visit, said))

    @staticmethod
    def _nothing():
        return Answer(pages.frame("Nothing here", '<h1>There is nothing here.</h1><p><a class="b" href="./">Back to the room</a></p>', False), status=404)

    def _page(self, visit, body):
        name, place, _, _ = PLAN[visit.room]
        key, now = visit.key, self.house.clock()
        if visit.owner:
            top = '<p class="edge">Your house, your own key. Guests see less than you do here.</p>' if not visit.home else (
                '<p class="edge"><a href="../../">Back to the hall</a></p>')
            return pages.frame(name, f"{top}<h1>{name}</h1>{body}")
        mine = [room for room in PLAN if room in key["rooms"]]
        scene = pages.picture(draw.street("house", frozenset(mine)), "The house at night, with light in " + pages.listed(PLAN[r][1] for r in mine))
        other = [(PLAN[r], self.house.address(visit.who, r)) for r in mine if r != visit.room]
        links = "".join(f'<a class="b" href="{a}">{p[0]}, in the {p[1]}</a>' for p, a in other if a)
        others = (f'<h3>Your key opens another door</h3><p class="eyes">{links}</p><p><small>The browser asks for your key once at each door. '
                  "It is the same key.</small></p>") if links else ""
        time_left = "" if key["until"] is None else f" Your key works {pages.until(key['until'], now)}."
        letter = ('<h3>If nobody answers</h3><p>When the computer in this house sleeps, a porter takes in sealed letters for the owner. '
                  'Save this envelope now, for then: <a href="envelope">sealed letter.html</a></p>') if self.house.kept["porter"] else ""
        return pages.frame(name, f'<div class="scene">{scene}</div><p class="edge">Hello, {escape(key["name"])}. You are in the {place}.{time_left}</p>'
                           f"<h1>{name}</h1>{body}{others}{letter}<p class=\"edge gap\">The owner can see when your key was last used, "
                           "and nothing about where you are.</p>", False)


HALF_ADDRESS = pages.frame("Half an address", "<h1>This is only half of the address.</h1><p>The line on your key is longer: after “.onion/” come more letters. "
                           "Open the whole line, up to the last letter.</p>", False)
assert HALL not in PLAN
