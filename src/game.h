/* Copyright (C) 2026 Neil Rackett
 * SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef GAME_H
#define GAME_H

#include <stdint.h>

typedef uint8_t u8;
typedef int8_t s8;
typedef uint16_t u16;
typedef uint32_t u32;

/* ---- core.asm ---- */
extern void page_in(u8 bank) __z88dk_fastcall;
extern void lz_open(void);
extern u8 lz_byte(void);
extern void lz_unpack(u16 end) __z88dk_fastcall;
extern void im2_start(void);
extern void wait_frame(void);
extern void r_build(void);
extern void r_show(void);
extern void r_forget(void);
extern void r_sprite(void);
extern void r_tile(void);
extern u8 a_scan(void);
extern void solid_all(u8 first) __z88dk_fastcall;
extern u16 s_next(void);
extern u16 s_ptr, actors_at;
extern u8 s_left;
extern u8 solid(u16 yx) __z88dk_fastcall;
extern void solid_set(void);
extern u8 keys_read(void);
extern u8 joy_read(void);
extern void snd_play(u8 effect) __z88dk_fastcall;
extern volatile u8 frames;
extern u8 bank, snd_bank, lz_bank, spr_x, spr_y;
extern u8 set_x, set_y, set_v;
extern u8 cam_x, cam_y;
extern u16 spr_id, scan_end, lz_ptr, snd_table;

#define K_RIGHT 1
#define K_LEFT  2
#define K_UP    8               /* 4 is the joystick's down, not used */
#define K_FIRE  16
#define K_START 32              /* or go on; nothing in a level */
#define K_QUIT  64
#define K_HELP  128

/* ---- data the converter lays out ---- */
#define HEADER    0xF600        /* in bank 1 */
#define SPRTAB    0x5B00
#define NSPRITES  516
#define XLAT_LO   ((u8 *)0x6600)
#define XLAT_HI   ((u8 *)0x6700)
#define SHOWN     ((u8 *)0x6D00)
#define VIS       ((actor **)0x7200)
#define MAP       ((u8 *)0xC000)
/* after the map: its solidity, the sleepers, then the actors */
#define SOLIDMAP  (0xC000 + 11520)
#define SLEEPERS  ((sleeper *)(SOLIDMAP + 1440))
#define ACTORS    ((actor *)actors_at)
#define ACTORSEND 0xFFF0        /* one more would not fit after this */
#define DIR_TITLE 13
#define DIR_SOUND 14
#define DIR_PROTON 15
#define DIR_DUKE 16
#define DIR_END 17

/* ---- actors: ten bytes, in the level's bank ----
 * Positions and sizes are in cells, half a tile. */
typedef struct {
  u8 type, flags;
  u8 x, y, w, h;
  u8 f;                         /* animation frame */
  u8 s;                         /* state */
  u8 c;                         /* counter, or lives */
  s8 d;                         /* direction */
} actor;

/* Most of a level's objects do nothing until the hero is near. Until then
 * they are only this, and go back to it when room runs short. */
typedef struct {
  u8 type, x, y;
} sleeper;

#define F_HURT   0x01           /* hurts the hero on touch */
#define F_SHOT   0x02           /* a shot does something to it */
#define F_USE    0x04           /* up does something to it */
#define F_FRONT  0x08           /* drawn over the hero */
#define F_ITEM   0x10           /* picked up; falls until it lands */
#define F_BOX    0x20           /* breaks open; falls until it lands */
#define F_ALWAYS 0x40           /* acts off the screen too */
#define F_TOUCH  0x80           /* touching the hero now */

/* Types the levels hold are the level's object number and one. The rest are
 * made during play. */
enum {
  T_BOX_EMPTY = 0x01, T_LIFT = 0x02, T_BELT_LEFT = 0x04, T_BELT_RIGHT = 0x06,
  T_BOX_BOOTS = 0x07, T_ROCKET = 0x08, T_BOX_CLAMPS = 0x09,
  T_FIRE_RIGHT = 0x0A, T_FIRE_LEFT = 0x0B, T_FLYBOT = 0x0C, T_FOOTBOT = 0x0D,
  T_TANKBOT = 0x0E, T_FIREWHEEL = 0x0F, T_BOX_GUN = 0x10, T_ROBOT = 0x11,
  T_EXIT = 0x12, T_BOX_BOMB = 0x13, T_SNAKE = 0x14, T_BOX_SODA = 0x16,
  T_CRAWL_LEFT = 0x17, T_CRAWL_RIGHT = 0x18, T_BOX_CHICKEN = 0x19,
  T_LOOSEFLOOR = 0x1A, T_LASER = 0x1B, T_FAN_LEFT = 0x1C, T_FAN_RIGHT = 0x1D,
  T_BOX_BALL = 0x1E, T_BOX_JOY = 0x1F, T_BOX_DISK = 0x20, T_BOX_GLOVE = 0x21,
  T_CARDDOOR = 0x22, T_COPTER = 0x23, T_BOX_BALLOON = 0x24, T_CAMERA = 0x25,
  T_BROKENWALL = 0x26, T_STONEWINDOW = 0x29, T_BOX_LIFE = 0x2A, T_ACME = 0x2B,
  T_MILL = 0x2C, T_SPIKE = 0x2D, T_BOX_FLAG = 0x2E, T_BOX_RADIO = 0x2F,
  T_TELE1 = 0x30, T_TELE2 = 0x31, T_BOUNCER = 0x32, T_BOX_CARD = 0x34,
  T_CARDSLOT = 0x35, T_GLOVESLOT = 0x36, T_BRIDGE = 0x37, T_BOX_L1 = 0x38,
  T_BOX_L4 = 0x3B, T_HOPPER = 0x3C, T_GNOME = 0x3D, T_FENCE = 0x3E,
  T_WINDOW_L = 0x3F, T_WINDOW_R = 0x40, T_NOTE = 0x41, T_SCREEN = 0x42,
  T_BOSS = 0x44, T_KEY_RED = 0x45, T_KEY_PINK = 0x48, T_HOLE_RED = 0x49,
  T_HOLE_PINK = 0x4C, T_DOOR_RED = 0x4D, T_DOOR_PINK = 0x50, T_BALL = 0x51,
  T_CHICKEN = 0x52, T_SODA = 0x53, T_DISK = 0x54, T_JOY = 0x55, T_FLAG = 0x56,
  T_RADIO = 0x57, T_MINE = 0x58, T_SPIKES_UP = 0x59, T_SPIKES_DOWN = 0x5A,

