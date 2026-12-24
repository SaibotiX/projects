"""A made-up house to try everything in: its people, pictures, papers and tunes."""

import math
import random
import struct
import wave
from datetime import datetime

from PIL import Image, ImageDraw

THINGS = [("Feed Miso: half a tin in the morning, half in the evening", True), ("Fresh water for the cat", True),
          ("Look whether the back door is shut", True), ("Water the fern in the bathroom", False), ("Put the bins out on Tuesday evening", False)]
PAPERS = {
    "Where everything is.txt": "Cat food: the cupboard under the window.\nWater main: behind the grey door in the cellar, turn right to close.\nFuse box: beside the coats.\n"
                               "The vet is Dr Anand; Miso's papers are in the blue folder.\n",
    "How the washing machine works.txt": "Press the left button twice. Wait. It is thinking.\n",
}


def fill(house, rooms):
    if house.kept.get("made-up"):
        return
    now = datetime.now()
    fourth = now.replace(month=1, day=4, hour=23, minute=59, second=59)
    if fourth <= now:
        fourth = fourth.replace(year=now.year + 1)
    house.hang("Priya", {"book": True, "heating": True}, fourth.timestamp())
    house.hang("Grandma", {"photos": True, "papers": True}, None)
    rooms.kinds["book"].start_with(THINGS)
    for name, text in PAPERS.items():
        (house.home / "rooms/papers" / name).write_text(text)
    for number, (name, paint) in enumerate(PICTURES.items()):
        image = Image.new("RGB", (1200, 900))
        paint(ImageDraw.Draw(image), random.Random(number))
        about = Image.Exif()
        about[0x010E] = "made up"
        about.get_ifd(0x8825).update({1: "N", 2: (0.0, 0.0, 0.0), 3: "E", 4: (0.0, 0.0, 0.0)})  # a place, as telephones write it
        image.save(house.home / "rooms/photos" / f"{name}.jpg", quality=80, exif=about)
    for name, notes in TUNES.items():
        _play(house.home / "rooms/films" / f"{name}.wav", notes)
    house.kept["made-up"] = True
    house.kept.keep()


def _cat(d, x, y, s, colour):
    d.ellipse([x - 90 * s, y, x + 90 * s, y + 190 * s], colour)
    d.ellipse([x - 62 * s, y - 85 * s, x + 62 * s, y + 25 * s], colour)
    for side in (-1, 1):
        d.polygon([(x + side * 58 * s, y - 40 * s), (x + side * 50 * s, y - 118 * s), (x + side * 12 * s, y - 78 * s)], colour)
        d.ellipse([x + side * 26 * s - 9 * s, y - 42 * s, x + side * 26 * s + 9 * s, y - 22 * s], "#ffd877")
    d.arc([x + 50 * s, y + 60 * s, x + 170 * s, y + 200 * s], 300, 130, colour, int(22 * s))


def _miso(d, r):
    d.rectangle([0, 0, 1200, 900], "#e6b17a")
    d.rectangle([0, 620, 1200, 900], "#8a4b2a")
    d.rectangle([700, 90, 1080, 480], "#9fd0e6", "#fff5e0", 18)
    _cat(d, 420, 440, 1.5, "#2b2432")


def _sea(d, r):
    d.rectangle([0, 0, 1200, 420], "#f2c6a0")
    d.ellipse([820, 170, 980, 330], "#fff1c4")
    for i in range(12):
        d.rectangle([0, 420 + i * 40, 1200, 470 + i * 40], (40 + i * 6, 96 + i * 9, 130 + i * 8))
    d.polygon([(300, 520), (520, 520), (470, 580), (340, 580)], "#7a2e22")
    d.polygon([(410, 510), (410, 250), (560, 500)], "#fdf6e6")


def _fern(d, r):
    d.rectangle([0, 0, 1200, 900], "#d7e4d0")
    for i in range(15):
        a = math.radians(-160 + i * 10)
        for j in range(26):
            x, y = 600 + math.cos(a) * j * 16, 620 + math.sin(a) * j * 19 + j * j * .28
            d.ellipse([x - 24 + j * .7, y - 11, x + 24 - j * .7, y + 11], "#2f7a4c" if i % 2 else "#3f9560")
    d.polygon([(450, 620), (750, 620), (700, 860), (500, 860)], "#b5532f")


def _snow(d, r):
    d.rectangle([0, 0, 1200, 900], "#33476b")
    d.polygon([(0, 640), (420, 560), (1200, 680), (1200, 900), (0, 900)], "#eef3fa")
    d.rectangle([440, 380, 780, 660], "#7a3b2b")
    d.polygon([(400, 390), (610, 230), (820, 390)], "#f6f9ff")
    d.rectangle([500, 450, 580, 540], "#ffd877")
    d.rectangle([650, 450, 730, 540], "#ffd877")
    for _ in range(260):
        x, y, s = r.randrange(1200), r.randrange(900), r.randrange(2, 7)
        d.ellipse([x, y, x + s, y + s], "#ffffff")


def _cake(d, r):
    d.rectangle([0, 0, 1200, 900], "#5a4a78")
    d.rectangle([0, 660, 1200, 900], "#d9c7a4")
    d.rectangle([330, 460, 870, 700], "#f6dcc8")
    d.rectangle([330, 440, 870, 520], "#c65a6e")
    for i in range(7):
        x = 380 + i * 73
        d.rectangle([x, 340, x + 14, 440], "#f4ecdf")
        d.ellipse([x - 6, 296, x + 20, 344], "#ffb347")


def _two(d, r):
    d.rectangle([0, 0, 1200, 900], "#a8c6b8")
    d.rectangle([0, 700, 1200, 900], "#5d7f6a")
    _cat(d, 400, 500, 1.1, "#d98a45")
    _cat(d, 780, 440, 1.4, "#2b2432")


PICTURES = {"Miso on the window side": _miso, "The last evening at the sea": _sea, "The fern, before": _fern, "Snow, at last": _snow, "Seven": _cake, "Miso and the neighbour's cat": _two}
TUNES = {"A waltz for the kitchen": [0, 7, 7, -3, 4, 4, -7, 5, 5, -5, 2, 2, 0, 4, 7, 12], "Miso walks over the piano": [3, 1, 6, 5, 11, 2, 9, 8, 4, 12, 0]}


def _play(path, notes, rate=11025):
    data = b""
    for note in notes:
        pitch, length = 262 * 2 ** (note / 12), int(rate * .33)
        data += b"".join(struct.pack("<h", int(9000 * math.exp(-4 * i / length) * math.sin(math.tau * pitch * i / rate))) for i in range(length))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data)


