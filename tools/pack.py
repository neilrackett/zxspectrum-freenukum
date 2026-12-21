#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Put the engine and its banks on a tape and in a 128K snapshot.

    pack.py <engine binary> <bank folder> <output stem>

Writes <stem>.tap and <stem>.z80. Standard library only, and all in memory
but for main(), so the web page runs this too.
"""

import os
import sys

ORG = 0x7300
STACK = 0xBDB0              # both as in crt.asm
LOADED = ORG + 3            # the engine's "banks are already here" byte
BANKS = (1, 3, 4, 6, 7)     # in the order the engine's loader reads them


def _block(flag, data):
    body = bytes([flag]) + bytes(data)
    check = 0
    for b in body:
        check ^= b
    body += bytes([check])
    return len(body).to_bytes(2, "little") + body


def _header(kind, name, size, p1, p2):
    return _block(0, bytes([kind]) + name.encode("ascii")[:10].ljust(10)
                  + size.to_bytes(2, "little") + p1.to_bytes(2, "little")
                  + p2.to_bytes(2, "little"))


def _num(n):
    """A number in a BASIC line, with the hidden five-byte form."""
    return str(n).encode() + bytes([14, 0, 0]) + n.to_bytes(2, "little") \
        + b"\0"


def _basic(screen):
    CLEAR, LOAD, CODE, USR, RAND = 0xFD, 0xEF, 0xAF, 0xC0, 0xF9
    BORDER, PAPER, INK, CLS, SCREEN = 0xE7, 0xDA, 0xD9, 0xFB, 0xAA
    s = bytes([BORDER]) + _num(0) + b":" + bytes([PAPER]) + _num(0) \
        + b":" + bytes([INK]) + _num(0) + b":" + bytes([CLEAR]) \
        + _num(ORG - 1)
    if screen:
        s += b":" + bytes([LOAD]) + b'""' + bytes([SCREEN])
    s += b":" + bytes([LOAD]) + b'""' + bytes([CODE])
    s += b":" + bytes([RAND, USR]) + _num(ORG) + b"\r"
    return b"\0\x0a" + len(s).to_bytes(2, "little") + s


def make_tap(engine, banks, screen=None):
    prog = _basic(screen is not None)
    out = _header(0, "freenukum", len(prog), 10, len(prog)) + _block(255, prog)
    if screen is not None:
        out += _header(3, "screen", 6912, 0x4000, 0x8000)
        out += _block(255, screen)
    out += _header(3, "game", len(engine), ORG, 0x8000) + _block(255, engine)
    # no headers for the banks: the engine loads them itself, in this order,
    # each led by its length so that there is nothing to patch
    for b in BANKS:
        out += _block(254, len(banks[b]).to_bytes(2, "little"))
        out += _block(255, banks[b])
    return out


def _rle(data):
    """The .z80 format's ED ED run-length packing."""
    out = bytearray()
    i = 0
    while i < len(data):
        j = i
        while j < len(data) and j - i < 255 and data[j] == data[i]:
            j += 1
        n = j - i
        if n >= 5 or (data[i] == 0xED and n >= 2):
            out += bytes((0xED, 0xED, n, data[i]))
            i = j
        elif data[i] == 0xED and i + 1 < len(data):
            # a lone ED: the byte after it must not start a run
            out += data[i:i + 2]
            i += 2
        else:
            out.append(data[i])
            i += 1
    return bytes(out)


def make_z80(engine, banks, screen=None):
    """Version 3 .z80 for a 128K machine, about to enter the engine."""
    ram = {b: bytearray(0x4000) for b in range(8)}
    if screen is not None:
        ram[5][:6912] = screen
    main = bytearray(0x8000)
    main[ORG - 0x4000:ORG - 0x4000 + len(engine)] = engine
    main[LOADED - 0x4000] = 1
    ram[5][6912:] = main[6912:0x4000]
    ram[2][:] = main[0x4000:]
    for b in BANKS:
        ram[b][:len(banks[b])] = banks[b]
    head = bytearray(30)
    head[8:10] = STACK.to_bytes(2, "little")     # SP
    head[10] = 0x3F                                 # I
    head[23:25] = (0x5C3A).to_bytes(2, "little")    # IY
    head[29] = 1                                    # IM 1
    extra = bytearray(54)
    extra[0:2] = ORG.to_bytes(2, "little")          # PC
    extra[2] = 4                                    # 128K
    extra[3] = 0x10                                 # port $7FFD
    out = bytes(head) + (54).to_bytes(2, "little") + bytes(extra)
    for b in range(8):
        packed = _rle(ram[b])
        out += len(packed).to_bytes(2, "little") + bytes([b + 3]) + packed
    return out


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__.split("\n\n")[1])
    with open(argv[1], "rb") as f:
        engine = f.read()
    banks = {}
    for b in BANKS:
        with open(os.path.join(argv[2], f"bank{b}.bin"), "rb") as f:
            banks[b] = f.read()
    screen = None
    title = os.path.join(argv[2], "title.scr")
    if os.path.isfile(title):
        with open(title, "rb") as f:
            screen = f.read()
    for ext, data in ((".tap", make_tap(engine, banks, screen)),
                      (".z80", make_z80(engine, banks, screen))):
        with open(argv[3] + ext, "wb") as f:
            f.write(data)
        print(f"{argv[3] + ext}: {len(data)} bytes")


if __name__ == "__main__":
    main(sys.argv)
