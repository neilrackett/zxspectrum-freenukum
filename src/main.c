/* Copyright (C) 2026 Neil Rackett
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The campaign, a level's loop and the camera: FreeNukum's fn_game.c.
 * Copyright 2007-2008 Wolfgang Silbermayr */
#include "game.h"

__sfr __at 0xFE port_fe;

#define odd ((u8 *)0x6D00)       /* SHOWN, idle while a level loads */
#define TICK 4                  /* frames: 12.5 ticks a second */

u8 wall_tile;
u16 nsleep;
u8 level, passed, playing, lasers_off;

static u16 tile_of[224];        /* the level's tiles, for the animated ones */
static u8 animated[24], nanimated;
static u8 clock;                /* counts ticks */

static void xlat(u8 i, u16 tile)
{
  u16 at = 0xC000 + (tile << 5);
  XLAT_LO[i] = (u8)at;
  XLAT_HI[i] = at >> 8;
}

static void animate_tiles(void)
{
  u8 i, n;
  u16 t;
  for (n = 0; n < nanimated; n++) {
    i = animated[n];
    t = tile_of[i];
    xlat(i, (t & ~3) | ((t + clock) & 3));
  }
}

/* The layout is convert_level()'s in convert.py */
static u8 load_level(u8 n)
{
  u8 i, count, first, x, y, t;
  u16 tile = 0;
  u8 nodd;
  u8 *p;
  sleeper *s = SLEEPERS;

  directory(n);
  if (!lz_ptr) return 0;
  clear_rows(0, 20, 0);
  page_in(0);
  lz_open();
  count = lz_byte();
  first = lz_byte();
  for (i = 0; i < count; i++) {
    tile += lz_byte();
    tile_of[i] = tile;
    xlat(i, tile);
  }
  nanimated = lz_byte();
  for (i = 0; i < nanimated; i++) animated[i] = lz_byte();
  for (i = lz_byte(); i; i--) XLAT_LO[lz_byte()] |= 1;  /* flat: core.asm */
  wall_tile = lz_byte();
  x = lz_byte();
  y = lz_byte();
  hero_enter(x << 1, y << 1);
  nodd = lz_byte();
  p = odd;
  for (i = nodd; i; i--) {
    *p++ = lz_byte();
    *p++ = lz_byte();
  }
  nsleep = lz_byte();
  nsleep |= (u16)lz_byte() << 8;
  actors_at = scan_end = (u16)(SLEEPERS + nsleep);
  for (p = (u8 *)actors_at; p; p++) *p = 0;     /* to the top of memory */

  while ((t = lz_byte()) != 0)
    for (i = lz_byte(); i; i--) {
      x = lz_byte();
      y = lz_byte();
      if (t == T_BELT_LEFT || t == T_BELT_RIGHT || t == T_SNAKE
          || t == T_LOOSEFLOOR || t == T_MILL) {
        spawn_from_level(t, x, y, lz_byte());
      } else if ((u8)(t - T_DOOR_RED) < 4 || t == T_CARDDOOR || t == T_LIFT
                 || t == T_ROCKET || t == T_TELE1 || t == T_TELE2
                 || t == T_GLOVESLOT || t == T_BRIDGE || t == T_BOSS) {
        spawn_from_level(t, x, y, 0);
      } else {
        s->type = t;
        s->x = x;
        s->y = y;
        s++;
      }
    }
  lz_unpack(0xC000 + 11520);
  solid_all(first);
  p = odd;
  for (i = nodd; i; i--) {
    x = *p++ << 1;
    y = *p++ << 1;
    make_solid(x, y, !SOLID(x, y));
  }
  shots_clear();
  r_forget();
  return 1;
}

/* Centre the camera on the hero, and keep it in the level */
static void camera(void)
{
  u8 x = hero.x, y = hero.y;
  x = x < 15 ? 0 : x - 15;
  if (x > 224U) x = 224U;
  y = y < 10 ? 0 : y - 10;
  if (y > 160U) y = 160U;
  cam_x = x;
  cam_y = y;
}

static void draw(void)
{
  r_build();
  actors_draw(0);
  hero_draw();
  actors_draw(F_FRONT);
  shots_draw();
  r_show();
  if (hud_dirty) hud();
}

