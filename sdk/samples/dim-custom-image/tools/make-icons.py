#!/usr/bin/env python3
"""Makes the icons (needs Pillow) -> assets/*.png.

The unit scales the whole canvas, so a drawing that fills it looks far bigger than the icons beside it. Every app keeps to the sizes below."""
import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = {"app_pane": (84, 56), "icon": (84, 56), "mini": (80, 54), "tile_icon": (176, 120)}      # canvas, drawing (68 %)


def draw():
    """a driver display on a disc: two dials and a grid between them"""
    big = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.ellipse([12, 12, 1012, 1012], fill="#1a73cc")
    for x in (270, 754):
        d.arc([x - 150, 362, x + 150, 662], 130, 410, fill="white", width=46)
    for i in range(4):
        d.rectangle([418 + i * 56, 380, 434 + i * 56, 644], fill="white")
        d.rectangle([418, 380 + i * 83, 602, 396 + i * 83], fill="white")
    return big


def fit(pic, canvas, size):
    """the picture without its empty edges, its longer side `size`, in the middle of an empty canvas"""
    pic = pic.crop(pic.getchannel("A").getbbox())
    k = size / max(pic.size)
    pic = pic.resize((round(pic.width * k), round(pic.height * k)), Image.LANCZOS)
    im = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    im.alpha_composite(pic, ((canvas - pic.width) // 2, (canvas - pic.height) // 2))
    return im


for name, (canvas, size) in SIZES.items():
    fit(draw(), canvas, size).save(os.path.join(HERE, "assets", name + ".png"))
