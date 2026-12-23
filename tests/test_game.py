#!/usr/bin/env python3
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
"""Play the built game in spectrum.c and see that things do what they should.

Needs dist/freenukum.z80 and .tap, so the shareware data, and the Spectrum's
ROMs for the tape. What is missing is skipped.
"""
import ctypes
import os
import random
import sys
import unittest

import names
from spectrum import ROOT, Spectrum, read, roms

sys.path.insert(0, os.path.join(ROOT, "tools"))
import convert  # noqa: E402

SNAP = os.path.join(ROOT, "dist", "freenukum.z80")
TAPE = os.path.join(ROOT, "dist", "freenukum.tap")
MAP = 0xC000
SOLIDMAP = MAP + 11520
SLEEPERS = SOLIDMAP + 1440

T = names.enum("T_")
HERO = names.struct("hero_t")
ACTOR = names.struct("actor")
SLEEPER = names.struct("sleeper")


class Game(Spectrum):
    def hero(self, field, value=None):
        at = self.symbols["_hero"] + HERO[field]
        if value is None:
            return self.peek(at)
        self.poke(at, value)

    def score(self):
        at = self.symbols["_hero"] + HERO["score"]
        return self.peek16(at) | self.peek16(at + 2) << 16

    def actors(self, *types):
        out = []
        for at in range(self.peek16("_actors_at"), self.peek16("_scan_end"),
                        ACTOR[None]):
            if self.peek(at) and (not types or self.peek(at) in types):
                out.append(at)
        return out

    def sleepers(self, *types):
        out = []
        for at in range(SLEEPERS, self.peek16("_actors_at"), SLEEPER[None]):
            r = [self.peek(at + SLEEPER[k]) for k in ("type", "x", "y")]
            if r[0] and (not types or r[0] in types):
                out.append(tuple(r))
        return out

    def all(self, *types):
        return self.sleepers(*types) + [
            tuple(self.get(at, k) for k in ("type", "x", "y"))
            for at in self.actors(*types)]

    def get(self, at, field):
        return self.peek(at + ACTOR[field])

    def solid(self, x, y):
        x, y = x >> 1, y >> 1
        return self.peek(SOLIDMAP + y * 16 + (x >> 3)) >> (7 - x % 8) & 1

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
                self.assertTrue(g.all(T.EXIT, T.BOSS), "no way out")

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
        g.ticks(2, "Q")
        for _ in range(16):
            tops.append(g.hero("y"))
            g.ticks(1)
        self.assertIn(y - min(tops), (6, 7, 8))
        self.assertEqual(g.hero("y"), y)

    def test_run_jump_and_shoot(self):
        g = play(1)
        g.ticks(40)
        g.ticks(8, "P")                         # out from under a block
        x, y = g.hero("x"), g.hero("y")
        g.ticks(4, "P", "Q", "W", "O")          # O is a real keyboard's ghost
        self.assertEqual(g.hero("x") - x, 4)
        self.assertLess(g.hero("y"), y - 3)
        self.assertTrue(g.hero("shooting"))

    def test_boxes(self):
        g = play(1)
        g.ticks(30)
        boxes = [b for b in g.all(T.BOX_SODA, T.BOX_CHICKEN, T.BOX_BALL, T.BOX_JOY,
                                   T.BOX_DISK, T.BOX_GUN)]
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
            g.ticks(2, "W")
            g.ticks(8)
            self.assertEqual(len(g.all(t)), before - 1, (t, x, y))
            opened += 1
        self.assertGreater(opened, 0)

    def test_breaking_walls(self):
        g = play(3)
        wall = g.peek("_wall_tile")
        self.assertNotEqual(wall, 255)
        tile = lambda x, y: g.peek(MAP + y * 128 + x)
        spot = next((x, y) for y in range(2, 88) for x in range(3, 126)
                    if tile(x, y) == wall and not any(
                        g.solid(2 * (x - i), 2 * (y - j))
                        for i in (1, 2) for j in (0, 1)))
        x, y = spot
        self.assertTrue(g.solid(2 * x, 2 * y))
        g.hero("dir", 1)
        g.go(2 * x - 3, 2 * y, 0)
        score = g.score()
        g.ticks(2, "W")
        g.ticks(3)
        self.assertEqual(tile(x, y), wall - 1)
        self.assertFalse(g.solid(2 * x, 2 * y))
        self.assertGreaterEqual(g.score(), score + 10)

    def test_keys_and_doors(self):
        tried = 0
        for n in range(1, 13):
            g = play(n)
            for k in range(4):
                holes = g.all(T.HOLE_RED + k)
                doors = g.all(T.DOOR_RED + k)
                if not holes or not doors:
                    continue
                with self.subTest(level=n, key=k):
                    self.assertTrue(g.all(T.KEY_RED + k), "no key for the door")
                    # keys fall until they land, so follow it down; and start
                    # a step short in turn, as a fan blows him past one
                    for i in range(12):
                        if g.all(T.KEY_RED + k):
                            _, x, y = g.all(T.KEY_RED + k)[0]
                            g.go(x - i % 2 * 2, y - 2, 2)
                    self.assertTrue(g.hero("inventory") & 0x80 >> k)
                    _, x, y = holes[0]
                    g.go(x, y - 2, 2)
                    g.ticks(2, "Q")
                    g.ticks(12)
                    self.assertFalse(g.all(T.DOOR_RED + k), "the door is still there")
                    for _, x, y in doors:
                        self.assertFalse(g.solid(x, y))
                    self.assertFalse(g.hero("inventory") & 0x80 >> k)
                    tried += 1
        self.assertGreater(tried, 5)

    def test_lift(self):
        tried = 0
        for n in range(1, 13):
            g = play(n)
            for at in g.actors(T.LIFT):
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
            one, two = g.all(T.TELE1), g.all(T.TELE2)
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
            if not g.actors(T.MILL):
                continue
            tried += 1
            at = g.actors(T.MILL)[0]
            g.poke(at + ACTOR["c"], 1)
            x, y = g.get(at, "x"), g.get(at, "y") + g.get(at, "h") - 2
            side = -4 if not g.solid(x - 4, y) else 4
            g.go(x + side, y - 2, 0)
            g.hero("dir", 1 if side < 0 else 255)
            g.ticks(2, "W")
            g.ticks(3)
            self.assertTrue(g.peek("_lasers_off"), f"level {n}")
        self.assertTrue(tried)

    def test_glove_and_card(self):
        bridges = cards = 0
        for n in range(1, 13):
            g = play(n)
            if g.actors(T.BRIDGE):
                bridges += 1
                at = g.actors(T.GLOVESLOT)[0]
                g.hero("inventory", 0x04)
                g.go(g.get(at, "x"), g.get(at, "y") - 2, 2)
                bridge = g.actors(T.BRIDGE)[0]
                was = g.get(bridge, "w")
                g.ticks(2, "Q")
                g.ticks(20)
                self.assertGreater(g.get(bridge, "w"), was, f"level {n}")
            if g.all(T.CARDSLOT) and g.actors(T.CARDDOOR):
                cards += 1
                _, x, y = g.all(T.CARDSLOT)[0]
                g.hero("inventory", 0x01)
                g.go(x, y - 2, 2)
                g.ticks(2, "Q")
                g.ticks(3)
                self.assertFalse(g.actors(T.CARDDOOR), f"level {n}")
        self.assertTrue(bridges and cards, (bridges, cards))

    def leave(self, g):
        if g.peek("_level") == 11:      # Dr. Proton is the way out
            self.beat(g)
        else:
            _, x, y = g.all(T.EXIT)[0]
            g.go(x + 1, y, 3)
            g.ticks(2, "Q")
        g.until_playing(400, False)
        self.assertTrue(g.until_playing(400), "nothing came next")
        return g.peek("_level")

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
            g.tap_key("SPACE")
        self.assertTrue(g.peek("_playing"))
        self.assertEqual(g.hero("health"), 8)

    def beat(self, g):
        _, x, y = g.all(T.BOSS)[0]
        g.go(x, y, 3)
        at = g.actors(T.BOSS)[0]
        g.poke(at + ACTOR["c"], 1)
        for _ in range(60):
            if not g.actors(T.BOSS) or g.get(at, "s") & 0x80:
                break
            x, y = g.get(at, "x"), g.get(at, "y")
            left = not g.solid(x - 3, y)
            g.go(x - 3 if left else x + 5, y, 0)
            g.hero("dir", 1 if left else 255)
            g.hero("immune", 9)
            g.ticks(2, "W")
            g.ticks(1)

    def test_boss(self):
        g = play(11)
        self.beat(g)
        self.assertTrue(g.until_playing(300, False))
        self.assertTrue(g.peek("_passed"))

    def test_buttons(self):
        for keys, does in ((["Q"], "jump"), (["W"], "fire"),
                           (["SPACE"], None), (["7"], None), (["0"], None),
                           (["X"], "quit"), (["SHIFT", "SPACE"], "quit")):
            g = play(1)
            g.ticks(40)
            g.ticks(2, *keys)
            did = {"fire": g.hero("shooting"), "jump": g.hero("flying"),
                   "quit": g.ticks(1) == 12}    # no tick came: on the title
            self.assertEqual([k for k, v in did.items() if v],
                             [does] if does else [], keys)
        g = play(1)
        g.ticks(40)
        x = g.hero("x")
        g.ticks(4, "5")
        g.ticks(4, "8")
        self.assertFalse(g.hero("walking"))
        self.assertEqual(g.hero("x"), x)        # the numbers do nothing

    def test_story(self):
        """Each picture is there, whole but for the box with the words."""
        def cells(screen, box):
            return [(screen[6144 + row * 32 + col], [
                screen[(row & 24) << 8 | y << 8 | (row & 7) << 5 | col]
                for y in range(8)])
                for row in range(24) if row not in box for col in range(32)]

        for level, shows in (1, "PROTON DUKE"), (13, "PROTON DUKE END END"):
            g = Game()
            g.z80(read(SNAP))
            g.run(150)
            g.poke("_first_level", level)
            for name in shows.split():
                g.tap_key("SPACE")
                g.run(80)
                at = names.define("HEADER") + 2 * names.define("NSPRITES") \
                    + 3 * names.define("DIR_" + name)
                bank, where = g.peek(at, 1), g.peek16(at + 1, 1) - 0xC000
                want = convert.unpack(bytes(g.ram[
                    bank * 0x4000 + where:(bank + 1) * 0x4000]), 6912)
                box = range(8, 14) if name == "END" else range(18, 24)
                self.assertEqual(cells(g.screen(), box), cells(want, box),
                                 (level, name))
            g.tap_key("SPACE")
            self.assertEqual(g.until_playing(150), level == 1)

    def test_help(self):
        if not roms():
            self.skipTest("no ROMs")
        rom = roms()[1]
        font = {rom[at:at + 8]: chr((at - 0x3C00) // 8)
                for at in range(0x3D00, 0x3FF8, 8)}
        for joy, last in (0xFF, "No Kempston joystick"), \
                (0, "Push up    Jump or use"):
            g = Game()
            g.z80(read(SNAP))
            g.var("kempston").value = joy
            g.run(150)
            title = g.screen()
            g.tap_key("H")
            g.run(20)
            help_ = g.screen()
            lines = ["".join(font.get(bytes(
                help_[(row & 24) << 8 | y << 8 | (row & 7) << 5 | col]
                for y in range(8)), "?") for col in range(4, 28)).rstrip()
                for row in range(7, 15)]
            self.assertEqual(lines[0], "Q          Jump or use")
            self.assertIn(last, lines)
            self.assertNotIn("?", "".join(lines))
            g.tap_key("SPACE")                  # away with it, and no start
            g.run(60)
            self.assertEqual(g.screen(), title)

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

    def test_colours_in_front_of_walls(self):
        """The hero has his colours, and the wall's PAPER but not its INK."""
        def look(level, x, y):
            g = play(level)
            g.go(x, y, 6)
            g.hero("immune", 0)
            g.ticks(2)
            d = g.screen()
            cx = g.hero("x") - g.peek("_cam_x")
            cy = g.hero("y") - g.peek("_cam_y")
            return [{d[6144 + (cy + r) * 32 + cx + i] for i in (0, 1)}
                    for r in range(4)]
        # dark: yellow, red, a red arm and a white gun, blue, all BRIGHT
        self.assertEqual(look(1, 118, 56),
                         [{0x46}, {0x42}, {0x42, 0x47}, {0x41}])
        # light grey: the gun is black, and nothing is BRIGHT
        self.assertEqual(look(3, 110, 64),
                         [{0x3E}, {0x3A}, {0x3A, 0x38}, {0x39}])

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
        rnd = random.Random(1)
        for n in range(1, 13):
            g = play(n)
            spots = [(x, y) for x in range(4, 250, 2) for y in range(4, 170, 2)
                     if not g.solid(x, y) and not g.solid(x, y + 2)
                     and g.solid(x, y + 4)]
            code = [g.peek(a) for a in range(g.symbols["_start"],
                                             g.symbols["_bank"])]
            for _ in range(25):
                g.go(*rnd.choice(spots), 1)
                g.hero("immune", 16)
                keys = [k for k in ("O", "P", "W", "Q")
                        if rnd.random() < .45]
                g.ticks(12, *keys)
                for _ in range(8):
                    if not g.peek("_playing"):
                        g.run(6)                # a new level is on its way
                    elif g.ticks(1) == 12:
                        g.tap_key("SPACE")          # a message is in the way
                    else:
                        break
            changed = [hex(a) for a, was in enumerate(code, g.symbols["_start"])
                       if g.peek(a) != was]
            # the few bytes core.asm writes into itself
            self.assertLess(len(changed), 24, (n, changed[:30]))


@unittest.skipUnless(os.path.exists(TAPE), "no built game")
class Tape(unittest.TestCase):
    def test_tape(self):
        s = Game()
        if not s.has_rom:
            self.skipTest("no ROMs")
        s.tap(read(TAPE))
        s.run(150)
        s.run(6, "ENTER")               # Tape Loader
        s.run(400)
        self.assertEqual(s.var("tapepos", ctypes.c_uint32).value,
                         os.path.getsize(TAPE))
        s.start()


if __name__ == "__main__":
    unittest.main()