  T_EXPLOSION, T_DUST, T_STEAM, T_ROBOTGONE, T_FLASH, T_BOMBFIRE,
  T_BOMB, T_SPARK, T_SCORE, T_BADSHOT_L, T_BADSHOT_R, T_SODAFLY, T_BALLOON,
  T_CHICKEN2, T_BOOTS, T_CLAMPS, T_GUN, T_GLOVE, T_LIFE, T_CARD,
  T_LETTER1, T_LETTER2, T_LETTER3, T_LETTER4,
  T_COUNT
};

/* ---- tiles and sprites, by FreeNukum's numbering less its 384 statics ---- */
#define A(n) (n)
#define O(n) (288 + (n))
#define HERO 438
#define NUMB 502
#define SOLIDT 192

/* ---- sounds ---- */
enum {
  S_PLAYERDEATH, S_GETFOODITEM, S_COKECANHIT, S_GETBALLON, S_GETPOWERUP,
  S_BRIDGEXTEND, S_PLAYERGUN, S_TELEPORT, S_PLAYERQUIT, S_GETKEY,
  S_BOXEXPLODE, S_ENEMYSHOT, S_SPECIALITEM, S_PLAYERJUMP, S_PLAYERLAND,
  S_PLAYERHIT, S_GETBONUSOBJ, S_HITREACTOR, S_SMALLDEATH, S_LEVELDONE,
  S_ELEVATOR, S_FORCEFIELD, S_WALKING, S_HIGHSCORE, S_CHEATMODE, S_STARTGAME,
  S_CLINGHOOKS, S_READNOTE, S_MONITOR, S_ROCKET, S_OPENKEYDOOR, S_DANDERSIGN,
  S_BOMBEXPLODE, S_MINEBOUNCE, S_RABBITGONE, S_REACTORSND, S_GETDUKESND,
  S_HITHEAD, S_DOORSND, S_BADGUYGOUP, S_BADGUYISDED, S_HITABREAKER,
  S_TORCHON, S_THEND
};

/* ---- the hero ---- */
#define INV_RED   0x80
#define INV_GREEN 0x40
#define INV_BLUE  0x20
#define INV_PINK  0x10
#define INV_BOOT  0x08
#define INV_GLOVE 0x04
#define INV_CLAMP 0x02
#define INV_CARD  0x01

typedef struct {
  u8 x, y;                      /* cells; 2 wide, 4 high */
  s8 dir;
  u8 walking, flying, shooting, turned, moved, hidden;
  u8 counter, vspeed;           /* of a jump or a fall */
  u8 frame, tile;
  u8 immune, hurt, letter;      /* hero_enter clears from walking to here */
  u8 health, firepower, inventory;
  u32 score;
} hero_t;

extern hero_t hero;
extern u8 wall_tile;            /* the wall that breaks when shot, or 255 */
extern u16 nsleep;
extern u8 level, passed, playing, lasers_off, kempston;

/* what the HUD has to draw again */
#define HUD_SCORE  1
#define HUD_HEALTH 2
#define HUD_FIRE   4
#define HUD_ITEMS  8
#define HUD_ALL    15
extern u8 hud_dirty;

/* hero.c */
void hero_enter(u8 x, u8 y);
void hero_act(void);
void hero_animate(void);
void hero_draw(void);
void hero_jump(void);
u8 hero_push(s8 dx, s8 dy);     /* one cell; whether there was room */
void hero_health(s8 by) __z88dk_fastcall;
void hero_score(u16 points) __z88dk_fastcall;
void shots_clear(void);
void shots_act(void);
void shots_draw(void);
void shot_fire(void);

/* actors.c */
extern u8 nvis;
extern actor cur;
extern u16 stay;                /* where those that may doze off begin */
actor *spawn(u8 type, u8 x, u8 y);
void spawn_from_level(u8 type, u8 x, u8 y, u8 param);
void wake(void);
void actors_act(void);
void actors_draw(u8 front) __z88dk_fastcall;
void act(void);
void actor_draw(void);
u8 actor_touch(void);
u8 actor_shot(void);            /* on cur */
void use_stop(void);
u8 use_any(void);
void sprite_at(u16 dyx) __z88dk_fastcall;
#define AT(dx, dy) ((u16)(u8)(dy) << 8 | (u8)(dx))    /* for sprite_at */
void quad(void);
extern u8 base_x, base_y;
u8 rnd(void);

void make_solid(u8 x, u8 y, u8 on);
#define TILE_AT(x, y) MAP[((u16)((y) >> 1) << 7) | ((x) >> 1)]
#define SOLID(x, y) solid(((u16)(u8)(y) << 8) | (u8)(x))

/* screen.c */
void text(u8 col, u8 row, u8 attr, const char *s);
void clear_rows(u8 row, u8 n, u8 attr);
void message(const char *s);
void hud(void);
void hud_frame(void);
u8 controls(void);
void help(void);
void title(void);
void story(u8 entry, u8 col, u8 row, const char *s);
void directory(u8 entry);

#endif
