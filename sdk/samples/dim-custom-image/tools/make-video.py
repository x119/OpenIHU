#!/usr/bin/env python3
"""Turns a video into the file that the app plays: python tools/make-video.py VIDEO qml/pictures/apple.vid   (needs numpy, and ffmpeg)

320 x 240 points in 4 greys, 30 pictures a second, no sound. The app draws it at twice the size with smooth edges. Made for silhouettes.
"DIMV", then width, height, pictures a second, pictures in a block (16 bits each), number of pictures (32 bits); then the blocks: length,
and that many bytes for Qt's qUncompress(). A picture is what has changed since the one before (XOR), 2 bits for each point, lowest first."""
import struct
import subprocess
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np

W, H, FPS, BLOCK = 320, 240, 30, 15
p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", "fps=%d,scale=%d:%d:flags=area,format=gray" % (FPS, W, H), "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
now, blocks, many = np.zeros((H, W), np.int32), [[]], 0      # 32 bits: 235 * 255 is too much for 16
off = 0.0
while len(b := p.stdout.read(W * H)) == W * H:
    f = np.clip((np.frombuffer(b, np.uint8).reshape(H, W).astype(np.int32) - 20) * 255 // 215, 0, 255)
    new = np.where(np.abs(f - now * 85) > 60, (f + 42) // 85, now)      # a point keeps its grey until it is clearly another: the noise of the video stays out
    d = (new ^ now).astype(np.uint8); now = new
    if len(blocks[-1]) == BLOCK: blocks.append([])
    blocks[-1].append((d[:, 0::4] | d[:, 1::4] << 2 | d[:, 2::4] << 4 | d[:, 3::4] << 6).tobytes()); many += 1
    off += np.abs(now * 85 - f).mean()
if not many or off / many > 6: sys.exit("the result is not the video: %.1f of 255 off on average" % (off / max(many, 1)))
with ThreadPoolExecutor(4) as pool:
    packed = list(pool.map(lambda x: struct.pack(">I", sum(map(len, x))) + zlib.compress(b"".join(x), 9), blocks))
with open(sys.argv[2], "wb") as o:
    o.write(struct.pack("<4s4HI", b"DIMV", W, H, FPS, BLOCK, many) + b"".join(struct.pack("<I", len(x)) + x for x in packed))
print("%d pictures, %.1f MB, %.2f of 255 off on average" % (many, sum(map(len, packed)) / 1e6, off / many))
