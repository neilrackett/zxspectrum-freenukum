/* Copyright (C) 2026 Neil Rackett
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Everything in a level but the hero, their shots and the walls: the ST
 * port's fn_actor.c, folded from a function table with seven entries a type
 * into a table of numbers and a few switches. Speeds, counters, lives and
 * scores are the ST's.
 * Copyright 2007-2008 Wolfgang Silbermayr */
#include "game.h"

u8 nvis;
static actor *using;            /* what up is being held on */

/* The actor whose turn it is, copied out of the table and back again. At a
 * fixed address every field is one instruction away; through a pointer it is
 * five, and there are a great many fields below. */
actor cur;
static actor made;
#define a (&cur)

typedef struct {
  u8 flags, w, h;               /* cells */
  u16 sprite;
  u8 frames;
} kind;

#define BOX(n)  { F_SHOT | F_BOX, 2, 2, O(n), 1 }
#define ITEM(n, f) { F_ITEM, 2, 2, O(n), f }
#define NONE    { 0, 2, 2, 0, 1 }

/* by type, from 1 */
static const kind kinds[T_COUNT] = {
  NONE,
  BOX(0),                                       /* 01 grey box, empty */
  { F_USE | F_ALWAYS, 2, 2, O(5), 1 },          /* 02 lift */
  NONE,
  { F_ALWAYS, 2, 2, 0, 4 },                     /* 04 belt, left */
  NONE,
  { F_ALWAYS, 2, 2, 0, 4 },                     /* 06 belt, right */
  BOX(0),                                       /* 07 boots */
  { F_SHOT | F_ALWAYS, 2, 2, O(11), 1 },        /* 08 rocket */
  BOX(0),                                       /* 09 clamps */
  { F_FRONT, 6, 2, O(24), 1 },                  /* 0A fire to the right */
  { F_FRONT, 6, 2, O(29), 1 },                  /* 0B fire to the left */
  { F_HURT | F_SHOT, 2, 2, A(0), 4 },           /* 0C flying bot */
  { 0, 4, 4, A(10), 1 },                        /* 0D foot bot */
  { F_HURT | F_SHOT | F_FRONT, 4, 2, A(34), 4 }, /* 0E tank bot */
  { F_HURT | F_SHOT, 2, 2, A(48), 4 },          /* 0F fire wheel */
  BOX(0),                                       /* 10 gun */
  { F_HURT | F_SHOT | F_FRONT, 2, 2, A(80), 3 }, /* 11 robot */
  { F_USE, 4, 4, A(96), 1 },                    /* 12 exit */
  BOX(0),                                       /* 13 bomb */
  { F_HURT | F_SHOT | F_FRONT | F_ALWAYS, 2, 2, A(122), 1 }, /* 14 snake */
  NONE,
  BOX(101),                                     /* 16 soda */
  { F_HURT | F_SHOT | F_FRONT, 2, 2, A(136), 4 }, /* 17 crawler, left */
  { F_HURT | F_SHOT | F_FRONT, 2, 2, A(140), 4 }, /* 18 crawler, right */
  BOX(101),                                     /* 19 chicken */
  { F_ALWAYS, 2, 2, 0, 1 },                     /* 1A loose floor */
  { F_HURT | F_FRONT, 2, 2, O(50), 4 },         /* 1B laser */
  { F_SHOT, 2, 4, A(156), 4 },                  /* 1C fan blowing left */
  { F_SHOT, 2, 4, A(156), 4 },                  /* 1D fan blowing right */
  BOX(100), BOX(100), BOX(100),                 /* 1E ball, joystick, disk */
  BOX(0),                                       /* 21 glove */
  { 0, 2, 2, O(65), 4 },                        /* 22 card door */
  { F_HURT | F_SHOT, 4, 4, A(166), 2 },         /* 23 helicopter */
  BOX(100),                                     /* 24 balloon */
  { F_SHOT, 2, 2, A(200), 1 },                  /* 25 camera */
  { 0, 2, 2, A(203), 1 },                       /* 26 broken wall */
  NONE, NONE,
  { 0, 2, 2, A(206), 1 },                       /* 29 window in stone */
  BOX(0),                                       /* 2A full life */
  { F_SHOT | F_FRONT, 4, 2, O(83), 1 },         /* 2B falling sign */
  { F_SHOT | F_ALWAYS, 2, 2, O(90), 5 },        /* 2C mill */
  { F_HURT | F_FRONT, 2, 2, O(95), 1 },         /* 2D spike */
  BOX(100), BOX(100),                           /* 2E flag, radio */
  { F_USE | F_FRONT, 2, 2, A(212), 1 },         /* 30 teleporter */
  { F_USE | F_FRONT, 2, 2, A(212), 1 },         /* 31 teleporter */
  { F_HURT | F_SHOT, 2, 2, A(223), 1 },         /* 32 bouncing mine */
  NONE,
  BOX(0),                                       /* 34 access card */
  { F_USE, 2, 2, O(105), 8 },                   /* 35 card slot */
  { F_USE | F_ALWAYS, 2, 2, O(114), 4 },        /* 36 glove slot */
  { F_ALWAYS, 2, 2, 0, 1 },                     /* 37 bridge */
  BOX(0), BOX(0), BOX(0), BOX(0),               /* 38 letters */
  { F_HURT | F_SHOT, 2, 4, A(116), 1 },         /* 3C hopper */
  { F_HURT | F_SHOT, 2, 2, A(242), 2 },         /* 3D gnome */
  { 0, 2, 2, A(256), 1 },                       /* 3E fence */
  { 0, 2, 2, A(253), 1 },                       /* 3F window, left */
  { 0, 2, 2, A(254), 1 },                       /* 40 window, right */
  { F_USE, 2, 2, O(123), 1 },                   /* 41 note */
  { F_USE, 4, 2, A(260), 1 },                   /* 42 screen */
  NONE,
  { F_HURT | F_SHOT | F_ALWAYS, 4, 4, A(274), 2 }, /* 44 the boss */
  { F_ITEM, 2, 2, O(124), 1 }, { F_ITEM, 2, 2, O(125), 1 },     /* 45 keys */
  { F_ITEM, 2, 2, O(126), 1 }, { F_ITEM, 2, 2, O(127), 1 },
  { F_USE, 2, 2, O(137), 1 }, { F_USE, 2, 2, O(138), 1 },       /* 49 holes */
  { F_USE, 2, 2, O(139), 1 }, { F_USE, 2, 2, O(140), 1 },
  { 0, 2, 2, O(128), 1 }, { 0, 2, 2, O(128), 1 },               /* 4D doors */
  { 0, 2, 2, O(128), 1 }, { 0, 2, 2, O(128), 1 },
  ITEM(58, 1),                                  /* 51 ball */
  { F_ITEM | F_SHOT, 2, 2, O(44), 1 },          /* 52 chicken */
  { F_ITEM | F_SHOT, 2, 2, A(128), 4 },         /* 53 soda */
  ITEM(60, 1), ITEM(59, 1), ITEM(97, 3), ITEM(102, 3), /* 54 disk... radio */
  { F_HURT, 2, 2, A(223), 1 },                  /* 58 mine */
  { F_HURT | F_FRONT, 2, 2, O(148), 1 },        /* 59 spikes up */
  { F_HURT | F_FRONT, 2, 2, O(149), 1 },        /* 5A spikes down */
  NONE,
  NONE, NONE, NONE, NONE,
  { 0, 2, 2, A(42), 6 },                        /* 60 explosion */
  { F_FRONT, 2, 2, O(19), 5 },                  /* 61 dust */
  { F_FRONT, 2, 2, O(34), 5 },                  /* 62 steam */
  { F_FRONT, 2, 2, A(83), 7 },                  /* 63 robot going */
  { F_FRONT, 2, 2, A(90), 6 },                  /* 64 flash */
  { F_HURT, 2, 2, A(90), 6 },                   /* 65 bomb fire */
  { 0, 2, 2, A(112), 2 },                       /* 66 bomb */
  { F_FRONT, 2, 2, O(1), 1 },                   /* 67 spark */
  { F_FRONT, 2, 2, NUMB, 2 },                   /* 68 points */
  { F_HURT, 2, 2, O(39), 1 },                   /* 69 bad shot, left */
  { F_HURT, 2, 2, O(41), 1 },                   /* 6A bad shot, right */
  { 0, 2, 2, A(132), 4 },                       /* 6B soda in flight */
  { F_SHOT, 2, 4, O(69), 1 },                   /* 6C balloon */
  ITEM(45, 1),                                  /* 6D two chickens */
  ITEM(10, 1), ITEM(18, 1), ITEM(43, 1), ITEM(63, 1), /* 6E boots... glove */
  ITEM(74, 8), ITEM(64, 1),                     /* 72 life, card */
  ITEM(118, 1), ITEM(119, 1), ITEM(120, 1), ITEM(121, 1) /* 74 letters */
};

