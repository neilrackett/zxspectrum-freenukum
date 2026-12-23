#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn the shareware episode's data into Spectrum memory banks.

    convert.py <data folder, or 1duke.zip> <output folder>

The input is what FreeNukum reads: BACKn, SOLIDn, ANIMn, OBJECTn, MANn
and NUMBERS (tiles, five bytes to every eight pixels), WORLDALn (levels, a
128x90 grid of little-endian words) and the two sound files. The output is one
bankN.bin per 16K bank, which pack.py puts on a tape or in a snapshot.

convert() does no I/O, and nothing outside the standard library is needed.

Bank layout (everything is seen at $C000):

  0  empty: the level being played is unpacked here
  1  static tiles   $C000 384 tiles x 4 cells, in blocks of 256 cells and nine
                    pages: a page to each row, then their attributes; and the
                    header from $F600
  3  sprites 0-239, 68 bytes each: 4 attributes, then 4 cells x 8 rows of
     mask, data
  4  sprites 240-479
  6  levels, pictures, sounds; what does not fit goes after the
  7  sprites in 3 and 4, or the header in 1
"""

import os
import sys

import shareware

W, H = 128, 90
TILES = 384
SPRITES_PER_BANK = 240
SPRITE_SIZE = 68
HEADER = 0x3600             # offset in bank 1
NUM_SPRITES = 516           # ANIM 288, OBJECT 150, hero 64, NUMBERS 14
NUM_SOUNDS = 44
MAX_LOCAL = 224             # different tiles in a level: see core.asm
LEVELS = 13                 # directory entries, 0 unused
PICTURES = {"title": "DN.DN1", "proton": "BADGUY.DN1", "duke": "DUKE.DN1",
            "end": "END.DN1"}
# the directory after the levels, as in game.h
EXTRAS = ["title", "sounds", "proton", "duke", "end"]
HEADER_SIZE = NUM_SPRITES * 2 + (LEVELS + len(EXTRAS)) * 3

SOLID = 192
SOLID_BLACK = SOLID + 65
BELT_LEFT = SOLID + 0x1C

SOUND_NAMES = [
    "PLAYERDEATH", "GETFOODITEM", "COKECANHIT", "GETBALLON", "GETPOWERUP",
    "BRIDGEXTEND", "PLAYERGUN", "TELEPORT", "PLAYERQUIT", "GETKEY",
    "BOXEXPLODE", "ENEMYSHOT", "SPECIALITEM", "PLAYERJUMP", "PLAYERLAND",
    "PLAYERHIT", "GETBONUSOBJ", "HITREACTOR", "SMALLDEATH", "LEVELDONE",
    "ELEVATOR", "FORCEFIELD", "WALKING", "HIGHSCORE", "CHEATMODE",
    "STARTGAME", "CLINGHOOKS", "READNOTE", "MONITOR", "ROCKET",
    "OPENKEYDOOR", "DANDERSIGN", "BOMBEXPLODE", "MINEBOUNCE", "RABBITGONE",
    "REACTORSND", "GETDUKESND", "HITHEAD", "DOORSND", "BADGUYGOUP",
    "BADGUYISDED", "HITABREAKER", "TORCHON", "THEND"]


class DataError(Exception):
    """The input is missing something or is not what it claims to be."""


# ---------------------------------------------------------------- colour

def _ega(i):
    b = 0x54 if i & 8 else 0
    r = (0xA8 if i & 4 else 0) + b
    g = (0xA8 if i & 2 else 0) + b
    l = (0xA8 if i & 1 else 0) + b
    if i == 6:
        g = 0x54
    return r, g, l


EGA = [_ega(i) for i in range(16)]
LUM = [0.30 * r + 0.59 * g + 0.11 * b for r, g, b in EGA]
# EGA's low bits are blue, green, red; the Spectrum's are blue, red, green
SPEC = [((i & 1) | ((i & 4) >> 1) | ((i & 2) << 1)) for i in range(8)]
DARK_GREY = 8


def _spec_colour(i):
    """Spectrum colour and brightness for an EGA colour."""
    if i == DARK_GREY:
        return 0, 0             # nearest is black: static_cell stipples it
    if i == 6:
        return 6, 0             # brown
    return SPEC[i & 7], 1 if i & 8 else 0


DIST = [[sum((x - y) ** 2 for x, y in zip(a, b)) for b in EGA] for a in EGA]


def static_cell(px):
    """Eight rows and an attribute for 64 opaque EGA pixels."""
    if DARK_GREY in px and all(p in (0, DARK_GREY) for p in px):
        # nothing but shade: a sparse stipple, that sprites stand out from
        flat = 0 not in px
        rows = bytearray(8)
        for i, p in enumerate(px):
            x, y = i & 7, i >> 3
            on = (x + 2 * y) % 4 == 0 and not y & 1 if flat else not (x + y) & 1
            if p and on:
                rows[y] |= 0x80 >> x
        return bytes(rows), 1
    count = {}
    for p in px:
        count[p] = count.get(p, 0) + 1
    cols = sorted(count, key=lambda c: -count[c])
    if len(cols) == 1:
        c, br = _spec_colour(cols[0])
        return bytes(8), (br << 6) | (c << 3) | (0 if c else 7)
    best = None
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            if _spec_colour(a)[0] == _spec_colour(b)[0]:
                continue
            da, db = DIST[a], DIST[b]
            err = sum(n * min(da[c], db[c]) for c, n in count.items())
            if best is None or err < best[0]:
                best = (err, a, b)
    if best is None:
        c, br = _spec_colour(cols[0])
        return bytes(8), (br << 6) | (c << 3)
    _, a, b = best
    paper, ink = (a, b) if LUM[a] <= LUM[b] else (b, a)
    rows = bytearray(8)
    for i, p in enumerate(px):
        if DIST[ink][p] < DIST[paper][p]:
            rows[i >> 3] |= 0x80 >> (i & 7)
    pc, pb = _spec_colour(paper)
    ic, ib = _spec_colour(ink)
    return bytes(rows), ((ib | (pb if not ic else 0)) << 6) | (pc << 3) | ic


def two_shades(px):
    """Where a cell is a colour and the darker one of the same hue, which are
    one colour here, mix the darker from the other and black. Thin stripes of
    it are black, as a mix would not show."""
    for dark in (1, 2, 3, 4, 5):
        light = dark + 8
        few, many = px.count(light), px.count(dark)
        if not many or few * 2 < many or 6 in px \
                or few + many + px.count(0) < 56:
            continue
        out = list(px)
        for i, p in enumerate(px):
            if p == dark:
                thin = all(px[j] == light for j in (i - 8, i + 8)
                           if 0 <= j < 64)
                out[i] = 0 if thin or not (i ^ i >> 3) & 1 else light
        return out
    return px


def wall_cell(px):
    """static_cell for what sprites go in front of. They have the wall's PAPER
    behind them and none of its INK, so PAPER is what there is most of, and
    dark wherever there is a choice."""
    if DARK_GREY in px and all(p in (0, DARK_GREY) for p in px):
        # white dots: few where it is all the same, more to show an outline
        n = px.count(DARK_GREY)
        rows = bytearray(8)
        for i, p in enumerate(px):
            x, y = i & 7, i >> 3
            if n == 64:
                on = not y & 3 and (x + y // 2) % 4 == 0
            else:
                on = (x + 2 * y) % 4 == 0 if n > 24 else not (x + y) & 1
            if p and on:
                rows[y] |= 0x80 >> x
        return bytes(rows), 7
    rows, attr = static_cell(two_shades(px))
    if sum(bin(r).count("1") for r in rows) > 44:
        rows = bytes(r ^ 0xFF for r in rows)
        attr = attr & 0x40 | (attr & 7) << 3 | attr >> 3 & 7
    return rows, attr


def dull(tile):
    """The colours a sprite is mostly the darker shade of: the lighter only
    shines on it, so both are to show. In others the darker is shading."""
    out = set()
    for dark in range(1, 7):
        alone = all(p in (None, 0, DARK_GREY, dark, dark + 8) for p in tile)
        if tile.count(dark) > (1 if alone else 3) * tile.count(dark + 8):
            out.add(_spec_colour(dark)[0])
    return out


def sprite_cell(px, both=()):
    """(attribute, sixteen mask/data bytes) for 64 pixels, None clear.
    Colours in both are drawn in their darker shade as well.

    Attribute 0 is an empty cell. Bit 7 marks a cell with no see-through
    pixels, which brings its own PAPER; any other keeps the background's.
    """
    solid = [p for p in px if p is not None]
    if not solid:
        return 0, bytes([0xFF, 0] * 8)
    if len(solid) == 64:
        rows, attr = wall_cell(px)
        out = bytearray()
        for r in rows:
            out += bytes([0, r])
        return attr | 0x80, bytes(out)
    weight = {}
    for p in solid:
        if p not in (0, DARK_GREY):
            weight[p] = weight.get(p, 0) + LUM[p] + 30
    if weight:
        ink = max(weight, key=weight.get)
        colour, bright = _spec_colour(ink)
        floor = 0.45 * max(LUM[p] for p in weight)
    else:
        colour, bright, floor = 0, 0, 1
    out = bytearray()
    for y in range(8):
        mask = data = 0
        for x in range(8):
            p = px[y * 8 + x]
            bit = 0x80 >> x
            if p is None:
                mask |= bit
            elif LUM[p] >= floor or p and colour in both \
                    and _spec_colour(p)[0] == colour:
                data |= bit
        out += bytes([mask, data])
    # black alone still needs a non-zero attribute
    return (0x40 | colour) if (bright or not weight) else (colour or 0x40), \
        bytes(out)


# ---------------------------------------------------------------- tiles

def read_tiles(raw, count, transparent, name):
    """A list of 16x16 tiles, each 256 pixels, from a tile file."""
    if len(raw) < 3:
        raise DataError(f"{name} is too short to be a tile file")
    width, height = raw[1], raw[2]
    if (width, height) != (2, 16):
        raise DataError(f"{name} holds {width * 8}x{height} tiles, not 16x16")
    size = width * height * 5
    out = []
    for n in range(count):
        at = 3 + n * size
        chunk = raw[at:at + size]
        if len(chunk) < size:
            out.append([None if transparent else 0] * 256)
            continue
        px = []
        for g in range(0, size, 5):
            t, b, gr, r, br = chunk[g:g + 5]
            for i in range(7, -1, -1):
                if transparent and not (t >> i) & 1:
                    px.append(None)
                elif not (t >> i) & 1:
                    px.append(0)
                else:
                    px.append(((b >> i) & 1) | (((gr >> i) & 1) << 1)
                              | (((r >> i) & 1) << 2) | (((br >> i) & 1) << 3))
        out.append(px)
    return out


def cells(tile):
    for cy in (0, 8):
        for cx in (0, 8):
            yield [tile[(cy + y) * 16 + cx + x]
                   for y in range(8) for x in range(8)]


# ---------------------------------------------------------------- the hero

BLOND, FLESH, STEEL, DENIM = 14, 12, 15, 9
# A cell of a sprite has one colour on black, so his pixel rows are moved to
# give each part of him cells of its own: hair, face, arms and gun, legs. What
# goes is a few rows of leg, and three at the top are left empty. These are
# the rows for standing; two steps of his walk are a pixel lower to the waist.
HEAD_ROWS = [0, 1, 1, 2, 2] + [4, 5, 6, 7, 8, 9, 11, 12]
ARM_ROWS = [14, 15, 16, 17, 17, 18, 18, 19]
LEG_ROWS = [21, 22, 24, 26, 27, 28, 30, 31]
# the frames facing right, and how far before each is the one facing left
HERO_FRAMES = {0x10: 16, 0x14: 16, 0x18: 16, 0x1C: 16, 0x24: 4, 0x2C: 4,
               0x34: 4}
HERO_LOW = (0x10, 0x18)
SHOTS = range(294, 298)         # his, among all the sprites


def hero_frame(old, low):
    """32 rows of 32 pixels, from as many: black, or his part's one colour."""
    legs = [22, 23] + LEG_ROWS[2:] if low else LEG_ROWS
    new = [[None] * 32] * 3 \
        + [old[y + low] for y in HEAD_ROWS + ARM_ROWS] + [old[y] for y in legs]
    out = []
    for y, row in enumerate(new):
        if y < 8:
            parts = [(0, 32, BLOND, (14,))]
        elif y < 16:
            # the eyes and the teeth are holes
            parts = [(0, 32, FLESH, (8, 12, 14) if y in (9, 12)
                      else (8, 12, 14, 15))]
        elif y < 24:
            # the barrel has light ribs on a dark core: fill it in
            barrel = (7, 8, 15) if 15 in row[24:] else (7, 15)
            hand = (12,) if y < 21 else ()
            parts = [(0, 16, FLESH, (7, 12, 15)), (16, 32, STEEL, barrel + hand)]
        else:
            parts = [(0, 32, DENIM, (1, 9))]
        done = [None if p is None else 0 for p in row]
        for left, right, colour, light in parts:
            for x in range(left, right):
                if row[x] in light:
                    done[x] = colour
        if y in (14, 15):               # broad shoulders
            inked = [x for x in range(32) if row[x]]
            for x in inked and range(inked[0], inked[-1]):
                done[x] = FLESH
        elif 8 <= y < 12:               # and no gap behind the ear
            for x in range(1, 31):
                if done[x - 1] and done[x + 1]:
                    done[x] = FLESH
        out.append(done)
    return out


