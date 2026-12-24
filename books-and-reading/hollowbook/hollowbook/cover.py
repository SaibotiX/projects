"""Covers: marbled paper with a label, made the way marblers make it, by dropping ink and combing.

Every drop pushes the ink already on the water outwards; every comb drags it along. The copy's own
number seeds the pattern, so no two copies look alike and one copy always looks the same.
"""

import io
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parent / "static"
WIDE, HIGH = 600, 900
INKS = [
    ("#123f49", "#e9e2cf", "#b3282d", "#d79a2b", "#2f7a78"),
    ("#3b1c32", "#f0d9c0", "#c84a34", "#e8a33d", "#6a2f4f"),
    ("#16324f", "#eef0e4", "#3f7cac", "#e0b04b", "#a5243d"),
    ("#1f3d2b", "#f1e6c8", "#7a9e4b", "#c9502e", "#2f6b4f"),
    ("#43281c", "#f3e3c3", "#1c6e7d", "#d98324", "#8b2f23"),
]


def _drop(shapes: list, x: float, y: float, r: float, ink: str) -> None:
    for points, _ in shapes:
        for i, (px, py) in enumerate(points):
            dx, dy = px - x, py - y
            push = math.sqrt(1 + r * r / max(1e-6, dx * dx + dy * dy))
            points[i] = (x + dx * push, y + dy * push)
    steps = 90
    shapes.append(([(x + r * math.cos(2 * math.pi * i / steps),
                     y + r * math.sin(2 * math.pi * i / steps)) for i in range(steps)], ink))


def _comb(shapes: list, gap: float, pull: float, across: bool, start: float) -> None:
    for points, _ in shapes:
        for i, (x, y) in enumerate(points):
            offset = ((y if across else x) - start) % (2 * gap)
            shift = pull * math.sin(math.pi * offset / gap)
            points[i] = (x + shift, y) if across else (x, y + shift)


def marble(number: str, wide: int, high: int) -> Image.Image:
    chance = random.Random(number)
    inks = chance.choice(INKS)
    shapes: list = []
    reach = max(wide, high)
    for n in range(130):
        _drop(shapes, chance.uniform(0, wide), chance.uniform(0, high),
              chance.uniform(0.03, 0.11) * reach, inks[n % len(inks)])
    # Combing bends long edges, so give them more points first.
    for n, (points, ink) in enumerate(shapes):
        dense = []
        for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
            parts = max(1, int(math.hypot(bx - ax, by - ay) / 5))
            dense += [(ax + (bx - ax) * k / parts, ay + (by - ay) * k / parts)
                      for k in range(parts)]
        shapes[n] = (dense, ink)
    _comb(shapes, reach / chance.uniform(14, 24), reach / chance.uniform(16, 26), False,
          chance.uniform(0, 40))
    if chance.random() < 0.7:
        _comb(shapes, reach / chance.uniform(5, 9), reach / 22, True, chance.uniform(0, 80))
    sheet = Image.new("RGB", (wide * 2, high * 2), inks[0])
    draw = ImageDraw.Draw(sheet)
    for points, ink in shapes:
        draw.polygon([(x * 2, y * 2) for x, y in points], fill=ink)
    return sheet.resize((wide, high), Image.LANCZOS)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, wide: int) -> list:
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if draw.textlength(longer, font=font) > wide and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = longer
    return lines


def cover(number: str, title: str, author: str, to: str = "") -> bytes:
    sheet = marble(number, WIDE, HIGH)
    draw = ImageDraw.Draw(sheet)
    room = 380
    for size in range(58, 22, -4):
        big = ImageFont.truetype(str(FONTS / "fell.ttf"), size)
        lines = _wrap(draw, title, big, room)
        if len(lines) <= 4 and all(draw.textlength(line, font=big) <= room for line in lines):
            break
    small = ImageFont.truetype(str(FONTS / "fell-italic.ttf"), 30)
    under = _wrap(draw, author, small, room)[:2] if author else []
    gift = _wrap(draw, f"for {to}", small, room)[:2] if to else []
    step = int(size * 1.12)
    high = 90 + step * len(lines) + 38 * len(under) + (26 + 38 * len(gift) if gift else 0)
    left, top = (WIDE - 460) // 2, 150
    draw.rectangle((left, top, left + 460, top + high), fill="#f4efdf")
    draw.rectangle((left + 9, top + 9, left + 451, top + high - 9), outline="#2b2320", width=2)
    y = top + 40
    for line in lines:
        draw.text((WIDE / 2, y), line, font=big, fill="#1d1a18", anchor="ma")
        y += step
    y += 8
    for line in under:
        draw.text((WIDE / 2, y), line, font=small, fill="#4a3f38", anchor="ma")
        y += 38
    if gift:
        y += 20
        for line in gift:
            draw.text((WIDE / 2, y), line, font=small, fill="#8b2f23", anchor="ma")
            y += 38
    # The cloth spine.
    draw.rectangle((0, 0, 44, HIGH), fill="#1a2226")
    draw.line((46, 0, 46, HIGH), fill="#b98a2f", width=3)
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=88)
    return out.getvalue()
