/* Copyright (C) 2026 Neil Rackett
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Text, the panel under the window, messages, the title and the controls. */
#include "game.h"

u8 hud_dirty, kempston;

#define FONT ((const u8 *)0x3C00)       /* the ROM's, from a space at $3D00 */

/* The panel's own characters, from 128 */
static const u8 glyphs[][8] = {
  { 0x00, 0x66, 0xFF, 0xFF, 0x7E, 0x3C, 0x18, 0x00 },  /* heart */
  { 0x00, 0x66, 0x99, 0x81, 0x42, 0x24, 0x18, 0x00 },  /* empty heart */
  { 0x00, 0x7E, 0xFF, 0xF8, 0x70, 0x60, 0x60, 0x00 },  /* gun */
  { 0x3C, 0x66, 0x66, 0x3C, 0x18, 0x1C, 0x18, 0x1E },  /* key */
  { 0x70, 0x70, 0x70, 0x78, 0x7E, 0x7F, 0x00, 0x7F },  /* boots */
  { 0x54, 0x55, 0x55, 0x7D, 0x7F, 0x3E, 0x3E, 0x3E },  /* glove */
  { 0x66, 0x42, 0x42, 0x66, 0x3C, 0x18, 0x18, 0x18 },  /* clamps */
  { 0x00, 0xFF, 0x81, 0xBD, 0xFF, 0xF1, 0xFF, 0x00 },  /* card */
  { 0x00, 0x00, 0x00, 0xFF, 0x00, 0xFF, 0x00, 0x00 }   /* rule */
};

static void glyph(u8 col, u8 row, u8 attr, u8 c)
{
  u8 *d = (u8 *)(0x4000 | ((u16)(row & 0x18) << 8) | ((row & 7) << 5) | col);
  const u8 *s;
  u8 i, b;
  *(u8 *)(0x5800 + ((u16)row << 5) + col) = attr;
  if (c >= 128) {
    s = glyphs[c - 128];
    for (i = 8; i; i--, d += 256) *d = *s++;
  } else {
    s = FONT + ((u16)c << 3);
    for (i = 8; i; i--, d += 256) {
      b = *s++;
      *d = b | (b >> 1);                /* the ROM's letters, bold */
    }
  }
}

void text(u8 col, u8 row, u8 attr, const char *s)
{
  while (*s) glyph(col++, row, attr, *s++);
}

void clear_rows(u8 row, u8 n, u8 attr)
{
  u8 c;
  for (; n; n--, row++)
    for (c = 0; c < 32; c++) glyph(c, row, attr, ' ');
}

u8 controls(void)
{
  u8 k = keys_read();
  if (kempston) k |= joy_read() & 0x1F;
  return k;
}

static void let_go(void)
{
  while (controls()) wait_frame();
}

static void wait_key(void)
{
  let_go();
  while (!controls()) {
    wait_frame();
    rnd();
  }
  let_go();
}

#define MSGCOL 4                /* a message's text; its box is one more */
#define MSGROW 7
#define MSGWIDTH 24
#define MSGATTR 0x4F

/* Go through a message, wrapped at spaces, printing it or only to see how far
 * down it comes. Returns its last row. */
static u8 wrap(const char *p, u8 print)
{
  u8 row = MSGROW, col = 0, n, i;
  while (*p) {
    for (n = 0; p[n] && p[n] != ' '; n++);
    if (col + n > MSGWIDTH) { row++; col = 0; }
    if (print)
      for (i = 0; i < n; i++) glyph(MSGCOL + col + i, row, MSGATTR, p[i]);
    col += n + 1;
    p += n;
    if (*p) p++;
  }
  return row;
}

/* A box over the window until a key is pressed */
void message(const char *s)
{
  u8 row, col, last = wrap(s, 0);
  for (row = MSGROW - 1; row <= last + 1; row++)
    for (col = MSGCOL - 1; col < MSGCOL + MSGWIDTH + 1; col++)
      glyph(col, row, MSGATTR, ' ');
  wrap(s, 1);
  wait_key();
  r_forget();
}

