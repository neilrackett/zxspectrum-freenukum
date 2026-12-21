# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Find the game's .DN1 files in whatever there is of the shareware episode.

That can be the files themselves, DN1SW20.SHR, the archive they came in, or
1duke.zip, which holds that. The .SHR uses PKWARE DCL "implode" compression;
the decoder, from FreeNukum for Atari ST's installer, is a Python port of
zlib's contrib/blast by Mark Adler.

Standard library only, as the web page runs this too.
"""

import io
import os
import zipfile

MAXBITS = 13


class BlastError(Exception):
    pass


class _Bits:
    """LSB-first bit reader."""

    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.bitbuf = 0
        self.bitcnt = 0

    def bits(self, need):
        val = self.bitbuf
        while self.bitcnt < need:
            if self.pos >= len(self.data):
                raise BlastError("out of input")
            val |= self.data[self.pos] << self.bitcnt
            self.pos += 1
            self.bitcnt += 8
        self.bitbuf = val >> need
        self.bitcnt -= need
        return val & ((1 << need) - 1)


class _Huffman:
    def __init__(self, rep):
        length = []
        for byte in rep:
            length.extend([byte & 15] * ((byte >> 4) + 1))
        self.count = [0] * (MAXBITS + 1)
        for n in length:
            self.count[n] += 1
        offs = [0] * (MAXBITS + 1)
        for n in range(1, MAXBITS):
            offs[n + 1] = offs[n] + self.count[n]
        self.symbol = [0] * len(length)
        for sym, n in enumerate(length):
            if n != 0:
                self.symbol[offs[n]] = sym
                offs[n] += 1

    def decode(self, b):
        code = first = index = 0
        for length in range(1, MAXBITS + 1):
            code |= b.bits(1) ^ 1  # codes are stored complemented
            count = self.count[length]
            if code - first < count:
                return self.symbol[index + (code - first)]
            index += count
            first = (first + count) << 1
            code <<= 1
        raise BlastError("ran out of codes")


_LITCODE = _Huffman(bytes([
    11, 124, 8, 7, 28, 7, 188, 13, 76, 4, 10, 8, 12, 10, 12, 10, 8, 23, 8,
    9, 7, 6, 7, 8, 7, 6, 55, 8, 23, 24, 12, 11, 7, 9, 11, 12, 6, 7, 22, 5,
    7, 24, 6, 11, 9, 6, 7, 22, 7, 11, 38, 7, 9, 8, 25, 11, 8, 11, 9, 12,
    8, 12, 5, 38, 5, 38, 5, 11, 7, 5, 6, 21, 6, 10, 53, 8, 7, 24, 10, 27,
    44, 253, 253, 253, 252, 252, 252, 13, 12, 45, 12, 45, 12, 61, 12, 45,
    44, 173]))
_LENCODE = _Huffman(bytes([2, 35, 36, 53, 38, 23]))
_DISTCODE = _Huffman(bytes([2, 20, 53, 230, 247, 151, 248]))
_BASE = [3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264]
_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8]


def blast(data):
    """Decompress a PKWARE DCL imploded buffer."""
    b = _Bits(data)
    lit = b.bits(8)
    if lit > 1:
        raise BlastError("bad literal flag")
    dict_ = b.bits(8)
    if dict_ < 4 or dict_ > 6:
        raise BlastError("bad dictionary size")
    out = bytearray()
    while True:
        if b.bits(1):
            symbol = _LENCODE.decode(b)
            length = _BASE[symbol] + b.bits(_EXTRA[symbol])
            if length == 519:
                return bytes(out)  # end code
            symbol = 2 if length == 2 else dict_
            dist = (_DISTCODE.decode(b) << symbol) + b.bits(symbol) + 1
            if dist > len(out):
                raise BlastError("distance too far back")
            for _ in range(length):  # overlapped copies must go bytewise
                out.append(out[-dist])
        else:
            out.append(_LITCODE.decode(b) if lit else b.bits(8))


def _from_shr(shr):
    """The .DN1 files in the archive, which start after its 58 byte header."""
    out = {}
    pos = 58
    while pos + 168 <= len(shr):
        name = shr[pos:pos + 16].split(b"\0")[0].decode("latin-1").upper()
        size = int.from_bytes(shr[pos + 136:pos + 140], "little")
        pos += 168
        if name.endswith(".DN1"):
            out[name] = blast(shr[pos:pos + size])
        pos += size
    return out


def gather(files):
    """{upper-case name: bytes} of the .DN1 files in {path: bytes}.

    Files given loose are taken over the same ones in an archive.
    """
    loose, packed = {}, {}
    for path, data in files.items():
        name = path.replace("\\", "/").rsplit("/", 1)[-1].upper()
        if name.endswith(".DN1"):
            loose[name] = data
        elif name.endswith(".SHR"):
            packed.update(_from_shr(data))
        elif name.endswith(".ZIP"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                packed.update(gather({n: z.read(n) for n in z.namelist()
                                      if n.upper().endswith((".DN1", ".SHR"))}))
    return {**packed, **loose}


def read(path):
    """The same from a folder, or from one file."""
    if not os.path.isdir(path):
        paths = [path]
    else:
        paths = [os.path.join(path, n) for n in sorted(os.listdir(path))]
    files = {}
    for p in paths:
        if os.path.isfile(p) and p.upper().endswith((".DN1", ".SHR", ".ZIP")):
            with open(p, "rb") as f:
                files[p] = f.read()
    return gather(files)