def shot_tile(tile):
    """A shot two pixels down, as his gun is, and green without its white."""
    return [None] * 32 + [10 if p == 15 else p for p in tile[:-32]]


def hero_tiles(man):
    """The tiles of his frames again, so that each cell has a single colour."""
    man = list(man)
    for right, back in HERO_FRAMES.items():
        four = man[right:right + 4]
        rows = hero_frame([four[y >> 4 << 1][(y & 15) * 16:][:16]
                           + four[(y >> 4 << 1) + 1][(y & 15) * 16:][:16]
                           for y in range(32)], int(right in HERO_LOW))
        for at in (right, right - back):
            for q in range(4):
                x, y = (q & 1) * 16, (q >> 1) * 16
                man[at + q] = [p for r in rows[y:y + 16] for p in r[x:x + 16]]
            rows = [r[::-1] for r in rows]
    # hurt, he is bones: without their blue glow, which would colour them
    for at in range(0x38, 0x40):
        man[at] = [p if p in (None, 15) else 15 if p == 7 else 0
                   for p in man[at]]
    return man


# ---------------------------------------------------------------- packing

def _gamma(n):
    """Bits in an interlaced Elias gamma code of n >= 1."""
    return 2 * n.bit_length() - 1


def pack(data):
    """LZ77 in the style of Einar Saukas's ZX0, unpacked by core.asm.

    Bits come from bytes read when they are wanted, so bytes and bits are
    interleaved. It starts with literals: a gamma length, then the bytes.
    After literals: 0, a match at the last offset, or 1, one at a new offset.
    After a match: 0, literals, or 1, a match at a new offset. A new offset is
    gamma(high + 1), a low byte, both less one, then gamma(length - 1).
    """
    n = len(data)
    inf = 1 << 30
    # the cheapest way to have packed i bytes ending with literals (lit) or a
    # match (mat): cost, last offset, and how the last step was made
    lit = [(inf, 1, 0, None)] * (n + 1)     # cost, offset, run, before
    mat = [(inf, 1, 0, None)] * (n + 1)
    mat[0] = (-1, 1, 0, None)               # no flag before the first
    running = {}                            # offset: length, of matches
    glen = [0] + [_gamma(k) for k in range(1, n + 2)]
    for i in range(n):
        lc, lo, lrun, _ = lit[i]
        mc, mo = mat[i][:2]
        # one more literal, on an old run or a new one
        old = lc + 8 + glen[lrun + 1] - glen[lrun] if lrun else inf
        new = mc + 1 + glen[1] + 8
        if old < new:
            lit[i + 1] = (old, lo, lrun + 1, lit[i][3])
        elif new < inf:
            lit[i + 1] = (new, mo, 1, i)
        # a match at the last offset, after literals
        if lc < inf and lo <= i and (i == lo or data[i - 1] != data[i - 1 - lo]):
            k = 0
            while i + k < n and data[i + k] == data[i + k - lo]:
                k += 1
                c = lc + 1 + glen[k]
                if c < mat[i + k][0]:
                    mat[i + k] = (c, lo, k, "L")
        # a match somewhere else, after either
        base, prev = (lc, "L") if lc < mc else (mc, "M")
        longest, j, now = 1, i, {}
        while i + longest < n and longest < 40:
            # the nearest place before the last that matches for longer
            j = data.rfind(data[i:i + longest + 1], 0, j + longest)
            if j < 0:
                break
            off = i - j
            k = running.get(off, 0) - 1
            if k < 0:                       # a new one, not one going on
                k = longest + 1
                while i + k < n and data[j + k] == data[i + k]:
                    k += 1
                at = base + 9 + glen[((off - 1) >> 8) + 1]
                for m in range(longest + 1, k + 1):
                    c = at + glen[m - 1]
                    if c < mat[i + m][0]:
                        mat[i + m] = (c, off, m, prev)
            now[off] = longest = k
        running = now

    # walk back from the end
    steps = []
    i, kind = n, "L" if lit[n][0] < mat[n][0] else "M"
    while i:
        if kind == "L":
            run, start = lit[i][2], lit[i][3]
            steps.append(("L", start, run, 0))
            i, kind = start, "M"
        else:
            _, off, k, prev = mat[i]
            steps.append(("M", i - k, k, off))
            i, kind = i - k, prev
    steps.reverse()

    out = bytearray()
    state = [0, 0]                          # where the bits go, how many

    def bit(b):
        if state[1] == 0:
            state[0] = len(out)
            out.append(0)
            state[1] = 8
        state[1] -= 1
        out[state[0]] |= b << state[1]

    def gamma(v):
        for k in range(v.bit_length() - 2, -1, -1):
            bit(0)
            bit((v >> k) & 1)
        bit(1)

    last, was = 1, None
    for kind, at, k, off in steps:
        if kind == "L":
            if was:
                bit(0)
            gamma(k)
            out += data[at:at + k]
        elif was == "L" and off == last:
            bit(0)
            gamma(k)
        else:
            bit(1)
            gamma(((off - 1) >> 8) + 1)
            out.append((off - 1) & 255)
            gamma(k - 1)
            last = off
        was = kind
    return bytes(out)


