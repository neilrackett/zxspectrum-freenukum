#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect the linked engine and check it stays clear of the stack.

    checkfit.py <build folder> <output>
"""
import os
import re
import sys

from pack import ORG, STACK

ROOM = 0x100                # for the stack to grow down into

build, out = sys.argv[1:]
with open(os.path.join(build, "engine.map")) as f:
    m = re.search(r"^_program_end\s*=\s*\$([0-9A-Fa-f]+)", f.read(), re.M)
end = int(m.group(1), 16)
with open(os.path.join(build, "engine_CODE.bin"), "rb") as f:
    data = f.read()
if len(data) != end - ORG:
    raise SystemExit(f"the engine is {len(data)} bytes, not {end - ORG}: "
                     "is there a section that crt.asm does not list?")
with open(out, "wb") as f:
    f.write(data)
free = STACK - ROOM - end
print(f"engine: {len(data)} bytes, ${ORG:04X}-${end:04X}, {free} free")
if free < 0:
    os.remove(out)
    raise SystemExit(f"the engine is {-free} bytes too big")
