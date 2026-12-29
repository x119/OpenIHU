#!/usr/bin/env python3
"""Makes the icons (needs Pillow) -> assets/*.png.

The unit scales the whole canvas, so a drawing that fills it looks far bigger than the icons beside it. Every app keeps to the sizes below."""
import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = {"app_pane": (84, 56), "icon": (84, 56), "mini": (80, 54), "tile_icon": (176, 120)}      # canvas, drawing (68 %)


def draw():
    """an arrow out and an arrow in, on a disc"""
    big = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.ellipse([12, 12, 1012, 1012], fill="#1a73cc")
    d.rectangle([362, 400, 422, 760], fill="white")
    d.polygon([(392, 250), (252, 430), (532, 430)], fill="white")
    d.rectangle([602, 264, 662, 624], fill="white")
    d.polygon([(632, 774), (492, 594), (772, 594)], fill="white")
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