/* ---------------------------------------------------------- helpers */

static u16 seed = 0x4E51;
u8 rnd(void)
{
  seed ^= seed << 7;
  seed ^= seed >> 9;
  seed ^= seed << 8;
  return (u8)seed;
}

void make_solid(u8 x, u8 y, u8 on)
{
  set_x = x;
  set_y = y;
  set_v = on;
  solid_set();
}

/* Do cur and the hero overlap? With grow of 1, touching is enough. */
static u8 touching(u8 grow) __z88dk_fastcall
{
  return (u8)(hero.x + 1 + grow - a->x) < (u8)(a->w + 1 + grow + grow)
      && (u8)(hero.y + 3 + grow - a->y) < (u8)(a->h + 3 + grow + grow);
}

/* Put whatever is out of the way, and as it was, back to sleep. There is
 * always a sleeper's place for it: the one it woke from, or its box's. */
static u8 doze(void)
{
  actor *p;
  sleeper *s = SLEEPERS;
  u8 any = 0;
  for (p = ACTORS; (u16)p < scan_end; p++) {
    if (!p->type || p->s || (p->flags & F_ALWAYS)) continue;
    if (p->type >= T_EXPLOSION && !(p->flags & F_ITEM)) continue;
    if (p->type == T_BOUNCER || p->type == T_LOOSEFLOOR) continue;
    if ((u8)(p->type - T_DOOR_RED) < 4 || p->type == T_CARDDOOR
        || p->type == T_TELE1 || p->type == T_TELE2) continue;
    if ((u8)(p->x - cam_x + 16) < 64 && (u8)(p->y - cam_y + 16) < 52)
      continue;
    while (s->type) s++;
    if ((u16)s >= actors_at) break;
    s->type = p->type;
    s->x = p->x;
    s->y = p->y;
    p->type = 0;
    any = 1;
  }
  return any;
}

actor *spawn(u8 type, u8 x, u8 y)
{
  actor *p = ACTORS;
  const kind *k;
  while (p->type) {
    p++;
    if ((u16)p > ACTORSEND) {
      if (!doze()) return 0;
      p = ACTORS;
    }
  }
  if ((u16)(p + 1) > scan_end) scan_end = (u16)(p + 1);
  made.type = type;
  made.x = x;
  made.y = y;
  k = &kinds[type];
  made.flags = k->flags;
  made.w = k->w;
  made.h = k->h;
  made.f = made.s = made.c = 0;
  made.d = -1;
  *p = made;
  if (type == T_EXPLOSION) snd_play(S_BOMBEXPLODE);
  if (type == T_BADSHOT_L || type == T_BADSHOT_R) snd_play(S_ENEMYSHOT);
  return p;
}

/* Something else, where cur is */
static void here(u8 type) __z88dk_fastcall
{
  spawn(type, a->x, a->y);
}

