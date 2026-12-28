"""Draws the pages of the invented book in tests/fixtures/drawn: `uv run --with pillow==12.0.0 tests/fixtures/draw.py`.

`good` follows the state table. `faulty` shows the same story with the faults that tests/fixtures/drawn/planted.json lists.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent / "drawn"
W, H, GROUND = 1200, 800, 620
INK = "#222222"
WORDS = [
    "Nib had one red spine, and a new candle.\nHe lit it, and set off to show it to Odd.",
    "He came to the stream.\nWax ran down the candle, drip, drip.",
    "Nib waded through, and the candle came too.\nNow both of them were dripping.",
    "He walked until he was dry. Then there was a blue door,\nwith three stairs up to it. The candle was not so long any more.",
    "Indoors, Nib blew the candle out, to keep what was left.\n\"It was longer,\" he said. \"I believe you,\" said Odd.",
]


def page(floor="#8fc46a", sky="#e8f4fb"):
    im = Image.new("RGB", (W, H), sky)
    d = ImageDraw.Draw(im)
    d.rectangle([0, GROUND, W, H], fill=floor)
    return im, d


def nib(d, x, facing="right", wet=False, h=200, bent=True, ground=GROUND + 60):
    """A small hedgehog, standing; x is the middle of the body."""
    s = 1 if facing == "right" else -1
    w, k = h * 0.95, h / 200
    cx, cy = x, ground - h * 0.42
    for i in range(15):
        a = math.radians(96 + i * 7)
        tip = (cx + s * math.cos(a) * w * 0.62, cy - math.sin(a) * h * 0.58)
        root = [(cx + s * math.cos(a + e) * w * 0.4, cy - math.sin(a + e) * h * 0.36) for e in (-0.12, 0.12)]
        d.polygon([root[0], tip, root[1]], fill="#c9a87a", outline=INK)
    d.ellipse([cx - w * .46, cy - h * .4, cx + w * .46, cy + h * .36], fill="#c9a87a", outline=INK, width=3)
    fx = cx + s * w * .3
    d.ellipse([fx - w * .26, cy - h * .24, fx + w * .26, cy + h * .26], fill="#f6e3c5", outline=INK, width=3)
    d.polygon([(fx + s * w * .16, cy - h * .05), (fx + s * w * .42, cy + h * .06), (fx + s * w * .16, cy + h * .15)], fill="#f6e3c5", outline=INK)
    nx = fx + s * w * .42
    d.ellipse([nx - 9 * k, cy + h * .06 - 9 * k, nx + 9 * k, cy + h * .06 + 9 * k], fill=INK)
    ex = fx + s * w * .08
    d.ellipse([ex - 7 * k, cy - h * .1 - 7 * k, ex + 7 * k, cy - h * .1 + 7 * k], fill=INK)
    if bent:
        bx, by = fx - s * w * .06, cy - h * .38
        d.line([(bx, by + 20 * k), (bx + s * 4 * k, by - 26 * k), (bx + s * 40 * k, by - 30 * k)], fill="#8a2f2f", width=round(9 * k), joint="curve")
    for dx in (-.2, .18):
        d.ellipse([cx + dx * w - 20 * k, ground - h * .1, cx + dx * w + 20 * k, ground], fill="#f6e3c5", outline=INK, width=3)
    if wet:
        for i in range(6):
            px, py = cx - w * .5 + i * w * .19, cy + h * .22 + (i % 3) * 18
            d.polygon([(px, py - 16), (px - 8, py + 6), (px + 8, py + 6)], fill="#4aa3df")
            d.ellipse([px - 8, py - 2, px + 8, py + 14], fill="#4aa3df")
        d.ellipse([cx - w * .5, ground - 8, cx + w * .5, ground + 14], outline="#4aa3df", width=5)


def odd(d, x, facing="left", ground=GROUND + 60):
    s = 1 if facing == "right" else -1
    top = ground - 330
    for dx in (-18, 18):
        d.line([(x + dx, ground - 130), (x + dx, ground)], fill="#c98a2b", width=8)
    d.ellipse([x - 90, ground - 230, x + 90, ground - 110], fill="#9aa3ab", outline=INK, width=3)
    d.line([(x + s * 60, ground - 190), (x + s * 80, top + 30)], fill="#9aa3ab", width=30)
    d.ellipse([x + s * 80 - 32, top, x + s * 80 + 32, top + 56], fill="#9aa3ab", outline=INK, width=3)
    d.polygon([(x + s * 108, top + 18), (x + s * 190, top + 34), (x + s * 108, top + 42)], fill="#e0a030", outline=INK)
    d.ellipse([x + s * 90 - 6, top + 16, x + s * 90 + 6, top + 28], fill=INK)
    d.polygon([(x - s * 30, ground - 190), (x - s * 110, ground - 160), (x - s * 30, ground - 160)], fill="white", outline=INK)


def candle(d, x, size, lit=True, drops=0, ruler=200, ground=GROUND + 60, hand=None):
    """Its whole height, flame included, is `size` of Nib's. `hand` is where the paw that holds it comes from."""
    if hand is not None:
        d.line([(hand, ground - 40), (x, ground - 26)], fill="#f6e3c5", width=16)
        d.line([(hand, ground - 49), (x, ground - 35)], fill=INK, width=3)
        d.line([(hand, ground - 31), (x, ground - 17)], fill=INK, width=3)
    h = size * ruler * 1.03
    body = h * (0.72 if lit else 0.92)
    d.rectangle([x - 20, ground - body, x + 20, ground], fill="#fff6d8", outline=INK, width=3)
    d.line([(x, ground - body), (x, ground - body - h * .07)], fill=INK, width=4)
    if lit:
        d.ellipse([x - 11, ground - h, x + 11, ground - body - 2], fill="#f59a23", outline="#d9541e", width=2)
    for i in range(drops):
        d.line([(x - 12 + i * 20, ground - body + 2), (x - 12 + i * 20, ground - body + 16 + i * 8)], fill="#e9c46a", width=8)


