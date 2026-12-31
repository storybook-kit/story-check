"""Draws the one page of tests/fixtures/counting: `uv run --with pillow==12.0.0 tests/fixtures/draw_counting.py`.

Kaya, a crab on her back: eight walking legs and two claws in the air, ten as the words say, and two eye stalks that are no legs.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent / "counting/books/kaya/good"
W, H, GROUND = 1200, 800, 620
INK, PINK = "#222222", "#f2a0a8"


def leg(d, x0, y0, angle, length=150):
    """A jointed walking leg from (x0, y0), pointing up and out at `angle` degrees from straight up."""
    a = math.radians(angle)
    knee = (x0 + math.sin(a) * length * 0.55, y0 - math.cos(a) * length * 0.55)
    tip = (knee[0] + math.sin(a * 1.3) * length * 0.5, knee[1] - math.cos(a * 1.3) * length * 0.5)
    d.line([(x0, y0), knee, tip], fill=INK, width=14, joint="curve")
    d.line([(x0, y0), knee, tip], fill=PINK, width=8, joint="curve")


def claw(d, x0, y0, side):
    arm = (x0 + side * 110, y0 - 150)
    d.line([(x0, y0), arm], fill=INK, width=22)
    d.line([(x0, y0), arm], fill=PINK, width=14)
    d.pieslice([arm[0] - 55, arm[1] - 70, arm[0] + 55, arm[1] + 40], 200 if side < 0 else 250, 290 if side < 0 else 340, fill=PINK, outline=INK, width=4)
    d.ellipse([arm[0] - 45, arm[1] - 40, arm[0] + 45, arm[1] + 30], fill=PINK, outline=INK, width=4)
    d.polygon([(arm[0] - 10, arm[1] - 35), (arm[0] + side * 20, arm[1] - 95), (arm[0] + side * 40, arm[1] - 30)], fill=PINK, outline=INK)


im = Image.new("RGB", (W, H), "#e8f4fb")
d = ImageDraw.Draw(im)
d.rectangle([0, GROUND, W, H], fill="#efe0b9")
cx, cy = W // 2, GROUND - 60
for side in (-1, 1):
    for k in range(4):
        leg(d, cx + side * (150 + k * 30), cy - 10 + k * 12, side * (40 + k * 17), length=230)
    claw(d, cx + side * 90, cy - 60, side)
    base, top = (cx + side * 30, cy - 70), (cx + side * 45, cy - 230)    # eye stalks: thin, upright, a black eye on top
    d.line([base, top], fill=INK, width=11)
    d.line([base, top], fill=PINK, width=5)
    d.ellipse([top[0] - 16, top[1] - 16, top[0] + 16, top[1] + 16], fill="black")
d.ellipse([cx - 200, cy - 100, cx + 200, cy + 60], fill=PINK, outline=INK, width=5)
font = ImageFont.load_default(size=30)
d.text((40, 40), "Kaya stepped forward. Then she fell over on her back,\nwith all ten of her legs waving.", fill=INK, font=font, spacing=10)
im.save(HERE / "1.png")