/* Four from the middle of cur; the ST throws up to twenty */
static void sparks(void)
{
  actor *p;
  u8 n;
  for (n = 0; n < 4; n++) {
    p = spawn(T_SPARK, a->x + (a->w >> 1) - 1, a->y + (a->h >> 1) - 1);
    if (!p) return;
    p->s = n;
    p->c = 9;
    p->d = (rnd() & 3) - 1;     /* cells across every other tick */
    if (p->d == 2) p->d = -1;
  }
}

/* n: 100, 200, 500, 1000, 2000, 5000, 10000 */
static const u16 worth[] = { 100, 200, 500, 1000, 2000, 5000, 10000 };
static void points(u8 n) __z88dk_fastcall
{
  actor *p = spawn(T_SCORE, a->x, a->y);
  if (p) {
    p->s = n << 1;
    p->c = 40;
  }
  hero_score(worth[n]);
}

/* ------------------------------------------------------ level objects */

void spawn_from_level(u8 type, u8 x, u8 y, u8 param)
{
  actor *p = spawn(type, x, y);
  if (!p) return;
  cur = made;
  switch (type) {
    case T_BELT_LEFT: case T_BELT_RIGHT: case T_LOOSEFLOOR:
      a->w = param << 1;
      break;
    case T_MILL:
      a->h = param << 1;
      a->c = 10;
      break;
    case T_FAN_LEFT: case T_FAN_RIGHT:
      a->s = 10;
      break;
    case T_COPTER:
      a->c = 3;
      break;
    case T_BOSS:
      a->c = 20;
      a->d = 1;
      a->s = 1;                 /* down */
      break;
    case T_BOUNCER:
      a->f = a->y;
      break;
    case T_SNAKE:
      /* its place on the path; f and c hold where the path is */
      a->s = param;
      a->f = a->x;
      a->c = a->y;
      break;
  }
  *p = cur;
}

/* Wake the sleepers the window is coming to, a quarter of them at a time */
void wake(void)
{
  static u8 quarter;
  u8 part = (nsleep >> 2) + 1;
  sleeper *s;
  quarter = (quarter + 1) & 3;
  s_ptr = (u16)(SLEEPERS + part * quarter);
  s_left = part;
  if ((u16)(SLEEPERS + part * quarter) >= actors_at) return;
  if (quarter == 3) s_left = (u8)(nsleep - part * 3);
  while ((s = (sleeper *)s_next()) != 0) {
    u8 t = s->type;
    s->type = 0;
    spawn_from_level(t, s->x, s->y, 0);
  }
}

/* ------------------------------------------------------------ picking up */

static void pick_up(void)
{
  u8 t = a->type, inv = 0;
  a->type = 0;
  switch (t) {
    case T_KEY_RED: case T_KEY_RED + 1: case T_KEY_RED + 2: case T_KEY_PINK:
      snd_play(S_GETKEY);
      inv = INV_RED >> (t - T_KEY_RED);
      break;
    case T_BALL:
      points(0);
      snd_play(S_GETBONUSOBJ);
      break;
    case T_CHICKEN:
      points(0);
      hero_health(1);
      snd_play(S_GETFOODITEM);
      break;
    case T_CHICKEN2:
      points(1);
      hero_health(2);
      snd_play(S_GETFOODITEM);
      break;
    case T_SODA:
      points(1);
      hero_health(1);
      snd_play(S_GETFOODITEM);
      break;
    case T_DISK:
      points(5);
      snd_play(S_GETBONUSOBJ);
      break;
    case T_JOY:
      points(4);
      snd_play(S_GETBONUSOBJ);
      break;
    case T_FLAG: case T_RADIO:
      /* worth what it shows at the time */
      if (a->f == 0) points(0);
      else if (a->f == 1) points(4);
      else points(5);
      snd_play(S_GETBONUSOBJ);
      break;
    case T_LETTER1: case T_LETTER2: case T_LETTER3: case T_LETTER4:
      t -= T_LETTER1;
      if (t == hero.letter) hero.letter++;
      else hero.letter = t ? 0 : 1;
      if (hero.letter == 4) {
        points(6);
        snd_play(S_GETDUKESND);
      } else {
        points(2);
        snd_play(S_SPECIALITEM);
      }
      break;
    case T_LIFE:
      hero_health(8);
      points(3);
      snd_play(S_GETBONUSOBJ);
      break;
    case T_GUN:
      if (hero.firepower < 4) hero.firepower++;
      hud_dirty |= HUD_FIRE;
      points(3);
      snd_play(S_GETPOWERUP);
      break;
    case T_BOOTS: inv = INV_BOOT; snd_play(S_SPECIALITEM); break;
    case T_CLAMPS: inv = INV_CLAMP; snd_play(S_SPECIALITEM); break;
    case T_GLOVE: inv = INV_GLOVE; snd_play(S_SPECIALITEM); break;
    case T_CARD: inv = INV_CARD; snd_play(S_SPECIALITEM); break;
  }
  if (inv) {
    hero.inventory |= inv;
    hud_dirty |= HUD_ITEMS;
    points(3);
  }
}

/* What a box holds, by box */
static u8 contents(u8 t)
{
  switch (t) {
    case T_BOX_BOOTS: return T_BOOTS;
    case T_BOX_CLAMPS: return T_CLAMPS;
    case T_BOX_GUN: return T_GUN;
    case T_BOX_BOMB: return T_BOMB;
    case T_BOX_SODA: return T_SODA;
    case T_BOX_CHICKEN: return T_CHICKEN;
    case T_BOX_BALL: return T_BALL;
    case T_BOX_JOY: return T_JOY;
    case T_BOX_DISK: return T_DISK;
    case T_BOX_GLOVE: return T_GLOVE;
    case T_BOX_BALLOON: return T_BALLOON;
    case T_BOX_LIFE: return T_LIFE;
    case T_BOX_FLAG: return T_FLAG;
    case T_BOX_RADIO: return T_RADIO;
    case T_BOX_CARD: return T_CARD;
    case T_BOX_EMPTY: return 0;
  }
  return t - T_BOX_L1 + T_LETTER1;
}

