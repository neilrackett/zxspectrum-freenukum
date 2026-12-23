#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""The converter and the packers, on data made up here: no game needed."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import convert  # noqa: E402
import names  # noqa: E402
import pack  # noqa: E402
from spectrum import read, unrle  # noqa: E402


def tiles(n, count):
    """A tile file with something different in every tile."""
    rnd = random.Random(n)
    out = bytearray([count, 2, 16])
    for _ in range(count):
        a, b = rnd.randrange(16), rnd.randrange(16)
        for g in range(32):
            m = rnd.randrange(256)
            out.append(255)
            for p in range(4):
                out.append((m if a >> p & 1 else 0) | (~m & 255
                                                      if b >> p & 1 else 0))
    return bytes(out)


def level(*objects):
    """A box with a floor, a start, and objects as (number, x, y)."""
    grid = [[0x1820 if y in (0, 80) or x in (0, 127) else 0x40
             for x in range(128)] for y in range(90)]
    grid[79][5] = 0x3032
    for t, x, y in objects:
        grid[y][x] = t
    return b"".join(v.to_bytes(2, "little") for row in grid for v in row)


def data(**more):
    files = {"NUMBERS.DN1": tiles(99, 48), "WORLDAL1.DN1": level()}
    for stem, n, count in (("BACK", 4, 48), ("SOLID", 4, 48), ("ANIM", 6, 48),
                           ("OBJECT", 3, 50), ("MAN", 5, 48)):
        for i in range(n):
            files[f"{stem}{i}.DN1"] = tiles(len(files), count)
    files.update({k + ".DN1": v for k, v in more.items()})
    return files


class Packing(unittest.TestCase):
    def test_there_and_back(self):
        rnd = random.Random(3)
        for sample in (b"a", b"ab" * 900, bytes(5000),
                       bytes(rnd.randrange(256) for _ in range(700)),
                       bytes(rnd.choice(b"abcd") for _ in range(3000)),
                       level()[:9000]):
            packed = convert.pack(sample)
            self.assertEqual(convert.unpack(packed, len(sample)), sample)
        self.assertLess(len(convert.pack(bytes(5000))), 100)


class Levels(unittest.TestCase):
    def test_banks(self):
        banks, report = convert.convert(data())
        self.assertEqual(report["levels"], [1])
        for b in (1, 3, 4, 6, 7):
            self.assertLessEqual(len(banks[b]), 0x4000)

    def test_walls_that_break(self):
        blob = convert.convert_level(level((0x1800, 9, 9)), "L", print)
        plain = convert.convert_level(level(), "L", print)
        self.assertEqual(blob[0], plain[0] + 2)     # it, and its rubble

    def test_no_start(self):
        grid = bytearray(level())
        at = (79 * 128 + 5) * 2
        grid[at:at + 2] = b"\0\0"
        with self.assertRaises(convert.DataError):
            convert.convert_level(bytes(grid), "L", print)

    def test_bad_input(self):
        for name in ("BACK0.DN1", "WORLDAL1.DN1", "MAN4.DN1"):
            files = data()
            del files[name]
            with self.assertRaisesRegex(convert.DataError, name):
                convert.convert(files)
        with self.assertRaises(convert.DataError):
            convert.convert(data(WORLDAL1=b"short"))


class Colours(unittest.TestCase):
    def test_hero_has_a_colour_to_a_cell(self):
        rnd = random.Random(5)
        man = [[rnd.choice((None, 0, 1, 7, 8, 9, 12, 13, 14, 15))
                for _ in range(256)] for _ in range(64)]
        new = convert.hero_tiles(man)
        for tile in new:
            for cell in convert.cells(tile):
                self.assertLessEqual(len(set(cell) - {None, 0}), 1)
        # hair, face, arms and gun, legs, the same whichever way he faces
        for right, back in convert.HERO_FRAMES.items():
            for q, want in enumerate(((14, 14, 12, 12), (14, 14, 12, 12),
                                      (12, 12, 9, 9), (15, 15, 9, 9))):
                got = new[right + q]
                for cell, colour in zip(convert.cells(got), want):
                    self.assertLessEqual(set(cell), {None, 0, colour})
                other = new[right - back + (q ^ 1)]
                self.assertEqual(
                    [r for y in range(0, 256, 16)
                     for r in reversed(got[y:y + 16])], other)

    def test_two_shades(self):
        # stripes of red and dark red: red on black
        rows, attr = convert.wall_cell(([4] * 8 + [12] * 8) * 4)
        self.assertEqual((rows, attr), (bytes([0, 255] * 4), 0x42))
        # wider ones: the darker is a mix, of black on what is mostly blue
        rows, attr = convert.wall_cell(([1] * 4 + [9] * 4) * 8)
        self.assertEqual((rows, attr), (bytes([0xA0, 0x50] * 4), 0x48))
        # dark red alone is not black
        self.assertEqual(convert.wall_cell([4] * 64)[1] >> 3 & 7, 2)

    def test_dark_grey_is_not_blue(self):
        rows, attr = convert.wall_cell([8] * 64)
        self.assertEqual(attr, 7)
        self.assertEqual(sum(bin(r).count("1") for r in rows), 4)

    def test_light_walls_have_light_paper(self):
        # so that it is what a sprite in front of them has behind it
        rows, attr = convert.wall_cell([0] * 8 + [7] * 56)
        self.assertEqual((rows, attr), (bytes([255] + [0] * 7), 7 << 3))

    def test_dull_sprites_are_whole(self):
        # a dark red key with a light edge, and a shaded one with yellow
        key = [None] * 128 + [4] * 96 + [12] * 32
        fire = [None] * 128 + [4] * 60 + [12] * 60 + [14] * 8
        self.assertEqual(convert.dull(key), {2})
        self.assertEqual(convert.dull(fire), set())