def unpack(data, size):
    """What core.asm does, for the tests."""
    out = bytearray()
    at, bits, left = 0, 0, 0

    def byte():
        nonlocal at
        at += 1
        return data[at - 1]

    def bit():
        nonlocal bits, left
        if not left:
            bits, left = byte(), 8
        left -= 1
        return (bits >> left) & 1

    def gamma():
        v = 1
        while not bit():
            v = v * 2 + bit()
        return v

    off, lit = 1, True
    while len(out) < size:
        if lit:
            for _ in range(gamma()):
                out.append(byte())
            if len(out) >= size:
                break
            lit = False
            if not bit():
                for _ in range(gamma()):
                    out.append(out[-off])
                lit = not bit() if len(out) < size else True
                continue
        off = (gamma() - 1) * 256
        off += byte() + 1
        for _ in range(gamma() + 1):
            out.append(out[-off])
        if len(out) < size:
            lit = not bit()
    return bytes(out)


# ---------------------------------------------------------------- levels

# What stands behind a level object: the tile to its left, or the one above
LEFT = {0x00, 0x06, 0x08, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x12, 0x14,
        0x15, 0x17, 0x18, 0x1d, 0x1e, 0x1f, 0x20, 0x21, 0x22, 0x23, 0x29,
        0x2a, 0x2d, 0x2e, 0x31, 0x32, 0x33, 0x37, 0x38, 0x39, 0x3a, 0x3b,
        0x40, 0x41, 0x43, 0x44, 0x45, 0x46, 0x47, 0x4c, 0x4d, 0x4e, 0x4f,
        0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x59}