/* ---------------------------------------------------------------- shot */

static void destroyed(u8 n) __z88dk_fastcall
{
  points(n);
  sparks();
  a->type = 0;
}

/* Returns whether the shot stops here */
u8 actor_shot(void)
{
  u8 t = a->type;
  if (a->flags & F_BOX) {
    snd_play(S_BOXEXPLODE);
    a->type = 0;
    sparks();
    t = contents(t);
    if (t) spawn(t, a->x, t == T_BALLOON ? a->y - 2 : a->y);
    return 1;
  }
  if (a->flags & F_HURT) snd_play(S_SMALLDEATH);
  switch (t) {
    case T_SODA:
      snd_play(S_COKECANHIT);
      a->type = 0;
      here(T_SODAFLY);
      break;
    case T_CHICKEN:
      a->type = 0;
      here(T_CHICKEN2);
      break;
    case T_ROBOT:
      hero_score(100);
      a->type = 0;
      here(T_ROBOTGONE);
      break;
    case T_FIREWHEEL:
      if (a->flags & F_FRONT) break;    /* its fire is on: no harm done */
      /* fall through */
    case T_TANKBOT:
      if (a->s < 2) a->s++;
      break;
    case T_CRAWL_LEFT: case T_CRAWL_RIGHT:
      hero_score(100);
      a->type = 0;
      here(T_STEAM);
      here(T_EXPLOSION);
      break;
    case T_ROCKET:
      if (a->s) return 0;
      snd_play(S_ROCKET);
      a->s = 1;
      make_solid(a->x, a->y + 2, 0);
      break;
    case T_FAN_LEFT: case T_FAN_RIGHT:
      a->s = 9;
      here(T_STEAM);
      break;
    case T_CAMERA:
      snd_play(S_SMALLDEATH);
      points(0);
      a->type = 0;
      here(T_EXPLOSION);
      break;
    case T_ACME:
      if (a->c) destroyed(2);
      break;
    case T_MILL:
      sparks();
      if (--a->c) break;
      lasers_off = 1;
      snd_play(S_HITREACTOR);
      hero_score(10000);
      destroyed(6);
      break;
    case T_FLYBOT: destroyed(0); break;
    case T_GNOME: destroyed(2); break;
    case T_SNAKE: destroyed(3); break;
    case T_HOPPER:
      snd_play(S_RABBITGONE);
      destroyed(2);
      break;
    case T_COPTER:
      if (--a->c) {
        sparks();
        snd_play(S_COKECANHIT);
      } else {
        destroyed(4);
        here(T_EXPLOSION);
      }
      break;
    case T_BOSS:
      if (a->s & 0x80) return 0;
      sparks();
      if (--a->c) {
        snd_play(S_COKECANHIT);
      } else {
        snd_play(S_BADGUYISDED);
        snd_play(S_BADGUYGOUP);
        points(6);
        a->s = 0x80;
        a->flags &= ~F_HURT;
      }
      break;
    case T_BALLOON:
      a->s = 1;
      here(T_STEAM);
      break;
  }
  return 1;
}

/* ------------------------------------------------------------ using */

static const char * const hints[] = {
  "SHOOT THE BOXES. MOST HOLD SOMETHING GOOD, SOME HOLD A BOMB.",
  "COLLECT D-U-K-E IN ORDER FOR 10,000 POINTS.",
  "HOLD UP TO RIDE A LIFT.",
  "SHOOT A FIRE WHEEL WHILE ITS FIRE IS OUT.",
  "DESTROY THE REACTOR TO TURN OFF THE LASERS.",
  "YOU NEED THE GLOVE TO WORK A HAND PANEL.",
  "SOME FLOORS GIVE WAY THE SECOND TIME.",
  "PUSH UP AT A TELEPORTER TO USE IT."
};

static const char * const nokey[] = {
  "YOU DON'T HAVE THE RED KEY", "YOU DON'T HAVE THE GREEN KEY",
  "YOU DON'T HAVE THE BLUE KEY", "YOU DON'T HAVE THE PINK KEY"
};

static void open_all(u8 type)
{
  actor *p;
  for (p = ACTORS; (u16)p < scan_end; p++)
    if (p->type == type) {
      p->s = 1;
      p->flags |= F_ALWAYS;     /* they open wherever they are */
    }
}

static void use(void)
{
  actor *p;
  u8 t = a->type;
  switch (t) {
    case T_LIFT:
      snd_play(S_ELEVATOR);
      if ((u8)(hero.y + 4) == a->y) a->s = 1;
      break;
    case T_EXIT:
      if (a->s) break;
      snd_play(S_DOORSND);
      a->s = 1;
      passed = 1;
      break;
    case T_TELE1: case T_TELE2:
      snd_play(S_TELEPORT);
      t = t == T_TELE1 ? T_TELE2 : T_TELE1;
      for (p = ACTORS; (u16)p < scan_end; p++)
        if (p->type == t) {
          hero.x = p->x;
          hero.y = p->y - 2;
          break;
        }
      break;
    case T_CARDSLOT:
      snd_play(S_FORCEFIELD);
      if (a->s) break;
      if (hero.inventory & INV_CARD) {
        hero.inventory &= ~INV_CARD;
        hud_dirty |= HUD_ITEMS;
        a->s = 1;
        open_all(T_CARDDOOR);
      } else {
        message("YOU DON'T HAVE THE ACCESS CARD");
      }
      break;
    case T_GLOVESLOT:
      snd_play(S_BRIDGEXTEND);
      if (a->s) break;
      if (hero.inventory & INV_GLOVE) {
        a->s = 1;
      } else {
        a->s = 2;
        a->c = 20;
      }
      break;
    case T_SCREEN:
      snd_play(S_MONITOR);
      message("DR. PROTON IS WATCHING YOU, DUKE.");
      break;
    case T_NOTE:
      snd_play(S_READNOTE);
      message(hints[level & 7]);
      break;
    default:                    /* keyholes */
      snd_play(S_OPENKEYDOOR);
      if (a->s) break;
      t -= T_HOLE_RED;
      if (hero.inventory & (INV_RED >> t)) {
        hero.inventory &= ~(INV_RED >> t);
        hud_dirty |= HUD_ITEMS;
        a->s = 1;
        open_all(T_DOOR_RED + t);
      } else {
        message(nokey[t]);
      }
  }
}

