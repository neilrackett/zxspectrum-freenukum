# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""A Spectrum to test on: spectrum.c, driven from Python."""
import ctypes
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, "build")

KEYS = {}
for _row, _names in enumerate((
        ("SHIFT", "Z", "X", "C", "V"), "ASDFG", "QWERT", "12345", "09876",
        "POIUY", ("ENTER", "L", "K", "J", "H"),
        ("SPACE", "SYM", "M", "N", "B"))):
    for _bit, _name in enumerate(_names):
        KEYS[_name] = (_row, 1 << _bit)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def unrle(data):
    """Undo the .z80 format's ED ED run-length packing."""
    return re.sub(rb"\xed\xed(.)(.)", lambda m: m[2] * m[1][0], data,
                  flags=re.S)


def roms():
    """The 128's ROMs, from Fuse or from $SPECTRUM_ROMS; None if not found."""
    for d in (os.environ.get("SPECTRUM_ROMS"),
              "/Applications/Fuse.app/Contents/Resources",
              "/usr/share/spectrum-roms", "/usr/share/fuse"):
        if d and os.path.isfile(os.path.join(d, "128-0.rom")):
            return [read(os.path.join(d, f"128-{i}.rom")) for i in (0, 1)]
    return None


def library():
    src = os.path.join(HERE, "spectrum.c")
    lib = os.path.join(BUILD, "spectrum.so")
    os.makedirs(BUILD, exist_ok=True)
    if not os.path.exists(lib) or os.path.getmtime(lib) < os.path.getmtime(src):
        subprocess.check_call([os.environ.get("CC", "cc"), "-O2", "-shared",
                               "-fPIC", "-o", lib, src])
    return ctypes.CDLL(lib)


class Spectrum:
    def __init__(self):
        self.lib = library()
        self.lib.reset()
        images = roms()
        self.has_rom = images is not None
        if images:
            rom = (ctypes.c_uint8 * 0x8000).in_dll(self.lib, "rom")
            ctypes.memmove(rom, b"".join(images), 0x8000)
        self.ram = (ctypes.c_uint8 * 0x20000).in_dll(self.lib, "ram")
        self.keys = (ctypes.c_uint8 * 8).in_dll(self.lib, "keys")
        self.symbols = {}
        self.map(os.path.join(BUILD, "engine.map"))

    def map(self, path):
        if os.path.exists(path):
            for m in re.finditer(r"^(\w+)\s*=\s*\$([0-9A-F]+)",
                                 read(path).decode(), re.M):
                self.symbols[m.group(1)] = int(m.group(2), 16)

    def var(self, name, kind=ctypes.c_uint8):
        return kind.in_dll(self.lib, name)

    # ---- getting something into it
    def z80(self, data):
        at = 32 + int.from_bytes(data[30:32], "little")
        while at < len(data):
            size, page = int.from_bytes(data[at:at + 2], "little"), data[at + 2]
            out = unrle(data[at + 3:at + 3 + size])
            assert len(out) == 0x4000, (page, len(out))
            self.ram[(page - 3) * 0x4000:(page - 2) * 0x4000] = list(out)
            at += 3 + size
        self.var("port7ffd").value = data[35]
        word = lambda i: int.from_bytes(data[i:i + 2], "little")
        self.lib.state(word(32), word(8), word(23), data[10], data[29] & 3,
                       data[27])

    def tap(self, data):
        self._tape = ctypes.create_string_buffer(bytes(data), len(data))
        self.lib.insert(self._tape, len(data))

    # ---- memory as the program sees it, or by bank
    def peek(self, at, bank=0):
        if isinstance(at, str):
            at = self.symbols[at]
        k = {1: 5, 2: 2, 3: bank}[at >> 14]
        return self.ram[k * 0x4000 + (at & 0x3FFF)]

    def peek16(self, at, bank=0):
        at = self.symbols[at] if isinstance(at, str) else at
        return self.peek(at, bank) | self.peek(at + 1, bank) << 8

    def poke(self, at, v, bank=0):
        if isinstance(at, str):
            at = self.symbols[at]
        k = {1: 5, 2: 2, 3: bank}[at >> 14]
        self.ram[k * 0x4000 + (at & 0x3FFF)] = v

    # ---- running
    def run(self, frames=1, *held):
        """Hold these keys for so many frames, or until the watched address
        is reached; returns how many are left."""
        for i in range(8):
            self.keys[i] = 0
        for k in held:
            row, bit = KEYS[k]
            self.keys[row] |= bit
        left = self.lib.run(frames)
        for i in range(8):
            self.keys[i] = 0
        return left

    def tap_key(self, *held):
        self.run(6, *held)
        self.run(6)

    # ---- looking
    def screen(self):
        return bytes(self.ram[5 * 0x4000:5 * 0x4000 + 6912])

    def png(self, path, scale=2):
        from PIL import Image
        d = self.screen()
        im = Image.new("RGB", (256, 192))
        px = im.load()
        for y in range(192):
            base = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
            for c in range(32):
                b, a = d[base | c], d[6144 + y // 8 * 32 + c]
                v = 255 if a & 64 else 205
                for i in range(8):
                    k = a & 7 if b & (128 >> i) else a >> 3 & 7
                    px[c * 8 + i, y] = (v * (k >> 1 & 1), v * (k >> 2 & 1),
                                        v * (k & 1))
        im.resize((256 * scale, 192 * scale), 0).save(path)

    # ---- the game
    def play(self, level=1, image=None):
        """Start a snapshot at a level, and stop on its first tick."""
        self.z80(read(image or os.path.join(ROOT, "dist", "freenukum.z80")))
        self.poke("_first_level", level)
        self.start()
        return self

    def start(self):
        """Press SPACE until a level begins."""
        for _ in range(80):
            self.run(6, "SPACE")
            if self.until_playing(6):
                return
        raise AssertionError("no level started")

    def until_playing(self, frames, playing=True):
        """Run until a level begins, or ends; returns whether it did."""
        for _ in range(frames):
            self.run(1)
            if bool(self.peek("_playing")) == playing:
                return True
        return False

    def ticks(self, n, *held):
        """Play on for n ticks; returns the frames they took. It stops with
        the hero moved and the actors about to act, however quick the engine
        is. A message, or the level's end, cuts it short."""
        watch = self.var("watch", ctypes.c_uint16)
        watch.value = self.symbols["_a_scan"]
        frames, most = 0, n * 12
        while n and frames < most and self.peek("_playing"):
            if self.run(1, *held):
                n -= 1
            else:
                frames += 1
        watch.value = 0xFFFF
        return frames
