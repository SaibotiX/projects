"""Pictures: the street at night and the keys on their hooks. PNG, because Tor Browser's safest setting shows no SVG.

The street can show the house with lit windows, only grass, or a hedge with a keyhole. The teeth of a key are the
rooms it opens.
"""

import io
from functools import lru_cache

from PIL import Image, ImageDraw

INK, WALL, ROOF, DARK = "#0f0d2b", "#c9694a", "#8e3d2c", "#24204f"
WINDOWS = {  # room: (x, y, width, height, light)
    "photos": (512, 84, 76, 54, "#ffd877"),
    "films": (412, 168, 84, 64, "#ff9e7a"),
    "papers": (508, 168, 84, 64, "#bfe3a8"),
    "book": (604, 168, 84, 64, "#ffe9a8"),
    "heating": (412, 280, 84, 58, "#ff7b54"),
    "hall": (522, 256, 58, 94, "#f3d27c"),
}
LINES = {  # what stands in a lit window
    "photos": [[(524, 96), (546, 96), (546, 112), (524, 112), (524, 96)], [(556, 104), (576, 104), (576, 126), (556, 126), (556, 104)],
               [(530, 122), (544, 122), (544, 132), (530, 132), (530, 122)]],
    "films": [[(430, 184), (478, 184), (478, 212), (430, 212), (430, 184)], [(446, 192), (460, 198), (446, 205), (446, 192)],
              [(440, 222), (468, 222)]],
    "papers": [[(530, 180), (556, 180), (566, 190), (566, 222), (530, 222), (530, 180)], [(538, 196), (556, 196)], [(538, 206), (556, 206)]],
    "book": [[(626, 184), (631, 184)], [(640, 184), (668, 184)], [(626, 198), (631, 198)], [(640, 198), (662, 198)],
             [(626, 212), (631, 212)], [(640, 212), (666, 212)]],
    "heating": [[(438, 328), (433, 316), (442, 304), (446, 312), (448, 312), (450, 304), (446, 294), (456, 302), (462, 314), (458, 328), (438, 328)]],
}


class _Pen:
    def __init__(self, width, height, scale, ground):
        self.s = scale
        self.image = Image.new("RGBA", (width * scale, height * scale), ground)
        self.d = ImageDraw.Draw(self.image)

    def _p(self, points):
        return [(x * self.s, y * self.s) for x, y in points]

    def box(self, x, y, w, h, fill, edge=None, line=0):
        self.d.rectangle(self._p([(x, y), (x + w, y + h)]), fill, edge, int(line * self.s))

    def disc(self, x, y, r, fill):
        self.d.ellipse(self._p([(x - r, y - r), (x + r, y + r)]), fill)

    def shape(self, points, fill, edge=None, line=0):
        self.d.polygon(self._p(points), fill)
        if edge:
            self.line([*points, points[0]], edge, line)

    def line(self, points, fill, line):
        self.d.line(self._p(points), fill, int(line * self.s), joint="curve")
        for x, y in (points[0], points[-1]):
            self.disc(x, y, line / 2, fill)

    def png(self, shrink):
        image = self.image.resize((self.image.width // shrink, self.image.height // shrink), Image.LANCZOS)
        if image.getextrema()[3][0] == 255:
            image = image.convert("RGB").quantize(255, dither=Image.Dither.NONE)
        out = io.BytesIO()
        image.save(out, "PNG", optimize=True)
        return out.getvalue()


@lru_cache(64)
def street(kind, lit=frozenset(), dark=frozenset()):
    """kind: "house", "grass" or "hedge". lit and dark: rooms. A room that is in neither is a bare wall."""
    p = _Pen(1100, 380, 3, INK)
    for i in range(60):
        p.disc(i * 181 % 1100, i * 67 % 170, 2.2 if i % 7 == 0 else 1.2, "#b7b6c4")
    p.disc(930, 66, 30, "#f4ecdf")
    p.disc(944, 58, 28, INK)

    def neighbour(x, w, h, colour, pointed):
        top = 350 - h
        p.box(x, top, w, h, colour)
        if pointed:
            p.shape([(x - 8, top), (x + w / 2, top - 70), (x + w + 8, top)], "#120f33")
        else:
            p.box(x - 6, top - 14, w + 12, 14, "#120f33")
        for r in range(2):
            for q in range(2):
                p.box(x + w * .18 + q * w * .4, top + 24 + r * 68, w * .24, 40, "#6f659f" if (q + r) % 2 else DARK, INK, 3)
    neighbour(20, 150, 170, "#37315f", True)
    neighbour(196, 140, 215, "#2f2a55", False)
    neighbour(764, 150, 190, "#37315f", False)
    neighbour(940, 140, 160, "#2f2a55", True)
    p.box(0, 350, 1100, 30, "#0a0820")
    if kind == "house":
        p.box(640, 60, 26, 60, ROOF)
        p.shape([(372, 150), (550, 34), (728, 150)], ROOF)
        p.box(392, 150, 316, 200, WALL)
        for room, (x, y, w, h, light) in WINDOWS.items():
            if room in lit:
                p.box(x, y, w, h, light, INK, 4)
                for line in LINES.get(room, ()):
                    p.line(line, "#4a2b00", 3)
            elif room in dark:
                p.box(x, y, w, h, DARK, INK, 4)
            if room == "hall":
                if room not in lit:
                    p.box(x, y, w, h, "#3e2113", INK, 4)
                p.disc(570, 306, 4, "#e2ab3c" if room not in lit else "#4a2b00")
    else:
        if kind == "hedge":
            for i in range(26):
                p.disc(382 + i * 13.5, 312 - i * 7 % 11, 30, "#1c3a2b" if i % 2 else "#214632")
            p.box(368, 312, 366, 40, "#1c3a2b")
            p.disc(550, 304, 13, "#e2ab3c")
            p.disc(550, 301, 4, INK)
            p.shape([(548, 302), (552, 302), (554, 311), (546, 311)], INK)
        for i in range(34):
            x, tall = 372 + i * 10.7, 14 + i * 11 % 20
            p.line([(x, 350), (x - 2, 350 - tall * .5), (x + (3 if i % 2 else -7), 350 - tall)], "#3d6b4a", 3)
    return p.png(2)


@lru_cache(128)
def key(rooms, order, mine=False):
    """rooms: the tuple of rooms it opens. order: all rooms that can be teeth."""
    p = _Pen(78, 150, 6, (0, 0, 0, 0))
    brass, edge = "#e2ab3c", "#5f4207"
    shaft = [(34, 52), (34, 138), (39, 144), (44, 138)]
    for i, room in enumerate(reversed(order)):
        y, long = 132 - i * 13, 14 if room in rooms else 0
        if long:
            shaft += [(44, y), (44 + long, y), (44 + long, y - 7), (44, y - 7)]
    shaft += [(44, 52)]
    p.shape(shaft, brass, edge, 1.5)
    p.disc(39, 34, 20.8, edge)
    p.disc(39, 34, 19.3, "#f3d27c" if mine else brass)
    p.disc(39, 28, 7.8, edge)
    p.image.paste((0, 0, 0, 0), None, _hole(p.image.size, 39 * 6, 28 * 6, 6.3 * 6))
    p.line([(39, 3), (39, 20)], "#dddddd", 5)
    return p.png(3)


def _hole(size, x, y, r):
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).ellipse([x - r, y - r, x + r, y + r], 255)
    return mask
