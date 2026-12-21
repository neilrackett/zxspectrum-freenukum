# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""What src/game.h calls things, so that the tests need no copies of it."""
import os
import re
from types import SimpleNamespace

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
with open(os.path.join(SRC, "game.h"), encoding="utf-8") as _f:
    _TEXT = re.sub(r"/\*.*?\*/", "", _f.read(), flags=re.S)


def enum(prefix):
    """The enum whose names start with this, as an object with its values."""
    body = next(b for b in re.findall(r"enum \{(.*?)\}", _TEXT, re.S)
                if b.strip().startswith(prefix))
    out, value = {}, 0
    for item in filter(None, map(str.strip, body.split(","))):
        name, _, given = item.partition("=")
        value = int(given, 0) if given else value
        out[name.strip()[len(prefix):]] = value
        value += 1
    return SimpleNamespace(**out)


def struct(name):
    """A struct's fields: {name: offset}, with its size as None's."""
    body = re.search(r"typedef struct \{([^}]*)\} " + name + ";", _TEXT)[1]
    out, at = {}, 0
    for kind, fields in re.findall(r"\b[us](8|16|32) ([^;]*);", body):
        for field in fields.split(","):
            out[field.strip()] = at
            at += int(kind) // 8
    out[None] = at
    return out


def define(name):
    """A plain number that is #defined."""
    return int(re.search(rf"#define {name}\s+(\w+)", _TEXT)[1], 0)