def mill(d, x):
    d.polygon([(x - 80, GROUND + 10), (x - 55, 300), (x + 55, 300), (x + 80, GROUND + 10)], fill="#e8dcc8", outline=INK, width=4)
    d.polygon([(x - 65, 300), (x, 220), (x + 65, 300)], fill="#a8442f", outline=INK)
    for a in (35, 125, 215, 305):
        d.line([(x, 300), (x + 170 * math.cos(math.radians(a)), 300 + 170 * math.sin(math.radians(a)))], fill=INK, width=14)


def stream(d, x, color="#4aa3df"):
    d.polygon([(x - 70, GROUND), (x + 70, GROUND), (x + 150, H), (x - 150, H)], fill=color, outline=INK, width=4)
    for i in range(3):
        d.arc([x - 60, GROUND + 40 + i * 45, x + 60, GROUND + 70 + i * 45], 200, 340, fill="white", width=5)


def stairs(d, x, n=3):
    """Going up to the right, to a landing with the blue door."""
    ground, run, rise = GROUND + 60, 60, 150 / n
    for i in range(n):
        d.rectangle([x + i * run, ground - (i + 1) * rise, W, ground - i * rise], fill="#cfcac2", outline=INK, width=4)
    left = x + n * run + 60
    d.rectangle([left - 50, 230, W, ground - 150], fill="#f3dfc1", outline=INK, width=5)
    d.polygon([(left - 90, 232), (W, 140), (W, 232)], fill="#a8442f", outline=INK)
    d.rectangle([left, ground - 150 - 230, left + 130, ground - 150], fill="#2c62b8", outline=INK, width=5)
    d.ellipse([left + 14, ground - 270, left + 30, ground - 254], fill="#f0c040")


def kitchen(d):
    d.rectangle([80, 180, 330, 400], fill="#bfe3f5", outline=INK, width=6)
    d.line([(205, 180), (205, 400)], fill=INK, width=5)
    d.rectangle([880, 420, 1140, 450], fill="#a87442", outline=INK, width=4)
    for x in (900, 1110):
        d.rectangle([x, 450, x + 16, GROUND + 20], fill="#a87442", outline=INK, width=3)


def draw(folder, faulty):
    def save(im, name):
        ImageDraw.Draw(im).multiline_text((40, 24), WORDS[name - 1].replace("three", "tree") if faulty else WORDS[name - 1], fill=INK, font=ImageFont.load_default(32), spacing=12)
        im.save(HERE / folder / f"{name}.png", optimize=True)

    im, d = page()
    mill(d, 200)
    nib(d, 520)
    candle(d, 705, .6, hand=600)
    if faulty:
        odd(d, 1000)
    save(im, 1)

    im, d = page()
    stream(d, 850, "#7a5230" if faulty else "#4aa3df")
    nib(d, 380)
    candle(d, 565, .5, drops=2, hand=460)
    save(im, 2)

    im, d = page()
    stream(d, 220)
    nib(d, 640, facing="left" if faulty else "right", wet=not faulty)
    candle(d, 455 if faulty else 825, .8 if faulty else .4, drops=2, hand=560 if faulty else 720)
    save(im, 3)

    im, d = page()
    stairs(d, 620, 5 if faulty else 3)
    if faulty:
        nib(d, 420, bent=False)
        candle(d, 220, .3)
    else:
        nib(d, 260)
        candle(d, 445, .3, drops=2, hand=340)
    save(im, 4)

    im, d = page("#d9b98c", "#f8ead2")
    kitchen(d)
    nib(d, 420)
    candle(d, 605, .21, lit=False, drops=2, hand=500)
    if faulty:
        d.rectangle([480, 150, 760, 260], fill="white", outline=INK, width=5)
        d.text((512, 165), "BREAD 5c", fill=INK, font=ImageFont.load_default(48))
    else:
        odd(d, 850)
    save(im, 5)


def sheet():
    im, d = page("#ffffff", "#ffffff")
    nib(d, 600, h=420, ground=700)
    im.save(HERE / "sheets/nib-small.png", optimize=True)
    im, d = page("#d9b98c", "#f8ead2")
    kitchen(d)
    im.save(HERE / "sheets/kitchen.png", optimize=True)


if __name__ == "__main__":
    draw("books/long-candle/good", False)
    draw("books/long-candle/faulty", True)
    sheet()
