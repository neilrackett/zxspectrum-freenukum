#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Play the built game in spectrum.c and see that things do what they should.

Needs dist/freenukum.z80 and .tap, so the shareware data, and the Spectrum's
ROMs for the tape. What is missing is skipped.
"""
import ctypes
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from spectrum import ROOT, Spectrum  # noqa: E402

SNAP = os.path.join(ROOT, "dist", "freenukum.z80")
TAPE = os.path.join(ROOT, "dist", "freenukum.tap")
SLEEPERS = 0xC000 + 11520 + 1440

HERO = dict(x=0, y=1, dir=2, flying=4, hidden=8, immune=13, health=15,
            firepower=16, inventory=17, letter=18)
ACTOR = dict(type=0, flags=1, x=2, y=3, w=4, h=5, f=6, s=7, c=8, d=9)
(LIFT, EXIT, ROCKET, TELE1, TELE2, GLOVESLOT, BRIDGE, BOSS, KEY, HOLE, DOOR,
 MILL, LASER, CARDSLOT, CARDDOOR) = (
    0x02, 0x12, 0x08, 0x30, 0x31, 0x36, 0x37, 0x44, 0x45, 0x49, 0x4D, 0x2C,
    0x1B, 0x35, 0x22)


class Game(Spectrum):
    def hero(self, field, value=None):
        at = self.symbols["_hero"] + HERO[field]
        if value is None:
            return self.peek(at)
        self.poke(at, value)

    def score(self):
        at = self.symbols["_hero"] + 19
        return self.peek16(at) | self.peek16(at + 2) << 16

    def actors(self, *types):
        out = []
        for at in range(self.peek16("_actors_at"), self.peek16("_scan_end"),
                        10):
            if self.peek(at) and (not types or self.peek(at) in types):
                out.append(at)
        return out

    def sleepers(self, *types):
        out = []
        for at in range(SLEEPERS, self.peek16("_actors_at"), 3):
            r = [self.peek(at + i) for i in range(3)]
            if r[0] and (not types or r[0] in types):
                out.append(tuple(r))
        return out

    def all(self, *types):
        return self.sleepers(*types) + [
            tuple(self.peek(at + i) for i in (0, 2, 3))
            for at in self.actors(*types)]

    def get(self, at, field):
        return self.peek(at + ACTOR[field])

    def solid(self, x, y):
        x, y = x >> 1, y >> 1
        return self.peek(0xC000 + 11520 + y * 16 + (x >> 3)) >> (7 - x % 8) & 1

    def go(self, x, y, ticks=2):
        """Put the hero somewhere, out of harm's way."""
        self.hero("x", x)
        self.hero("y", y)
        self.hero("health", 8)
        self.hero("flying", 0)
        self.ticks(ticks)


def play(level):
    g = Game().play(level)
    g.ticks(2)
    return g