static u8 play_level(u8 n)
{
  u8 k, i, was = 0xFF, last, pressed, dead = 0, skipped = 0;

  level = n;
  if (!load_level(n)) return 1;         /* not there: on to the next */
  passed = lasers_off = 0;
  playing = 1;
  hud_frame();
  camera();
  for (k = 4; k; k--) wake();
  last = frames;

  while (playing) {
    k = controls();
    pressed = k & ~was;
    if (pressed & K_QUIT) {
      snd_play(S_PLAYERQUIT);
      return 0;
    }
    if (pressed & K_HELP)
      message("O,P: WALK  Q: USE, LIFT  SPACE: JUMP  M: FIRE  X: QUIT. "
              "JOYSTICK: UP TO USE OR JUMP.");

    if (!hero.hidden && hero.health) {
      switch (k & (K_LEFT | K_RIGHT)) {
        case K_LEFT:
          if (hero.dir > 0) { hero.dir = -1; hero.turned = 1; }
          hero.walking = 1;
          break;
        case K_RIGHT:
          if (hero.dir < 0) { hero.dir = 1; hero.turned = 1; }
          hero.walking = 1;
          break;
        default:
          hero.walking = 0;
      }
      if (pressed & K_UP) {
        if (!use_any()) hero_jump();    /* up is jump when nothing is there */
      } else if (!(k & K_UP) && (was & K_UP)) {
        use_stop();
      }
      if (pressed & K_JUMP) hero_jump();
      if (pressed & K_FIRE) shot_fire();
      hero.shooting = (k & K_FIRE) != 0;
    } else {
      hero.walking = 0;
    }
    was = k;

    hero_act();
    shots_act();
    wake();
    nvis = a_scan();
    actors_act();
    hero_animate();
    clock++;
    animate_tiles();
    k = cam_x;
    i = cam_y;
    camera();
    k -= cam_x;
    i -= cam_y;
    if ((u8)(k + 8) > 16 || (u8)(i + 8) > 16)   /* a teleporter */
      for (k = 4; k; k--) wake();
    /* When a busy scene takes too long, every other picture is left out:
     * the game keeps its speed for longer that way */
    if (!skipped && (u8)(frames - last) > TICK + 1) {
      skipped = 1;
    } else {
      skipped = 0;
      draw();
    }

    if (!hero.health && ++dead == 14) return 2;

    /* the next tick is four frames after the last, or now if that's gone */
    while ((u8)(frames - last) < TICK) wait_frame();
    if ((u8)(frames - last) > 4 * TICK) last = frames;
    else last += TICK;
  }
  return passed;
}

static void screenful(const char *a, const char *b)
{
  clear_rows(0, 24, 0);
  message(a);
  clear_rows(0, 24, 0);
  message(b);
}

u8 first_level = 1;             /* the tests change it */

static void campaign(void)
{
  u8 n = first_level, r;
  hero_t saved;

  screenful("SO YOU'RE THE PITIFUL HERO THEY SENT TO STOP ME. I, DR. PROTON, "
            "WILL SOON RULE THE WORLD!",
            "YOU'RE WRONG, PROTON BREATH. I'LL BE DONE WITH YOU AND STILL "
            "HAVE TIME TO WATCH OPRAH!");
  hero.score = 0;
  hero.health = 8;
  hero.firepower = 1;
  hero.inventory = 0;

  while (n < 13) {
    saved = hero;
    r = play_level(n);
    if (!r) return;
    if (r == 2) {                       /* out of health: again */
      page_in(0);
      message("GET READY, DUKE. YOU ARE GOING BACK IN.");
      hero = saved;
      hero.health = 8;
      continue;
    }
    snd_play(S_LEVELDONE);
    /* the service corridor between levels, but not after the last */
    if (n < 12) {
      do {
        r = play_level(2);
      } while (r == 2);
      if (!r) return;
    }
    n += n == 1 ? 2 : 1;
  }
  snd_play(S_THEND);
  screenful("INCREDIBLE WORK, DUKE! YOU WRECKED DR. PROTON'S ARMY OF TECHBOTS "
            "AND SAVED THE CITY!",
            "BUT PROTON HAS FLED TO HIS SECRET MOONBASE. THE CHASE CONTINUES "
            "IN EPISODE TWO!");
}

void main(void)
{
  u8 *d = (u8 *)SPRTAB;
  const u8 *s = (const u8 *)HEADER;
  u16 n;

  port_fe = 0;
  page_in(1);
  for (n = NSPRITES * 2; n; n--) *d++ = *s++;
  directory(DIR_SOUND);
  snd_bank = lz_bank;
  snd_table = lz_ptr;
  im2_start();
  for (;;) {
    title();
    campaign();
  }
}