void help(void)
{
  message(kempston
    ? "KEMPSTON JOYSTICK FOUND: PUSH UP TO USE THINGS OR JUMP. "
      "KEYS: O, P, Q, SPACE: JUMP, M: FIRE, X: QUIT."
    : "O,P: WALK  Q: USE OR JUMP  SPACE: JUMP  M: FIRE  X: QUIT. "
      "CURSOR KEYS AND 0 WORK TOO. NO KEMPSTON JOYSTICK FOUND.");
}

/* ------------------------------------------------------------- the panel */

static void number(u8 row, u32 v, u8 digits)
{
  while (digits--) {
    glyph(7 + digits, row, 0x46, '0' + (u8)(v % 10));
    v /= 10;
  }
}

void hud_frame(void)
{
  u8 c;
  clear_rows(20, 4, 0x47);
  for (c = 0; c < 32; c++) glyph(c, 20, 0x41, 136);
  text(1, 21, 0x45, "SCORE");
  text(1, 23, 0x45, "LIFE");
  text(18, 21, 0x45, "POWER");
  text(18, 23, 0x45, "ITEMS");
  /* the second is the corridor between the others */
  if (level != 2) {
    text(1, 22, 0x45, "LEVEL");
    number(22, level > 2 ? level - 1 : 1, 2);
  }
  hud_dirty = HUD_ALL;
}

static const u8 item_attr[8] = { 0x42, 0x44, 0x41, 0x43, 0x46, 0x47, 0x45, 0x46 };

void hud(void)
{
  u8 i, bit;
  if (hud_dirty & HUD_SCORE) number(21, hero.score, 8);
  if (hud_dirty & HUD_HEALTH)
    for (i = 0; i < 8; i++)
      glyph(7 + i, 23, i < hero.health ? (hero.health < 3 ? 0xC2 : 0x42) : 0x41,
            i < hero.health ? 128 : 129);
  if (hud_dirty & HUD_FIRE)
    for (i = 0; i < 4; i++)
      glyph(24 + i, 21, i < hero.firepower ? 0x46 : 0x41, 130);
  if (hud_dirty & HUD_ITEMS)
    for (i = 0, bit = 0x80; i < 8; i++, bit >>= 1)
      glyph(24 + i, 23, item_attr[i],
            !(hero.inventory & bit) ? ' ' : i < 4 ? 131 : 128 + i);
  hud_dirty = 0;
}

/* ------------------------------------------------------------- the title */

/* Look up a thing in bank 1's directory, for the unpacker */
void directory(u8 entry)
{
  const u8 *d = (const u8 *)(HEADER + NSPRITES * 2) + entry * 3;
  u8 was = bank;
  page_in(1);
  lz_bank = d[0];
  lz_ptr = d[1] | ((u16)d[2] << 8);
  page_in(was);
}

/* A Kempston interface reads as five low bits and nothing above them; with
 * none fitted the bus floats, high more often than not. */
static u8 joy_there(void)
{
  u8 i, v = 0;
  for (i = 0; i < 40; i++) {
    if (!(i & 7)) wait_frame();
    v |= joy_read();
  }
  return !(v & 0xE0) && (v & 3) != 3 && (v & 12) != 12;
}

void title(void)
{
  u8 k, tick = 0;

again:
  directory(DIR_TITLE);
  clear_rows(0, 24, 0);
  if (lz_ptr) {
    lz_open();
    lz_unpack(0x4000 + 6912);
  }
  text(6, 21, 0x46, "FIRE: START  H: HELP");
  kempston = joy_there();
  let_go();
  for (;;) {
    wait_frame();
    rnd();
    if (!(++tick & 15)) {
      u8 i;
      for (i = 0; i < 11; i++)
        *(u8 *)(0x5800 + 21 * 32 + 6 + i) = (tick & 16) ? 0x46 : 0x42;
    }
    k = controls();
    if (k & (K_FIRE | K_JUMP)) break;
    if (k & K_HELP) {
      help();
      goto again;
    }
  }
  let_go();
}