ABOVE = {0x09, 0x0a, 0x16, 0x19, 0x1a, 0x1b, 0x1c, 0x25, 0x2b, 0x2c, 0x57,
         0x58}
MAKE_SOLID = {0x01, 0x02, 0x03, 0x04, 0x05, 0x14, 0x21, 0x2a, 0x36, 0x4c,
              0x4d, 0x4e, 0x4f}
NO_ACTOR = {0x02, 0x04, 0x14, 0x26, 0x27, 0x32, 0x42}
ANIMATED = {4, 8, 12, 16, 20, 24, 28, 32, 33, 34, 35, 36, 40}

# From here on types, which are object numbers and one.
# Those that act, or are looked for, wherever they are: the rest sleep until
# the hero is near
AWAKE = {0x02, 0x04, 0x06, 0x08, 0x14, 0x1A, 0x22, 0x2C, 0x30, 0x31, 0x36,
         0x37, 0x44, 0x4D, 0x4E, 0x4F, 0x50}
# Where the top left corner is, in cells from where the level has them
OFFSET = {0x0B: (-4, 0), 0x0D: (0, -2), 0x1C: (0, -2), 0x1D: (0, -2),
          0x23: (0, -2), 0x3C: (0, -2), 0x44: (0, -2)}

# The sprites the engine draws; the files hold a good many it does not
def _ranges(*spans):
    return {n for a, b in spans for n in range(a, b + 1)}