/* Returns whether there was anything to use: what the hero is at, or failing
 * that what is next to them */
u8 use_any(void)
{
  actor **v, *p;
  u8 n, grow;
  for (grow = 0; grow < 2; grow++)
    for (v = VIS, n = nvis; n; n--) {
      p = *v++;
      if (!p->type || !(p->flags & F_USE)) continue;
      cur = *p;
      if (a->type == T_LIFT && a->x != hero.x) continue;
      if (!touching(grow)) continue;
      using = p;
      use();
      *p = cur;
      return 1;
    }
  return 0;
}

void use_stop(void)
{
  actor *p = using;
  using = 0;
  if (p && p->type == T_LIFT) {
    cur = *p;
    p->s = (touching(1) && hero.x == a->x) ? 0 : 2;
  }
}

/* ------------------------------------------------------------- acting */

/* A bouncing mine's height, in cells */
static const u8 bounce[] = { 0, 2, 3, 4, 5, 5, 5, 5, 5, 4, 3, 2 };

/* The snake's path, in half tiles from where it was put */
static const s8 path[40][2] = {
  {16, 0}, {16, 0}, {16, 0}, {16, 0}, {16, 0}, {16, 0}, {16, 0}, {16, 0},
  {16, 0}, {16, 1}, {15, 2}, {14, 3}, {12, 4}, {10, 4}, {8, 3}, {7, 2},
  {6, 1}, {6, 0}, {7, -1}, {8, -2}, {10, -3}, {12, -3}, {14, -2}, {15, -1},
  {16, 0}, {16, 1}, {17, 2}, {18, 3}, {20, 4}, {22, 4}, {24, 3}, {25, 2},
  {26, 1}, {26, 0}, {25, -1}, {24, -2}, {22, -3}, {20, -3}, {18, -2}, {17, -1}
};

/* Is the cell dx, dy from cur's corner solid? */
static u8 near(s8 dx, s8 dy)
{
  return SOLID(a->x + dx, a->y + dy);
}

/* Drop a cell unless there's something underneath */
static u8 falls(void)
{
  if (near(0, a->h)) return 0;
  a->y++;
  return 1;
}

/* Walk half a tile the way it faces, or turn round at a wall or an edge.
 * Returns 1 when it turned. */
static u8 patrol(void)
{
  s8 dx = a->d < 0 ? -1 : a->w;
  if (!near(dx, 0) && near(dx, 2)) {
    a->x += a->d;
    return 0;
  }
  a->d = -a->d;
  return 1;
}

static void lift(void)
{
  u8 i;
  if (a->s == 1 || (!a->s && a->h > 2))
    if (!touching(1) || hero.x != a->x) a->s = 2;
  if (a->s == 1) {
    if (near(0, -6)) {
      a->s = 0;
    } else if (!hero_push(0, -1)) {
      a->s = 0;
    } else if (!hero_push(0, -1)) {
      hero_push(0, 1);
      a->s = 0;
    } else {
      a->y -= 2;
      a->h += 2;
      make_solid(a->x, a->y, 1);
    }
  } else if (a->s == 2) {
    for (i = 0; i < 2; i++) {
      if (a->h > 2) {
        make_solid(a->x, a->y, 0);
        a->y += 2;
        a->h -= 2;
      } else {
        a->s = 0;
      }
    }
  }
}

static void acme(void)
{
  u8 y;
  if (!a->c) {
    if (a->y >= hero.y || (u8)(hero.x + 1 - a->x) > 4) return;
    for (y = a->y + 2; y < hero.y; y += 2)
      if (SOLID(a->x, y) || SOLID(a->x + 2, y)) return;
    a->c = 1;
    make_solid(a->x, a->y, 0);
    snd_play(S_DANDERSIGN);
  } else if (a->c <= 10) {
    a->c++;                     /* it creaks for a moment: see draw */
  } else {
    a->flags |= F_HURT;
    if (near(0, 2)) {
      sparks();
      a->type = 0;
      here(T_STEAM);
    } else {
      a->y += 2;
    }
  }
}

static void fan(void)
{
  s8 gap, d = a->type == T_FAN_LEFT ? -1 : 1;
  if (a->s < 10) {
    if (!a->s) return;
    if (a->s == 1 || a->s == 5 || a->s == 8) a->f = (a->f + 1) & 3;
    a->s--;
    return;
  }
  a->f = (a->f + 1) & 3;
  if ((u8)(hero.y + 3 - a->y) > 6) return;
  gap = (hero.x - a->x) * d;    /* cells downwind */
  if (gap < -2 || gap >= 10) return;
  if (hero_push(d, 0)) hero_push(d, 0);
}

static void bridge_out(void)
{
  actor *p;
  a->s = 3;
  for (p = ACTORS; (u16)p < scan_end; p++) {
    if (p->type != T_BRIDGE || SOLID(p->x + p->w, p->y)) continue;
    make_solid(p->x + p->w, p->y, 1);
    p->w += 2;
    a->s = 1;
  }
}

static void loose_floor(void)
{
  u8 i;
  if (!touching(1)) {
    if (a->s == 1) a->s = 2;            /* they have been and gone */
  } else if (a->s == 2) {
    a->type = 0;
    for (i = a->w; i; i -= 2) {
      make_solid(a->x, a->y, 0);
      here(T_EXPLOSION);
      a->x += 2;
    }
  } else {
    a->s = 1;
  }
}