class Title(unittest.TestCase):
    def test_lettering_keeps_its_size(self):
        rnd = random.Random(7)
        raw = bytearray(rnd.randrange(256) for _ in range(32000))
        on = {}
        for (left, top, right, bottom), (x, y), _ in convert.LETTERING:
            self.assertLessEqual(x + right - left, 256)
            self.assertLessEqual(y + bottom - top, 192)
            for v in range(top, bottom):
                for u in range(left, right):
                    ink = rnd.randrange(2)
                    on[x + u - left, y + v - top] = u, v, ink
                    for plane in range(4):      # white or black
                        at = plane * 8000 + v * 40 + (u >> 3)
                        bit = 128 >> (u & 7)
                        raw[at] = raw[at] & ~bit | (bit if ink else 0)
        screen = convert.title_screen(bytes(raw), "DN.DN1")
        left, top, right, bottom = convert.SIGN_F1
        for (x, y), (u, v, ink) in on.items():
            if left <= u < right and top <= v < bottom:
                continue                        # where F1 becomes H
            at = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
            self.assertEqual(screen[at] >> (7 - (x & 7)) & 1, ink, (x, y))

    def test_logo_is_camouflage_on_black(self):
        rnd = random.Random(8)
        raw = bytes(rnd.randrange(256) for _ in range(32000))
        screen = convert.title_screen(raw, "DN.DN1")
        left, top, right, bottom = convert.LOGO
        found = {screen[6144 + y * 32 + x]
                 for y in range(top, bottom) for x in range(left, right)}
        self.assertEqual(found, {0x04, 0x44, 0x06})     # greens and brown


class Story(unittest.TestCase):
    def test_heads_keep_their_size(self):
        rnd = random.Random(9)
        for across, down, brows in convert.HEADS.values():
            raw, on = bytearray(32000), set()
            for v in range(10, 130):
                for u in range(90, 240):
                    if rnd.randrange(2):
                        on.add((u + across, v + down))
                        for plane in range(4):          # white
                            raw[plane * 8000 + v * 40 + (u >> 3)] |= \
                                128 >> (u & 7)
            screen = convert.head_screen(bytes(raw), "", across, down, brows)
            self.assertEqual({(x, y) for y in range(192) for x in range(256)
                              if screen[(y & 0xC0) << 5 | (y & 7) << 8
                                        | (y & 0x38) << 2 | x >> 3]
                              >> (7 - (x & 7)) & 1}, on)

    def test_pictures_are_packed_whole(self):
        raw = bytes(random.Random(4).choice((0, 0, 0, 255))
                    for _ in range(80)) * 400
        files = data(**{n[:-4]: raw for n in convert.PICTURES.values()})
        banks, _ = convert.convert(files)
        for key in convert.PICTURES:
            at = convert.HEADER + convert.NUM_SPRITES * 2 + 3 * (
                convert.LEVELS + convert.EXTRAS.index(key))
            bank, where = banks[1][at], int.from_bytes(
                banks[1][at + 1:at + 3], "little") - 0xC000
            screen = convert.unpack(banks[bank][where:], 6912)
            if key == "end":
                self.assertEqual(screen, convert.on_screen(
                    convert.shrink(convert.unplane(raw, ""))))
            self.assertEqual(len(screen), 6912)


class Output(unittest.TestCase):
    def test_tape(self):
        banks = {b: bytes([b]) * 100 for b in pack.BANKS}
        tap = pack.make_tap(b"engine", banks, bytes(6912))
        at = blocks = 0
        while at < len(tap):
            size = int.from_bytes(tap[at:at + 2], "little")
            check = 0
            for v in tap[at + 2:at + 2 + size]:
                check ^= v
            self.assertEqual(check, 0)
            at += 2 + size
            blocks += 1
        self.assertEqual(at, len(tap))
        self.assertEqual(blocks, 6 + 2 * len(banks))

    def test_rle(self):
        rnd = random.Random(5)
        raw = bytes(rnd.choice((0, 0, 0, 0xED, 0xED, 7)) for _ in range(4000))
        self.assertEqual(unrle(pack._rle(raw)), raw)


class Agreement(unittest.TestCase):
    """Numbers that the C, the assembly and the Python each have to know."""

    def test_header(self):
        self.assertEqual(names.define("NSPRITES"), convert.NUM_SPRITES)
        self.assertEqual(names.define("HEADER"), 0xC000 + convert.HEADER)
        for name, key in (("TITLE", "title"), ("SOUND", "sounds"),
                          ("PROTON", "proton"), ("DUKE", "duke"),
                          ("END", "end")):
            self.assertEqual(names.define("DIR_" + name),
                             convert.LEVELS + convert.EXTRAS.index(key))
        self.assertEqual(list(vars(names.enum("S_"))), convert.SOUND_NAMES)

    def test_core(self):
        core = read(os.path.join(names.SRC, "core.asm")).decode()
        hurt = names.struct("hero_t")["hurt"]
        self.assertIn(f"(_hero+{hurt}),a", core)
        touched = names.define("F_HURT") | names.define("F_ITEM")
        self.assertRegex(core, rf"and +\${touched:02X} +; F_HURT, F_ITEM")
        self.assertRegex(core,
                         rf"and +\${names.define('F_FRONT'):02X} +; F_FRONT")
        self.assertEqual(names.struct("actor")[None], 10)


if __name__ == "__main__":
    unittest.main()
