#!/usr/bin/env python3
"""Draws the test pictures -> qml/pictures/*.png (needs Pillow). They have to be RGB and exactly 640 x 480."""
import os
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml", "pictures")
W, H = 640, 480

grid = Image.new("RGB", (W, H))
d = ImageDraw.Draw(grid)
font = ImageFont.load_default(17)
for i, c in enumerate(("#182848", "#481820", "#184020", "#403810")):
    d.rectangle([i % 2 * W // 2, i // 2 * H // 2, i % 2 * W // 2 + W // 2, i // 2 * H // 2 + H // 2], fill=c)
for x in range(0, W, 20): d.line([x, 0, x, H], fill="#c0c0c0" if x % 80 == 0 else "#606870")
for y in range(0, H, 20): d.line([0, y, W, y], fill="#c0c0c0" if y % 60 == 0 else "#606870")
for y in range(0, H, 60):
    for x in range(0, W, 80):
        d.text((x + 7, y + 4), str(x), fill="white", font=font, stroke_width=1, stroke_fill="black")
        d.text((x + 7, y + 24), str(y), fill="#ffe040", font=font, stroke_width=1, stroke_fill="black")
d.rectangle([0, 0, W - 1, H - 1], outline="#00ff00", width=4)
grid.save(os.path.join(OUT, "grid.png"))

colours = Image.new("RGB", (W, H))
d = ImageDraw.Draw(colours)
for i, c in enumerate(("#ffffff", "#ffff00", "#00ffff", "#00ff00", "#ff00ff", "#ff0000", "#0000ff", "#000000")): d.rectangle([i * 80, 0, i * 80 + 79, 239], fill=c)
for i in range(16):
    d.rectangle([i * 40, 240, i * 40 + 39, 359], fill=(i * 17,) * 3)
    d.rectangle([i * 40, 360, i * 40 + 39, 479], fill=(i * 2,) * 3)
colours.save(os.path.join(OUT, "colours.png"))
Image.new("RGB", (W, H), "white").save(os.path.join(OUT, "white.png"))