static void bomb(void)
{
  s8 d;
  u8 side;
  a->f ^= 1;
  if (++a->c < 12) return;
  if (a->c >= 16) {
    a->type = 0;
    return;
  }
  d = (a->c - 12) << 1;
  /* s: bit 0, stopped to the right; bit 1, to the left */
  for (side = 1; side < 3; side++) {
    if (!(a->s & side)) {
      if (!near(d, 0) && near(d, 2)) spawn(T_BOMBFIRE, a->x + d, a->y);
      else a->s |= side;
    }
    d = -d;
  }
}

static void boss(void)
{
  s8 p;
  a->f ^= 1;
  if (a->s & 0x80) {
    a->y -= 2;
    a->s++;
    if (a->s > 0x8C || a->y < 2) {
      a->type = 0;
      passed = 1;
      playing = 0;
    }
    return;
  }
  p = a->d < 0 ? -1 : 4;
  if (near(p, 0) || near(p, 2)) a->d = -a->d;
  else a->x += a->d;
  p = a->s ? 4 : -1;
  if (near(0, p) || near(2, p)) a->s ^= 1;
  else a->y += a->s ? 1 : -1;
}

static void chase(void)
{
  s8 dx = hero.x - a->x, dy = hero.y - a->y;
  s8 sx = dx < 0 ? -1 : 1, sy = dy < 0 ? -1 : 1;
  if (dx < 0) dx = -dx;
  if (dy < 0) dy = -dy;
  if (!dx && !dy) return;
  if (dx >= dy) sy = 0;
  else sx = 0;
  if (!near(sx + 1, sy + 1)) {
    a->x += sx;
    a->y += sy;
  }
}

static void hopper(void)
{
  u8 ground = near(0, 4);
  if (a->s < 2) {
    if (!ground) {
      a->y++;
      return;
    }
    a->d = hero.x < a->x ? -1 : 1;
  } else {
    if (a->s < 4) a->y -= 2;
    else if (!ground) a->y += 2;
    if (!near(a->d < 0 ? -1 : 2, 2)) a->x += a->d;
  }
  if (++a->s == 6) a->s = 0;
}