DRAWN = _ranges((0, 3), (10, 13), (34, 89), (90, 113), (116, 125), (128, 143),
                (156, 163), (166, 173), (200, 203), (206, 206), (212, 220),
                (223, 223), (242, 245), (253, 254), (256, 256), (260, 261),
                (274, 281)) \
    | {288 + n for n in _ranges(
        (0, 45), (50, 60), (63, 81), (83, 84), (90, 121), (123, 140),
        (148, 149))} \
    | set(range(438, 516))


def convert_level(raw, name, warn, flat=()):
    """A level as load_level() in main.c reads it, a byte at a time but for
    the last item:

    how many tiles it has, and the first solid one
    each tile, as the step from the one before
    the animated ones: how many, then their places in that list
    those with four quarters alike, in the same way
    the wall that breaks when shot, or 255
    where the hero starts, x and y in tiles
    places whose tile and solidity disagree: how many, then x and y of each
    how many objects start asleep, in two bytes
    the objects in groups of a type, the sleepers first: type, how many, then
      x and y in cells of each, and for those always awake their extent
    0
    the map, packed
    """
    if len(raw) < W * H * 2:
        raise DataError(f"{name} is {len(raw)} bytes; a level is {W * H * 2}")
    tiles = [[0] * W for _ in range(H)]
    solid = [[False] * W for _ in range(H)]
    actors = []                             # [type, x, y, extent]
    start = None

    for y in range(H):
        for x in range(W):
            at = (y * W + x) * 2
            t = raw[at] | (raw[at + 1] << 8)
            if 4 <= t < 0x3000:
                tiles[y][x] = t >> 5
                solid[y][x] = t >= 0x1800
            if t == 0x1C00:
                tiles[y][x] = SOLID_BLACK
            elif 0x3000 <= t <= 0x3059:
                k = t & 0xFF
                if k in LEFT and x:
                    tiles[y][x] = tiles[y][x - 1]
                elif k in ABOVE and y:
                    tiles[y][x] = tiles[y - 1][x]
                if k in MAKE_SOLID:
                    solid[y][x] = True
                if k in (0x02, 0x04):
                    tiles[y][x] = BELT_LEFT
                elif k in (0x03, 0x05):
                    tiles[y][x] = SOLID_BLACK
                if k == 0x32:
                    start = (x, y - 1)
                elif k == 0x13:
                    # ten balls, following one another
                    actors += [[k + 1, x, y, n] for n in range(10)]
                elif k == 0x11:
                    actors.append([k + 1, x, y - 1, 0])
                elif k not in NO_ACTOR:
                    actors.append([k + 1, x, y, 0])
            elif t >= 0x3000:
                warn(f"{name}: unknown object {t:#06x} at {x},{y}")

    # the things whose extent depends on what is around them
    for a in actors:
        k, x, y = a[:3]
        if k in (0x04, 0x06):                       # belts reach back left
            n = 1
            while x - n > 0 and tiles[y][x - n] not in (BELT_LEFT, 0):
                n += 1
            tiles[y][x - n] = SOLID_BLACK
            a[1], a[3] = x - n, n + 1
        elif k == 0x2C:                             # a mill reaches up
            n = 1
            while y - n > 0 and not solid[y - n][x]:
                n += 1
            a[2], a[3] = y - n + 1, n
        elif k == 0x1A:                             # a loose floor, right
            n = 0
            while x + n < W and not solid[y][x + n]:
                solid[y][x + n] = True
                n += 1
            a[3] = n
        elif k == 0x25 and y + 1 < H:               # cameras hang on the wall
            tiles[y][x] = tiles[y + 1][x]

    if start is None:
        raise DataError(f"{name} has no starting position")

    used = {t for row in tiles for t in row if 2 <= t < TILES} | {0}
    if SOLID in used:                       # the wall that a shot breaks
        used.add(SOLID - 1)                 # and what is left of it
    order = sorted(used)
    if len(order) > MAX_LOCAL:
        raise DataError(f"{name} has {len(order)} different tiles, "
                        f"more than {MAX_LOCAL}")
    local = {t: i for i, t in enumerate(order)}
    grid = bytearray()
    odd = []
    for y in range(H):
        for x in range(W):
            t = tiles[y][x] if tiles[y][x] in local else 0
            grid.append(local[t])
            if solid[y][x] != (t >= SOLID):
                odd.append((x, y))
    if len(odd) > 255:
        raise DataError(f"{name} has too many oddly solid places")

    # tiles: how many, the first solid one, each as the step from the last
    out = bytearray((len(order), sum(t < SOLID for t in order)))
    last = 0
    for t in order:
        out.append(t - last)
        last = t
    moving = [local[t] for t in order if t in ANIMATED]
    out += bytes([len(moving)] + moving)
    same = [local[t] for t in order if t in flat and t not in ANIMATED]
    out += bytes([len(same)] + same)
    out.append(local.get(SOLID, 255))
    out += bytes(start)
    # the places whose tile says one thing and their solidity another
    out.append(len(odd))
    for x, y in odd:
        out += bytes((x, y))

    kinds = {}
    for k, x, y, extent in actors:
        x, y = x * 2 + OFFSET.get(k, (0, 0))[0], y * 2 + OFFSET.get(k, (0, 0))[1]
        kinds.setdefault(k, []).append((max(0, x), max(0, y), extent))
    asleep = sum(len(v) for k, v in kinds.items() if k not in AWAKE)
    awake = sum(len(v) for k, v in kinds.items() if k in AWAKE)
    room = 0x4000 - W * H - W * H // 8 - asleep * 3 - awake * 10
    if room < 40 * 10:
        raise DataError(f"{name} has too many objects to fit in memory")
    out += asleep.to_bytes(2, "little")
    for k in sorted(kinds, key=lambda k: (k in AWAKE, k)):
        for i in range(0, len(kinds[k]), 255):
            part = kinds[k][i:i + 255]
            out += bytes((k, len(part)))
            for x, y, extent in part:
                out += bytes((x, y, extent) if k in AWAKE else (x, y))
    out.append(0)
    return bytes(out) + pack(bytes(grid))


