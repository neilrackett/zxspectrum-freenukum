/* Copyright (C) 2026 Neil Rackett
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The hero and the shots: FreeNukum's fn_hero.c and fn_shot.c, with the same
 * steps, counters and speeds. Both only ever move by half tiles, so a cell is
 * as fine as positions need to be.
 * Copyright 2007-2008 Wolfgang Silbermayr */
#include "game.h"

hero_t hero;

#define NSHOTS 4
typedef struct {
  u8 x, y;                      /* where the hero stood, moving since */
  s8 dir;
  u8 alive;                     /* 0 gone, 1 has just hit, 2 flying */
  u8 f;
} shot;
static shot shots[NSHOTS];

void hero_enter(u8 x, u8 y)
{
  u8 *p = &hero.walking;
  while (p <= &hero.letter) {
    if (p != &hero.health && p != &hero.firepower && p != &hero.inventory)
      *p = 0;
    p++;
  }
  hero.x = x;
  hero.y = y;
  hero.dir = 1;
  hero.tile = 0x34;
  hero.inventory &= ~(INV_RED | INV_GREEN | INV_BLUE | INV_PINK);
}

/* Is anything solid under a hero with their corner at x, y? They are four
 * cells high, which is two tiles, or parts of three off the tile grid. */
static u8 blocked(u8 x, u8 y)
{
  if (SOLID(x, y) || SOLID(x + 1, y)) return 1;
  y += 2;
  if (SOLID(x, y) || SOLID(x + 1, y)) return 1;
  if (!(y & 1)) return 0;
  y++;
  return SOLID(x, y) || SOLID(x + 1, y);
}

static void set_flying(void)
{
  if (!hero.flying) {
    hero.counter = (hero.inventory & INV_BOOT) ? 7 : 6;
    hero.vspeed = 2;
    hero.flying = 1;
  }
}

void hero_jump(void)
{
  if (!hero.flying) snd_play(S_PLAYERJUMP);
  set_flying();
}

void hero_health(s8 by) __z88dk_fastcall
{
  s8 h = hero.health + by;
  if (h < 0) h = 0;
  if (h > 8) h = 8;
  hero.health = h;
  hud_dirty |= HUD_HEALTH;
}

void hero_score(u16 points) __z88dk_fastcall
{
  hero.score += points;
  hud_dirty |= HUD_SCORE;
}

u8 hero_push(s8 dx, s8 dy)
{
  if (blocked(hero.x + dx, hero.y + dy)) return 0;
  hero.x += dx;
  hero.y += dy;
  return 1;
}

void hero_act(void)
{
  u8 i;

  if (hero.immune) hero.immune--;
  if (!hero.immune && hero.hurt) {
    hero.immune = 16;
    hero_health(-1);
    snd_play(hero.health ? S_PLAYERHIT : S_PLAYERDEATH);
  }

  if (hero.walking) {
    if (hero.turned) hero.turned = 0;
    else hero.moved = hero_push(hero.dir, 0);
  }

  if (!hero.flying) {
    hero.vspeed = 0;
  } else if (hero.counter) {
    i = --hero.counter;
    hero.vspeed = i > 3 ? 2 : i > 1 ? 1 : 0;
    for (i = hero.vspeed; i; i--)
      if (!hero_push(0, -1)) {
        hero.counter = 0;
        snd_play(S_HITHEAD);
        break;
      }
  } else {
    if (hero.vspeed != 6) hero.vspeed++;
    for (i = hero.vspeed >> 1; i; i--) hero_push(0, 1);
  }

  if (blocked(hero.x, hero.y + 1)) {
    if (hero.flying) {
      snd_play(S_PLAYERLAND);
      spawn(T_DUST, hero.x, hero.y + 2);
    }
    hero.flying = 0;
    hero.counter = 0;
  } else if (!hero.counter) {
    set_flying();
    hero.counter = 0;
  }

  if (hero.walking && hero.moved && !hero.flying) snd_play(S_WALKING);
}