void act(void)
{
  u8 t = a->type, frames = kinds[t].frames;

  if (a->flags & (F_ITEM | F_BOX)) {
    if (++a->f >= frames) a->f = 0;
    falls();
    return;
  }

  switch (t) {
    case T_LIFT: lift(); break;
    case T_BELT_LEFT: case T_BELT_RIGHT: {
      s8 d = t == T_BELT_LEFT ? -1 : 1;
      a->f = (a->f + d) & 3;
      if ((u8)(hero.y + 4) == a->y && (u8)(hero.x + 1 - a->x) <= a->w)
        hero_push(d, 0);
      break;
    }
    case T_ROCKET:
      if (!a->s) break;
      a->y--;
      if (near(0, 0)) {
        make_solid(a->x, a->y, 0);
        a->type = 0;
        here(T_EXPLOSION);
        spawn(T_BALLOON, a->x, a->y + 2);
      }
      break;
    case T_FIRE_RIGHT: case T_FIRE_LEFT:
      /* off for 40, lighting for 20, burning for 20 */
      if (++a->c == 40) snd_play(S_TORCHON);
      if (a->c == 60) a->flags |= F_HURT;
      if (a->c == 80) {
        a->c = 0;
        a->flags &= ~F_HURT;
      }
      break;
    case T_FLYBOT:
      a->f = (a->f + 1) & 3;
      chase();
      break;
    case T_ROBOT:
      if (++a->f == 3) a->f = 0;
      if (!falls() && !a->f) patrol();
      break;
    case T_TANKBOT:
      if (a->s == 2) {
        sparks();
        a->type = 0;
        here(T_EXPLOSION);
        hero_score(2500);
        break;
      }
      a->f = (a->f + 1) & 3;
      if (!near(0, 2) && !near(2, 2)) a->y++;
      else if (a->f && patrol())        /* about 6 pixels a tick */
        spawn(a->d < 0 ? T_BADSHOT_L : T_BADSHOT_R, a->x, a->y - 1);
      if (a->s == 1 && !a->f) spawn(T_STEAM, a->x + 1, a->y - 2);
      break;
    case T_FIREWHEEL:
      if (a->s == 2) {
        sparks();
        a->type = 0;
        here(T_EXPLOSION);
        hero_score(2500);
        break;
      }
      if (++a->c == 50) {
        a->c = 0;
        a->flags ^= F_FRONT;            /* the fire, on or off */
      }
      if (falls() || !(a->c & 1)) break;
      a->f = (a->f + 1) & 3;
      patrol();                         /* 4 pixels a tick */
      if (a->s == 1 && !a->f) spawn(T_STEAM, a->x + 1, a->y - 2);
      break;
    case T_EXIT:
      if (a->s == 1) {
        if (++a->c == 4) {
          hero.hidden = 1;
          a->s = 2;
          a->c = 3;
        }
      } else if (a->s == 2) {
        if (!a->c) playing = 0;
        else a->c--;
      }
      break;
    case T_SNAKE:
      a->x = a->f + path[a->s][0];
      a->y = a->c + path[a->s][1];
      if (++a->s == 40) a->s = 0;
      break;
    case T_CRAWL_LEFT: case T_CRAWL_RIGHT:
      a->f = (a->f - a->d) & 3;
      if (++a->c & 7) break;            /* a pixel a tick */
      {
        s8 dy = a->d < 0 ? -1 : 2;
        if (near(0, dy) || !near(t == T_CRAWL_LEFT ? -1 : 2, dy)) a->d = -a->d;
        else a->y += a->d;
      }
      break;
    case T_LOOSEFLOOR: loose_floor(); break;
    case T_LASER:
      if (lasers_off) a->type = 0;
      a->f = (a->f + 1) & 3;
      break;
    case T_FAN_LEFT: case T_FAN_RIGHT: fan(); break;
    case T_CARDDOOR:
      a->f = (a->f + 1) & 3;
      if (a->s) {
        make_solid(a->x, a->y, 0);
        a->type = 0;
      }
      break;
    case T_COPTER: {
      s8 p;
      a->f ^= 1;
      a->d = hero.x < a->x ? -1 : 1;
      p = a->d < 0 ? -1 : 4;
      if (!near(p, 0) && !near(p, 2)) a->x += a->d;
      break;
    }
    case T_ACME: acme(); break;
    case T_MILL:
      if (++a->f == 5) a->f = 0;
      if (hero.health && touching(0)) {
        hero_health(-8);
        snd_play(S_PLAYERDEATH);
      }
      break;
    case T_BOUNCER:
      if (!a->c) snd_play(S_MINEBOUNCE);
      a->y = a->f - bounce[a->c];
      if (++a->c == 12) a->c = 0;
      break;
    case T_CARDSLOT:
      a->f = a->s ? 8 : (a->f + 1) & 7;
      break;
    case T_GLOVESLOT:
      if (a->s == 3) break;
      a->f = (a->f + 1) & 3;
      if (a->s == 1) bridge_out();
      if (a->s == 2) {
        a->c--;
        if (!(a->c & 3)) here(T_BADSHOT_R);
        else if (!(a->c & 1)) here(T_BADSHOT_L);
        if (!a->c) a->s = 0;
      }
      break;
    case T_HOPPER: hopper(); break;
    case T_GNOME:
      a->f ^= 1;
      patrol();
      break;
    case T_BOSS: boss(); break;
    case T_HOLE_RED: case T_HOLE_RED + 1: case T_HOLE_RED + 2: case T_HOLE_PINK:
      a->f = (a->f + 1) & 3;
      break;
    case T_DOOR_RED: case T_DOOR_RED + 1: case T_DOOR_RED + 2: case T_DOOR_PINK:
      if (!a->s) break;
      if (!a->f) make_solid(a->x, a->y, 0);
      if (++a->f == 8) a->type = 0;
      break;
    case T_MINE:
      falls();
      if (a->flags & F_TOUCH) {
        if (a->s) {
          a->type = 0;
          here(T_FLASH);
        }
        a->s = 1;
      }
      break;
    case T_EXPLOSION: case T_DUST: case T_STEAM: case T_ROBOTGONE:
    case T_FLASH: case T_BOMBFIRE:
      if (++a->f == frames) {
        a->type = 0;
        if (t == T_ROBOTGONE) here(T_EXPLOSION);
      }
      break;
    case T_BOMB: bomb(); break;
    case T_SPARK:                       /* up, over and down */
      if (!--a->c) a->type = 0;
      if (a->c & 1) a->x += a->d;
      if (a->c > 6) a->y--;
      else if (a->c < 5) a->y++;
      break;
    case T_SCORE:
      a->f ^= 1;
      if (!(--a->c & 7)) a->y--;        /* a pixel a tick */
      if (!a->c || !a->y) a->type = 0;
      break;
    case T_BADSHOT_L: case T_BADSHOT_R:
      a->x += t == T_BADSHOT_L ? -1 : 1;
      if (near(0, 0)) a->type = 0;
      break;
    case T_SODAFLY:
      a->y--;
      a->f = (a->f + 1) & 3;
      if (near(0, 0)) {
        a->type = 0;
        here(T_EXPLOSION);
      } else if (touching(0)) {
        a->type = 0;
        points(3);
      }
      break;
    /* those that do nothing, named to make the cases dense enough for zsdcc
     * to use a jump table: smaller than fifty comparisons and much quicker */
    case T_FOOTBOT: case T_CAMERA: case T_BROKENWALL: case T_STONEWINDOW:
    case T_SPIKE: case T_TELE1: case T_TELE2: case T_BRIDGE: case T_FENCE:
    case T_WINDOW_L: case T_WINDOW_R: case T_NOTE: case T_SCREEN:
    case T_SPIKES_UP: case T_SPIKES_DOWN: case T_SHOOTWALL:
      break;
    case T_BALLOON:
      if (++a->f == 9) a->f = 0;
      if (a->s) {
        a->type = 0;
        break;
      }
      if (touching(0)) {
        a->type = 0;
        snd_play(S_GETBALLON);
        points(6);
      } else if (!(++a->c & 7)) {       /* a pixel a tick */
        if (near(0, -1)) {
          a->s = 1;
          here(T_STEAM);
        } else {
          a->y--;
        }
      }
      break;
  }
}

/* cur, which hurts or can be picked up, against the hero: for actors_act in
 * core.asm. Returns whether it is gone. */
u8 actor_touch(void)
{
  if (touching(0)) {
    if (a->flags & F_ITEM) {
      pick_up();
      return 1;
    }
    a->flags |= F_TOUCH;
    hero.hurt = 1;
  } else {
    a->flags &= ~F_TOUCH;
  }
  return 0;
}

/* ------------------------------------------------------------ drawing */

u8 base_x, base_y;              /* cur's corner in the window */

/* The next sprite, so many cells down (high byte) and across from the base */
void sprite_at(u16 dyx) __z88dk_fastcall
{
  spr_x = base_x + (u8)dyx;
  spr_y = base_y + (u8)(dyx >> 8);
  r_sprite();
  spr_id++;
}

static void quad(void)
{
  sprite_at(AT(0, 0));
  sprite_at(AT(2, 0));
  sprite_at(AT(0, 2));
  sprite_at(AT(2, 2));
}

/* A static tile at the base, then a tile to the right */
static void tile_right(u16 id) __z88dk_fastcall
{
  spr_x = base_x;
  spr_y = base_y;
  spr_id = SOLIDT + id;
  /* a long thing may start well off to either side */
  if ((u8)(spr_x + 1) < 33 && (u8)(spr_y + 1) < 21) r_tile();
  base_x += 2;
}