# ---------------------------------------------------------------- sounds

def read_sounds(files):
    """PC speaker dividers, 11ms a step, as AY tone periods at 50 a second."""
    found = {}
    for raw in files:
        if raw is None:
            continue
        if raw[:4] != b"SND\0" or len(raw) < 400:
            raise DataError("a sound file does not start with SND")
        heads = []
        for i in range(1, 25):
            at = 16 * i
            heads.append((raw[at] | (raw[at + 1] << 8),
                          raw[at + 4:at + 16].split(b"\0")[0]
                          .decode("latin-1").strip()))
        for (at, name), (end, _) in zip(heads, heads[1:]):
            if name not in SOUND_NAMES or name in found:
                continue
            if at < 400 or end <= at or end > len(raw):
                continue
            steps = [raw[k] | (raw[k + 1] << 8) for k in range(at, end - 1, 2)]
            out = bytearray()
            for f in range(int((len(steps) * 11 + 19) // 20)):
                d = steps[min(len(steps) - 1, f * 20 // 11)]
                p = min(4094, d * 110840 // 1193180)
                out += bytes((p & 255, p >> 8))
            found[name] = bytes(out[:400])
    table = bytearray()
    body = bytearray()
    base = NUM_SOUNDS * 2
    for name in SOUND_NAMES:
        s = found.get(name)
        if s is None:
            table += b"\0\0"
        else:
            at = base + len(body)
            table += bytes((at & 255, at >> 8))
            body += s + b"\xff\xff"
    return bytes(table + body), len(found)


# ---------------------------------------------------------------- pictures

# Duke's eyes on the title, as cells. Each shares its cell with an eyebrow,
# so left to itself a cell goes yellow for the brow and loses the eye: these
# are drawn in black on his skin instead, red or bright red.
EYES = {(8, 10), (10, 10)}
SKIN = (4, 12)

# The logo's letters are in camouflage with a grey edge and a black shadow, on
# a grey board: too much for a cell. So these cells of it (left, top, right,
# bottom) are black inside the board's edge, with only the camouflage on them,
# each cell all in the green or brown that it has most of. Its forty lines are
# just five rows of cells, so none is dropped; they start here in the picture.
LOGO, LOGO_LINE = (1, 2, 31, 7), 17
CAMOUFLAGE = (2, 10, 6)


# The title's lettering. Made smaller with the rest it would lose a column in
# five, and its darker half to black, but all of it fits a Spectrum's screen at
# its own size. So it is copied: from (left, top, right, bottom) to (x, y),
# each line of it within a row of cells, with these colours changed.
LETTERING = [
    # APOGEE SOFTWARE PRODUCTIONS, all of it white, and no stars behind
    ((54, 2, 266, 9), (22, 1), {1: 0, 9: 0, 7: 15, 8: 15}),
    # the sign about help
    ((277, 75, 317, 91), (216, 72), {2: 0, 7: 15, 8: 15}),
    # EPISODE ONE, all of it bright; the last line of its box is off the screen
    ((49, 187, 271, 198), (20, 181), {4: 12}),
]
# The sign says to press F1, which here is H: the one in HELP will do
SIGN_F1, SIGN_H, SIGN_KEY = (306, 78, 315, 83), (296, 84, 300, 89), (307, 78)


def unplane(raw, name):
    """Rows of pixels from a picture: 320x200, one plane after another."""
    if len(raw) < 32000:
        raise DataError(f"{name} is {len(raw)} bytes; a picture is 32000")
    return [[sum((raw[i * 8000 + y * 40 + (x >> 3)] >> (7 - (x & 7)) & 1) << i
                 for i in range(4)) for x in range(320)] for y in range(200)]


def shrink(old):
    return [[old[y * 25 // 24][x * 5 // 4] for x in range(256)]
            for y in range(192)]


def on_screen(new, change=lambda px, cx, cy: px):
    """256x192 pixels as a Spectrum screen, each cell changed on the way."""
    out = bytearray(6912)
    for cy in range(24):
        for cx in range(32):
            px = [p for row in new[cy * 8:cy * 8 + 8]
                  for p in row[cx * 8:cx * 8 + 8]]
            rows, attr = static_cell(change(px, cx, cy))
            at = ((cy & 24) << 8) | ((cy & 7) << 5) | cx
            for y in range(8):
                out[at + (y << 8)] = rows[y]
            out[6144 + cy * 32 + cx] = attr
    return bytes(out)


def title_screen(raw, name):
    """The title, with its lettering, its logo and Duke's eyes seen to."""
    old = unplane(raw, name)

    def cut(left, top, right, bottom):
        return [row[left:right] for row in old[top:bottom]]

    def paste(to, part, x, y):
        for i, row in enumerate(part):
            to[y + i][x:x + len(row)] = row

    def fill(to, colour, left, top, right, bottom):
        paste(to, [[colour] * (right - left)] * (bottom - top), left, top)

    key = cut(*SIGN_H)
    fill(old, 15, *SIGN_F1)
    paste(old, key, *SIGN_KEY)
    letters = []
    for (left, top, right, bottom), to, colours in LETTERING:
        letters.append(([[colours.get(p, p) for p in row]
                         for row in cut(left, top, right, bottom)], to))
        # and out of the picture, with the shadow round it
        fill(old, 0, left - 1, top - 1, right + 1, min(200, bottom + 2))
    # a star in the cells of the board's top edge would be as white as that is
    fill(old, 0, 0, 8, 320, 12)

    new = shrink(old)
    for part, (x, y) in letters:
        # nothing else in its cells, to want a colour of its own
        fill(new, 0, x & ~7, y & ~7, (x + len(part[0]) + 7) & ~7,
             (y + len(part) + 7) & ~7)
        paste(new, part, x, y)

    left, top, right, bottom = LOGO
    for cy in range(top, bottom):
        line = LOGO_LINE + (cy - top) * 8
        for cx in range(left, right):
            part = cut(cx * 10, line, cx * 10 + 10, line + 8)
            most = max(CAMOUFLAGE, key=sum(part, []).count)
            # a pixel is five quarters of one in the picture: set if most are
            paste(new, [[most if sum(row[q // 4] in CAMOUFLAGE
                                     for q in range(x * 5, x * 5 + 5)) > 2
                         else 0 for x in range(8)] for row in part],
                  cx * 8, cy * 8)

    return on_screen(new, lambda px, cx, cy: [
        p if p in SKIN else 0 for p in px] if (cx, cy) in EYES else px)


# The story's two heads, on black, are narrow enough to keep their size. This
# is how far each moves, for the cells to fall well on the face, and the lines
# of the picture with yellow eyebrows; the last six rows of the screen are for
# what he says.
HEADS = {"proton": (-32, 2, ()), "duke": (-32, -4, range(29, 50))}
HEAD_LINES = 144


def head_screen(raw, name, across, down, brows):
    old = unplane(raw, name)
    new = [[0] * 256 for _ in range(192)]
    for y in range(max(0, down), min(HEAD_LINES, 200 + down)):
        row = old[y - down]
        for x in range(256):
            p = row[x - across]
            if p == 6:
                # brown: the lines of a face, but skin between a brow's hairs
                p = 4 if y - down in brows else 0
            elif p == DARK_GREY:
                # metal: half of it white, or a quarter where the picture has
                # it dotted with black already
                full = row[x - across - 1] and row[x - across + 1]
                p = 7 if (x + y if full else y) & 1 else 0
            new[y][x] = p

    def creases(px, cx, cy):
        """A few dark pixels on a light cell are lines too, and show in
        black: a cell has only one brightness, so they would be lost. Not
        with yellow there, which is an eyebrow and wants the other colour."""
        for dark, light in (4, 12), (5, 13):
            if 14 not in px and px.count(dark) <= 20 and px.count(light) > 32:
                px = [0 if p == dark else p for p in px]
        return px

    return on_screen(new, creases)


# ---------------------------------------------------------------- the lot

def convert(files, warn=lambda s: None):
    """{bank number: bytes} from {upper-case file name: bytes}."""

    def tiles(name, count, transparent):
        if name not in files:
            raise DataError(f"{name} is missing")
        return read_tiles(files[name], count, transparent, name)

    static = []
    for stem in ("BACK", "SOLID"):
        for i in range(4):
            static += tiles(f"{stem}{i}.DN1", 48, False)
    # tiles 0 and 1 are never drawn: the backdrop showed there
    static[0] = [0] * 256
    static[1] = [0] * 256

    sprites = []
    for i in range(6):
        sprites += tiles(f"ANIM{i}.DN1", 48, True)
    for i in range(3):
        sprites += tiles(f"OBJECT{i}.DN1", 50, True)
    man = []
    for i in range(5):
        man += tiles(f"MAN{i}.DN1", 48, True)
    # walking, jumping, falling, standing: 56 tiles; then the hurt pair
    sprites += hero_tiles(man[:0x38] + man[0xB0:0xB8])
    sprites += tiles("NUMBERS.DN1", 14, True)
    for n in SHOTS:
        sprites[n] = shot_tile(sprites[n])
    assert len(sprites) == NUM_SPRITES

    first = bytearray(HEADER + HEADER_SIZE)
    flat = set()                            # those with four cells alike
    for n, t in enumerate(static):
        four = [wall_cell(c) for c in cells(t)]
        for q, (rows, attr) in enumerate(four):
            block, cell = divmod(n * 4 + q, 256)
            at = block * 9 * 256 + cell
            first[at:at + 9 * 256:256] = rows + bytes([attr])
        if len(set(four)) == 1:
            flat.add(n)

    # sprites with nothing in them take no room, and nor do repeats
    table, made, where = [], [], {}
    for n, t in enumerate(sprites):
        if n not in DRAWN or all(p is None for p in t):
            table.append(0)
            continue
        parts = [sprite_cell(c, dull(t)) for c in cells(t)]
        blob = bytes(p[0] for p in parts) + b"".join(p[1] for p in parts)
        if blob not in where:
            where[blob] = len(made)
            made.append(blob)
        n = where[blob]
        if n >= 2 * SPRITES_PER_BANK:
            raise DataError("too many different sprites")
        bank, slot = divmod(n, SPRITES_PER_BANK)
        # always $C000 or more, so bit 14 is free to say which bank
        table.append((0xC000 + slot * SPRITE_SIZE) ^ (0x4000 if bank else 0))

    banks = {1: first,
             3: bytearray(b"".join(made[:SPRITES_PER_BANK])),
             4: bytearray(b"".join(made[SPRITES_PER_BANK:])),
             6: bytearray(), 7: bytearray()}

    blobs = {}
    for n in range(1, LEVELS):
        name = f"WORLDAL{n:X}.DN1"
        if name in files:
            blobs[n] = convert_level(files[name], name, warn, flat)
    if 1 not in blobs:
        raise DataError("WORLDAL1.DN1 is missing")
    screens = {}
    for key, name in PICTURES.items():
        if name in files:
            if key == "title":
                screens[key] = title_screen(files[name], name)
            elif key in HEADS:
                screens[key] = head_screen(files[name], name, *HEADS[key])
            else:
                screens[key] = on_screen(shrink(unplane(files[name], name)))
            blobs[key] = pack(screens[key])
    blobs["sounds"], nsounds = read_sounds(
        [files.get("DUKE1.DN1"), files.get("DUKE1-B.DN1")])

    # the biggest first, each into the fullest place that has room: banks 6
    # and 7 are empty, 3, 4 and 1 have a little over
    place = {}
    for key in sorted(blobs, key=lambda k: -len(blobs[k])):
        for b in sorted(banks, key=lambda b: -len(banks[b])):
            if len(banks[b]) + len(blobs[key]) <= 0x4000:
                break
        else:
            raise DataError("the levels, pictures and sounds do not fit")
        place[key] = b, 0xC000 + len(banks[b])
        banks[b] += blobs[key]

    head = b"".join(v.to_bytes(2, "little") for v in table)
    for key in list(range(LEVELS)) + EXTRAS:
        b, at = place.get(key, (0, 0))
        head += bytes((b, at & 255, at >> 8))
    assert len(head) == HEADER_SIZE
    first[HEADER:HEADER + HEADER_SIZE] = head

    report = {
        "sprites": len(made), "levels": sorted(k for k in blobs
                                               if isinstance(k, int)),
        "sounds": nsounds,
        "free": sum(0x4000 - len(bank) for bank in banks.values()),
        "screen": screens.get("title"),
    }
    return {b: bytes(v) for b, v in banks.items()}, report


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__.split("\n\n")[1])
    files = shareware.read(argv[1])
    try:
        banks, report = convert(files, lambda s: print("warning:", s))
    except DataError as e:
        raise SystemExit(f"convert.py: {e}")
    os.makedirs(argv[2], exist_ok=True)
    for b, data in banks.items():
        with open(os.path.join(argv[2], f"bank{b}.bin"), "wb") as f:
            f.write(data)
        print(f"bank {b}: {len(data):5} bytes")
    if report["screen"]:
        with open(os.path.join(argv[2], "title.scr"), "wb") as f:
            f.write(report["screen"])
    print(f"{report['sprites']} sprites, levels {report['levels']}, "
          f"{report['sounds']} sounds, {report['free']} bytes free")


if __name__ == "__main__":
    main(sys.argv)
