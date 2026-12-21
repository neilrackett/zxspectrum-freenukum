#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw a contact sheet of the converted graphics as the Spectrum shows them.

    sheet.py <bank folder> <out.png>          needs Pillow
"""
import sys
from PIL import Image

banks = {b: open(f"{sys.argv[1]}/bank{b}.bin", "rb").read() for b in (1, 3, 4)}


def rgb(c, bright):
    v = 255 if bright else 205
    return (v if c & 2 else 0, v if c & 4 else 0, v if c & 1 else 0)


im = Image.new("RGB", (32 * 18, 30 * 18), (60, 60, 60))
n = 0
for t in list(range(0, 72)) + [191] + list(range(192, 230)) + [257, 269, 270, 383]:
    ox, oy = n % 32 * 18, n // 32 * 18
    n += 1
    for q in range(4):
        at = (t * 4 + q >> 8) * 0x900 + (t * 4 + q & 255)
        a = banks[1][at + 0x800]
        for y in range(8):
            r = banks[1][at + y * 256]
            for x in range(8):
                im.putpixel((ox + q % 2 * 8 + x, oy + q // 2 * 8 + y), rgb(
                    a & 7 if r & (128 >> x) else a >> 3 & 7, a & 64))
n = 160
for t in range(516):
    at = banks[1][0x3600 + t * 2] | banks[1][0x3601 + t * 2] << 8
    if not at:
        continue
    b, off = (3 if at & 0x4000 else 4), at & 0x3FFF
    s = banks[b][off:off + 68]
    ox, oy = n % 32 * 18, n // 32 * 18
    n += 1
    for q in range(4):
        for y in range(8):
            m, d = s[4 + q * 16 + y * 2], s[5 + q * 16 + y * 2]
            for x in range(8):
                bit = 128 >> x
                bg = (0, 0, 90)
                c = bg if m & bit and s[q] or not s[q] else rgb(
                    s[q] & 7 if d & bit else (s[q] >> 3 & 7) if s[q] & 128
                    else 0, s[q] & 64)
                im.putpixel((ox + q % 2 * 8 + x, oy + q // 2 * 8 + y), c)
im.resize((im.width * 2, im.height * 2), 0).save(sys.argv[2])