void actor_draw(void)
{
  u8 i, f = a->f;

  spr_id = kinds[a->type].sprite;
  base_x = a->x - cam_x;
  base_y = a->y - cam_y;

  switch (a->type) {
    case T_LIFT:
      sprite_at(0);
      for (i = a->h; i > 2; i -= 2) {
        base_y += 2;
        tile_right(23);
        base_x -= 2;
      }
      return;
    case T_BELT_LEFT: case T_BELT_RIGHT:
      if ((u8)(base_y + 1) > 20) return;        /* all of it is off */
      tile_right(0x1C + f);
      for (i = a->w; i > 4; i -= 2) tile_right(0x20 + (f & 1));
      tile_right(0x22 + f);
      return;
    case T_LOOSEFLOOR:
      if ((u8)(base_y + 1) > 20) return;
      for (i = a->w; i; i -= 2) tile_right((i & 2) ? 77 : 78);
      return;
    case T_BRIDGE:
      if ((u8)(base_y + 1) > 20) return;
      for (i = a->w; i; i -= 2) tile_right(191);
      return;
    case T_ROCKET:
      sprite_at(AT(0, -6));
      sprite_at(AT(0, -4));
      spr_id--;
      sprite_at(AT(0, -2));
      sprite_at(AT(0, 0));
      sprite_at(AT(-2, 0));
      sprite_at(AT(2, 0));
      if (a->s) {
        spr_id++;
        sprite_at(AT(0, 2));
      }
      return;
    case T_FIRE_RIGHT: case T_FIRE_LEFT:
      if (a->c < 40) return;
      i = a->type == T_FIRE_RIGHT;
      f = a->c & 1;
      if (a->c < 60) {
        if (f) sprite_at(i ? 0 : 4);
        return;
      }
      spr_id += 1 + f;
      sprite_at(i ? 0 : 4);
      spr_id--;
      sprite_at(2);
      spr_id++;
      sprite_at(i ? 4 : 0);
      return;
    case T_TANKBOT:
      spr_id += (f & 2) + (a->d > 0 ? 4 : 0);
      sprite_at(0);
      sprite_at(2);
      return;
    case T_FIREWHEEL:
      if (a->flags & F_FRONT) spr_id += 16;
      base_x--;
      base_y -= 2;
      spr_id += f << 2;
      quad();
      return;
    case T_EXIT:
      f = a->c;
      /* fall through */
    case T_FOOTBOT: case T_COPTER: case T_BOSS:
      spr_id += f << 2;
      quad();
      return;
    case T_SNAKE:
      f = (a->s >> 2) & 3;
      break;
    case T_LASER:
      if (a->flags & F_TOUCH) f += 4;
      break;
    case T_FAN_LEFT: case T_FAN_RIGHT:
      spr_id += f << 1;
      sprite_at(AT(0, 0));
      sprite_at(AT(0, 2));
      return;
    case T_CAMERA:
      f = hero.x > a->x ? 2 : hero.x == a->x;
      break;
    case T_ACME:
      if (a->c <= 10 && !(a->c & 1) && a->c) return;    /* a flicker */
      /* fall through */
    case T_SCREEN:
      sprite_at(0);
      sprite_at(2);
      return;
    case T_MILL:
      spr_id += f;
      for (i = a->h; i; i -= 2) {
        sprite_at(0);
        spr_id--;
        base_y += 2;
      }
      return;
    case T_SPIKE:
      f = (a->flags & F_TOUCH) != 0;
      break;
    case T_TELE1: case T_TELE2:
      base_y -= 4;
      for (i = 0; i < 3; i++) {
        sprite_at(AT(-2, 0));
        sprite_at(AT(0, 0));
        sprite_at(AT(2, 0));
        base_y += 2;
      }
      return;
    case T_GLOVESLOT:
      if (f) spr_id++;
      sprite_at(0);
      spr_id = O(116);
      sprite_at(AT(-2, 0));
      sprite_at(AT(2, 0));
      return;
    case T_HOPPER:
      spr_id += a->s < 2 ? 0 : a->s < 4 ? 4 : 2;
      sprite_at(AT(0, 0));
      sprite_at(AT(0, 2));
      return;
    case T_GNOME:
      if (a->d > 0) f += 2;
      break;
    case T_HOLE_RED: case T_HOLE_RED + 1: case T_HOLE_RED + 2: case T_HOLE_PINK:
      if (!a->s && f < 2) spr_id = O(136);
      f = 0;
      break;
    case T_SPARK:
      f = a->s;
      break;
    case T_SCORE:
      f += a->s;
      break;
    case T_BALLOON:
      i = a->s ? 4 : 0;
      spr_id += i;
      sprite_at(AT(0, 0));
      spr_id += (f > 5 ? 2 : f > 2 ? 1 : 0) - i;
      sprite_at(AT(0, 2));
      return;
    case T_BOUNCER:
      f = 0;                    /* it is where it started */
      break;
    case T_BOMB:
      if (a->c >= 12) return;
      break;
    /* the plain ones, named so that zsdcc uses a jump table */
    case T_FLYBOT: case T_ROBOT: case T_CRAWL_LEFT: case T_CRAWL_RIGHT:
    case T_CARDDOOR: case T_BROKENWALL: case T_STONEWINDOW: case T_CARDSLOT:
    case T_FENCE: case T_WINDOW_L: case T_WINDOW_R: case T_NOTE:
    case T_DOOR_RED: case T_DOOR_RED + 1: case T_DOOR_RED + 2: case T_DOOR_PINK:
    case T_MINE: case T_SPIKES_UP: case T_SPIKES_DOWN: case T_SHOOTWALL:
    case T_EXPLOSION: case T_DUST: case T_STEAM: case T_ROBOTGONE:
    case T_FLASH: case T_BOMBFIRE: case T_BADSHOT_L: case T_BADSHOT_R:
    case T_SODAFLY:
      break;
  }
  spr_id += f;
  sprite_at(0);
}

