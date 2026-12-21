#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect the linked engine and check it stays clear of the stack.

    checkfit.py <build folder> <output>
"""
import glob
import os
import re
import sys

ORG, STACK, ROOM = 0x7300, 0xBDB0, 0x100

build, out = sys.argv[1:]
with open(os.path.join(build, "engine.map")) as f:
    m = re.search(r"^_program_end\s*=\s*\$([0-9A-Fa-f]+)", f.read(), re.M)
end = int(m.group(1), 16)
found = [p for p in glob.glob(os.path.join(build, "engine*"))
         if not p.endswith((".map", ".bin.tmp")) and p != out
         and os.path.getsize(p) > 1000]
path = max(found, key=os.path.getmtime)
with open(path, "rb") as f:
    data = f.read()
data = data[:end - ORG].ljust(end - ORG, b"\0")
with open(out, "wb") as f:
    f.write(data)
free = STACK - ROOM - end
print(f"engine: {len(data)} bytes, ${ORG:04X}-${end:04X}, {free} free")
if free < 0:
    os.remove(out)
    raise SystemExit(f"the engine is {-free} bytes too big")