@unittest.skipUnless(os.path.exists(SNAP), "no built game")
class Play(unittest.TestCase):
    def test_levels_start(self):
        for n in range(1, 13):
            with self.subTest(level=n):
                g = play(n)
                x, y = g.hero("x"), g.hero("y")
                self.assertFalse(g.solid(x, y) or g.solid(x, y + 2))
                self.assertGreaterEqual(len(g.actors()), 1)
                g.ticks(50)
                self.assertTrue(g.peek("_playing"))
                self.assertTrue(g.all(EXIT, BOSS), "no way out")

    def test_walk_and_jump(self):
        g = play(1)
        g.ticks(40)
        self.assertEqual(g.hero("flying"), 0)
        x, y = g.hero("x"), g.hero("y")
        g.ticks(1, "P")
        g.ticks(8, "P")
        self.assertIn(g.hero("x") - x, (7, 8, 9))
        g.ticks(3)
        tops = []
        g.ticks(2, "SPACE")
        for _ in range(16):
            tops.append(g.hero("y"))
            g.ticks(1)
        self.assertIn(y - min(tops), (6, 7, 8))
        self.assertEqual(g.hero("y"), y)

    def test_boxes(self):
        g = play(1)
        g.ticks(30)
        boxes = [b for b in g.all(0x16, 0x19, 0x1E, 0x1F, 0x20, 0x10)]
        self.assertTrue(boxes)
        opened = 0
        for t, x, y in boxes:
            if g.solid(x - 4, y) or g.solid(x - 4, y - 2) or g.solid(x - 2, y) \
                    or not g.solid(x - 4, y + 2) \
                    or any(b != (t, x, y) and abs(b[1] - x) < 8
                           and abs(b[2] - y) < 5 for b in g.all()):
                continue
            g.go(x - 4, y - 2, 3)
            g.hero("dir", 1)
            g.ticks(1)
            before = len(g.all(t))
            g.ticks(2, "M")
            g.ticks(8)
            self.assertEqual(len(g.all(t)), before - 1, (t, x, y))
            opened += 1
        self.assertGreater(opened, 0)

    def test_breaking_walls(self):
        g = play(3)
        wall = g.peek("_wall_tile")
        self.assertNotEqual(wall, 255)
        tile = lambda x, y: g.peek(0xC000 + y * 128 + x)
        spot = next((x, y) for y in range(2, 88) for x in range(3, 126)
                    if tile(x, y) == wall and not any(
                        g.solid(2 * (x - i), 2 * (y - j))
                        for i in (1, 2) for j in (0, 1)))
        x, y = spot
        self.assertTrue(g.solid(2 * x, 2 * y))
        g.hero("dir", 1)
        g.go(2 * x - 3, 2 * y, 0)
        score = g.score()
        g.ticks(2, "M")
        g.ticks(3)
        self.assertEqual(tile(x, y), wall - 1)
        self.assertFalse(g.solid(2 * x, 2 * y))
        self.assertGreaterEqual(g.score(), score + 10)

    def test_keys_and_doors(self):
        tried = 0
        for n in range(1, 13):
            g = play(n)
            for k in range(4):
                holes = g.all(HOLE + k)
                doors = g.all(DOOR + k)
                if not holes or not doors:
                    continue
                with self.subTest(level=n, key=k):
                    self.assertTrue(g.all(KEY + k), "no key for the door")
                    # keys fall until they land, so follow it down
                    for _ in range(12):
                        if g.all(KEY + k):
                            _, x, y = g.all(KEY + k)[0]
                            g.go(x, y - 2, 2)
                    self.assertTrue(g.hero("inventory") & 0x80 >> k)
                    _, x, y = holes[0]
                    g.go(x, y - 2, 2)
                    g.ticks(2, "Q")
                    g.ticks(12)
                    self.assertFalse(g.all(DOOR + k), "the door is still there")
                    for _, x, y in doors:
                        self.assertFalse(g.solid(x, y))
                    self.assertFalse(g.hero("inventory") & 0x80 >> k)
                    tried += 1
        self.assertGreater(tried, 5)

    def test_lift(self):
        tried = 0
        for n in range(1, 13):
            g = play(n)
            for at in g.actors(LIFT):
                x, y = g.get(at, "x"), g.get(at, "y")
                if any(g.solid(x + d, y - i) for d in (0, 1)
                       for i in range(1, 12)):
                    continue
                with self.subTest(level=n, lift=(x, y)):
                    g.go(x, y - 4, 3)
                    if g.hero("y") != y - 4:
                        continue
                    g.ticks(4, "Q")
                    if g.hero("x") != x:
                        break           # a fan can blow him off it
                    self.assertLess(g.hero("y"), y - 4)
                    self.assertLess(g.get(at, "y"), y)
                    g.ticks(3)
                    tried += 1
                break
        self.assertGreater(tried, 2)

    def test_teleporters(self):
        tried = 0
        for n in range(1, 13):
            g = play(n)
            one, two = g.all(TELE1), g.all(TELE2)
            if not (one and two):
                continue
            tried += 1
            with self.subTest(level=n):
                _, x, y = one[0]
                g.go(x, y - 2, 2)
                g.ticks(2, "Q")
                # near enough: there can be a fan where he comes out
                self.assertLess(abs(g.hero("x") - two[0][1]), 5)
                self.assertLess(abs(g.hero("y") - two[0][2] + 2), 3)
        self.assertTrue(tried)

    def test_reactor_and_lasers(self):
        tried = 0
        for n in range(1, 13):
            g = play(n)
            if not g.actors(MILL):
                continue
            tried += 1
            at = g.actors(MILL)[0]
            g.poke(at + ACTOR["c"], 1)
            x, y = g.get(at, "x"), g.get(at, "y") + g.get(at, "h") - 2
            side = -4 if not g.solid(x - 4, y) else 4
            g.go(x + side, y - 2, 0)
            g.hero("dir", 1 if side < 0 else 255)
            g.ticks(2, "M")
            g.ticks(3)
            self.assertTrue(g.peek("_lasers_off"), f"level {n}")
        self.assertTrue(tried)

    def test_glove_and_card(self):
        bridges = cards = 0
        for n in range(1, 13):
            g = play(n)
            if g.actors(BRIDGE):
                bridges += 1
                at = g.actors(GLOVESLOT)[0]
                g.hero("inventory", 0x04)
                g.go(g.get(at, "x"), g.get(at, "y") - 2, 2)
                bridge = g.actors(BRIDGE)[0]
                was = g.get(bridge, "w")
                g.ticks(2, "Q")
                g.ticks(20)
                self.assertGreater(g.get(bridge, "w"), was, f"level {n}")
            if g.all(CARDSLOT) and g.actors(CARDDOOR):
                cards += 1
                _, x, y = g.all(CARDSLOT)[0]
                g.hero("inventory", 0x01)
                g.go(x, y - 2, 2)
                g.ticks(2, "Q")
                g.ticks(3)
                self.assertFalse(g.actors(CARDDOOR), f"level {n}")
        self.assertTrue(bridges and cards, (bridges, cards))

    def leave(self, g):
        if g.peek("_level") == 11:      # Dr. Proton is the way out
            self.beat(g)
        else:
            _, x, y = g.all(EXIT)[0]
            g.go(x + 1, y, 3)
            g.ticks(2, "Q")
        for _ in range(400):
            g.run(1)
            if not g.peek("_playing"):
                break
        for _ in range(400):
            g.run(1)
            if g.peek("_playing"):
                return g.peek("_level")
        self.fail("nothing came next")

    def test_campaign(self):
        g = play(1)
        seen = [1]
        while seen[-1] != 12:
            g.ticks(5)
            seen.append(self.leave(g))
        self.assertEqual(seen, [1, 2, 3, 2, 4, 2, 5, 2, 6, 2, 7, 2, 8, 2, 9,
                                2, 10, 2, 11, 2, 12])

    def test_death_starts_again(self):
        g = play(1)
        g.ticks(30)
        g.hero("health", 0)
        g.ticks(20)
        for _ in range(40):
            g.run(6, "M")
            g.run(6)
        self.assertTrue(g.peek("_playing"))
        self.assertEqual(g.hero("health"), 8)

    def beat(self, g):
        _, x, y = g.all(BOSS)[0]
        g.go(x, y, 3)
        at = g.actors(BOSS)[0]
        g.poke(at + ACTOR["c"], 1)
        for _ in range(60):
            if not g.actors(BOSS) or g.get(at, "s") & 0x80:
                break
            x, y = g.get(at, "x"), g.get(at, "y")
            left = not g.solid(x - 3, y)
            g.go(x - 3 if left else x + 5, y, 0)
            g.hero("dir", 1 if left else 255)
            g.hero("immune", 9)
            g.ticks(2, "M")
            g.ticks(1)

    def test_boss(self):
        g = play(11)
        self.beat(g)
        for _ in range(300):
            g.run(1)
            if not g.peek("_playing"):
                break
        self.assertFalse(g.peek("_playing"))
        self.assertTrue(g.peek("_passed"))

    def test_kempston(self):
        g = play(1)
        g.ticks(40)
        g.poke("_kempston", 1)
        joy = g.var("kempston")
        joy.value = 0
        g.ticks(3)
        y = g.hero("y")
        joy.value = 8                   # up, with nothing there: jump
        g.ticks(4)
        joy.value = 0
        self.assertLess(g.hero("y"), y)
        g.ticks(12)
        x = g.hero("x")
        joy.value = 1                   # right
        g.ticks(6)
        joy.value = 0
        self.assertGreater(g.hero("x"), x + 3)

    def test_speed(self):
        """12.5 ticks a second standing still; never below half walking."""
        for n in range(1, 13):
            with self.subTest(level=n):
                g = play(n)
                g.ticks(20)
                g.hero("health", 8)
                self.assertLessEqual(g.ticks(40), 40 * 4.3)
                g.hero("health", 8)
                self.assertLessEqual(g.ticks(40, "P"), 40 * 8)

    def test_wandering(self):
        """A lot of random play leaves the stack and the program alone."""
        import random
        rnd = random.Random(1)
        for n in range(1, 13):
            g = play(n)
            spots = [(x, y) for x in range(4, 250, 2) for y in range(4, 170, 2)
                     if not g.solid(x, y) and not g.solid(x, y + 2)
                     and g.solid(x, y + 4)]
            code = [g.peek(a) for a in range(0x7300, g.symbols["_bank"])]
            for _ in range(25):
                g.go(*rnd.choice(spots), 1)
                g.hero("immune", 16)
                keys = [k for k in ("O", "P", "SPACE", "M", "Q")
                        if rnd.random() < .45]
                g.ticks(12, *keys)
                for _ in range(8):              # messages, a new level
                    if g.peek("_playing") and not g.lib.watch_hits:
                        g.run(6, "M")
                    g.run(3)
            now = [g.peek(a) for a in range(0x7300, g.symbols["_bank"])]
            changed = [hex(0x7300 + i) for i, (p, q) in
                       enumerate(zip(code, now)) if p != q]
            # the few bytes core.asm writes into itself
            self.assertLess(len(changed), 24, (n, changed[:30]))


@unittest.skipUnless(os.path.exists(TAPE), "no built game")
class Tape(unittest.TestCase):
    def test_tape(self):
        s = Game()
        if not s.has_rom:
            self.skipTest("no ROMs")
        with open(TAPE, "rb") as f:
            s.tap(f.read())
        s.run(150)
        s.run(6, "ENTER")               # Tape Loader
        for _ in range(400):
            s.run(1)
        self.assertEqual(s.var("tapepos", ctypes.c_uint32).value,
                         os.path.getsize(TAPE))
        for _ in range(60):
            s.run(6, "SPACE")
            s.run(6)
            if s.peek("_playing"):
                return
        self.fail("the game did not start")


if __name__ == "__main__":
    unittest.main()