/* The tiles facing left; facing right is 16 on for a walk, 4 for the rest */
void hero_animate(void)
{
  u8 t, right = 4;
  if (hero.flying) {
    t = hero.counter ? 0x20 : 0x28;
  } else if (hero.walking) {
    hero.frame = (hero.frame + 1) & 3;
    t = hero.frame << 2;
    right = 16;
  } else {
    hero.frame = 0;
    t = 0x30;
    if (hero.shooting) {
      t = 12;
      right = 16;
    }
  }
  hero.tile = hero.dir < 0 ? t : t + right;
}

void hero_draw(void)
{
  if (hero.hidden || (hero.immune & 1)) return;
  spr_id = HERO + hero.tile;
  if (hero.immune == 16) spr_id = hero.dir < 0 ? HERO + 0x38 : HERO + 0x3C;
  base_x = hero.x - 1 - cam_x;
  base_y = hero.y - cam_y;
  sprite_at(AT(0, 0));
  sprite_at(AT(2, 0));
  sprite_at(AT(0, 2));
  sprite_at(AT(2, 2));
}

/* ------------------------------------------------------------- shots */

void shots_clear(void)
{
  u8 i;
  for (i = 0; i < NSHOTS; i++) shots[i].alive = 0;
}

/* Is there a wall there that stops a shot? Some of them break. */
static u8 wall(u8 x, u8 y)
{
  u8 *p, w = wall_tile;
  if (!SOLID(x, y)) return 0;
  p = &TILE_AT(x, y);
  /* by way of w: zsdcc stores to wall_tile, not *p, given the chance */
  if (w == *p && w != 255) {
    *p = --w;                           /* its rubble is the tile before */
    make_solid(x, y, 0);
    snd_play(S_HITABREAKER);
    hero_score(10);
  }
  return 1;
}

/* A step on, and whatever it touches there. Its pixels are the middle four
 * of the hero's sixteen and it hits what it touches, so it reaches a cell
 * further than its own two. */
static void shot_push(shot *s)
{
  actor **v = VIS, *p;
  u8 n, x, y;
  if (s->alive != 2) return;
  x = s->x += s->dir;
  y = s->y;
  for (n = nvis; n; n--) {
    p = *v++;
    if (!p->type || !(p->flags & F_SHOT)) continue;
    if ((u8)(x + 1 - p->x) > p->w || (u8)(y + 2 - p->y) > p->h + 1) continue;
    cur = *p;
    x = actor_shot();
    *p = cur;
    if (x) {
      s->alive = 1;
      return;
    }
    x = s->x;
  }
  if (wall(x, y) || wall(x + 1, y)
      || ((y & 1) && (wall(x, y + 1) || wall(x + 1, y + 1)))) {
    s->alive = 1;
    spawn(T_EXPLOSION, x, y);
  }
}

void shot_fire(void)
{
  u8 i, n = 0;
  shot *s = shots, *free = 0;
  for (i = NSHOTS; i; i--, s++) {
    if (s->alive) n++;
    else free = s;
  }
  if (n >= hero.firepower) return;
  free->x = hero.x;
  free->y = hero.y;
  free->dir = hero.dir;
  free->alive = 2;
  snd_play(S_PLAYERGUN);
  shot_push(free);
}

void shots_act(void)
{
  u8 i;
  shot *s = shots;
  for (i = NSHOTS; i; i--, s++) {
    if (s->alive == 1) s->alive = 0;
    if (!s->alive) continue;
    s->f = (s->f + 1) & 3;
    /* twice, so that every position is covered */
    shot_push(s);
    shot_push(s);
    if ((u8)(s->x - cam_x + 4) >= 40 || (u8)(s->y - cam_y + 4) >= 28)
      s->alive = 0;
  }
}

void shots_draw(void)
{
  u8 i;
  shot *s = shots;
  for (i = NSHOTS; i; i--, s++) {
    if (s->alive != 2) continue;
    spr_id = O(6) + s->f;
    base_x = s->x - cam_x;
    base_y = s->y - cam_y;
    sprite_at(0);
  }
}
