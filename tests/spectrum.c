/* Copyright (C) 2026 Neil Rackett
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Enough of a ZX Spectrum 128K to test on, as a library for spectrum.py:
 * the Z80, paging, the 50Hz interrupt, keys, a Kempston joystick, contended
 * memory (roughly: an average delay, not the exact pattern), the AY's
 * registers, and the ROM's tape loader done at a stroke. */
#include <stdint.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;

#define FRAME 70908

u8 ram[8][0x4000], rom[2][0x4000], keys[8], kempston, ay[16];
u8 port7ffd, border, is48;
static u8 aysel;
u8 *tape; u32 tapelen, tapepos;
u32 t;                          /* T-states into this frame */
u32 frames_run, halted_t;       /* and how many were spent in HALT */
u16 pc, sp, ix, iy, watch;
u32 watch_hits;
static u8 a, f, b, c, d, e, h, l, i_, r_, iff, im, halted;
static u8 a2, f2, b2, c2, d2, e2, h2, l2;
static u16 *idx;                /* ix or iy when prefixed */
static u8 par[256];
u32 profile[65536];             /* T-states by address */

#define SF 0x80
#define ZF 0x40
#define HF 0x10
#define PF 0x04
#define NF 0x02
#define CF 0x01
#define HL ((u16)(h << 8 | l))
#define DE ((u16)(d << 8 | e))
#define BC ((u16)(b << 8 | c))
#define SETHL(v) do { u16 v_ = (v); h = v_ >> 8; l = v_; } while (0)
#define SETDE(v) do { u16 v_ = (v); d = v_ >> 8; e = v_; } while (0)
#define SETBC(v) do { u16 v_ = (v); b = v_ >> 8; c = v_; } while (0)

static int bankof(u16 at)
{
  return at < 0x4000 ? -1 : at < 0x8000 ? 5 : at < 0xC000 ? 2
    : is48 ? 0 : port7ffd & 7;
}
static void contend(int bank)
{
  /* while the picture is drawn, about 2.6 T in the 128 of each line's 228 */
  if (bank > 0 && (bank & 1) && t > 14361 && t < 14361 + 192 * 228
      && (t - 14361) % 228 < 128) t += 2 + (t & 1);
}
u8 rd(u16 at)
{
  int k = bankof(at);
  contend(k);
  return k < 0 ? rom[is48 ? 1 : port7ffd >> 4 & 1][at] : ram[k][at & 0x3FFF];
}
void wr(u16 at, u8 v)
{
  int k = bankof(at);
  contend(k);
  if (k >= 0) ram[k][at & 0x3FFF] = v;
}
static u8 in(u16 p)
{
  if (!(p & 1)) {
    u8 v = 0xBF;
    for (int i = 0; i < 8; i++) if (!(p >> (8 + i) & 1)) v &= ~keys[i];
    return v;
  }
  if ((p & 0xFF) == 0x1F) return kempston;
  return 0xFF;
}
static void out(u16 p, u8 v)
{
  if (!(p & 1)) border = v & 7;
  if (!is48 && !(p & 0x8002) && !(port7ffd & 0x20)) port7ffd = v;
  if ((p & 0xC002) == 0xC000) aysel = v & 15;
  if ((p & 0xC002) == 0x8000) ay[aysel] = v;
}
static u16 rd16(u16 at) { u8 lo = rd(at); return lo | rd(at + 1) << 8; }
static void wr16(u16 at, u16 v) { wr(at, v); wr(at + 1, v >> 8); }
static u8 fetch(void) { return rd(pc++); }
static u16 fetch16(void) { u16 v = rd16(pc); pc += 2; return v; }
static void push(u16 v) { sp -= 2; wr16(sp, v); }
static u16 pop(void) { u16 v = rd16(sp); sp += 2; return v; }
static u8 szp(u8 v) { return (v & SF) | (v ? 0 : ZF) | par[v]; }

static void alu(int op, u8 v)
{
  int x, cy = f & CF;
  switch (op) {
    case 0: cy = 0; /* fall through */
    case 1:
      x = a + v + cy;
      f = (x & SF) | ((u8)x ? 0 : ZF) | ((a ^ v ^ x) & HF)
        | ((~(a ^ v) & (a ^ x) & 0x80) >> 5) | (x >> 8 & 1);
      a = x;
      break;
    case 2: case 7: cy = 0; /* fall through */
    case 3:
      x = a - v - cy;
      f = (x & SF) | ((u8)x ? 0 : ZF) | ((a ^ v ^ x) & HF)
        | (((a ^ v) & (a ^ x) & 0x80) >> 5) | NF | (x >> 8 & 1);
      if (op != 7) a = x;
      break;
    case 4: a &= v; f = szp(a) | HF; break;
    case 5: a ^= v; f = szp(a); break;
    case 6: a |= v; f = szp(a); break;
  }
}
static u8 inc8(u8 v)
{
  v++;
  f = (f & CF) | (v & SF) | (v ? 0 : ZF) | (v & 15 ? 0 : HF) | (v == 0x80 ? PF : 0);
  return v;
}
static u8 dec8(u8 v)
{
  v--;
  f = (f & CF) | NF | (v & SF) | (v ? 0 : ZF) | ((v & 15) == 15 ? HF : 0)
    | (v == 0x7F ? PF : 0);
  return v;
}
static u8 rot(int op, u8 v)
{
  int cy;
  switch (op) {
    case 0: cy = v >> 7; v = v << 1 | cy; break;
    case 1: cy = v & 1; v = v >> 1 | cy << 7; break;
    case 2: cy = v >> 7; v = v << 1 | (f & CF); break;
    case 3: cy = v & 1; v = v >> 1 | (f & CF) << 7; break;
    case 4: cy = v >> 7; v <<= 1; break;
    case 5: cy = v & 1; v = (int8_t)v >> 1; break;
    case 6: cy = v >> 7; v = v << 1 | 1; break;
    default: cy = v & 1; v >>= 1; break;
  }
  f = szp(v) | cy;
  return v;
}
/* registers by number; (HL) is not among them */
static u8 get(int n, u16 *x)
{
  switch (n) {
    case 0: return b; case 1: return c; case 2: return d; case 3: return e;
    case 4: return x ? *x >> 8 : h; case 5: return x ? *x : l;
  }
  return a;
}
static void put(int n, u8 v, u16 *x)
{
  switch (n) {
    case 0: b = v; break; case 1: c = v; break;
    case 2: d = v; break; case 3: e = v; break;
    case 4: if (x) *x = (*x & 0xFF) | v << 8; else h = v; break;
    case 5: if (x) *x = (*x & 0xFF00) | v; else l = v; break;
    default: a = v;
  }
}
static u16 where(void)          /* (HL) or (IX+d) */
{
  if (!idx) return HL;
  t += 8;
  return *idx + (int8_t)fetch();
}
static int cond(int n)
{
  static const u8 bit[4] = { ZF, CF, PF, SF };
  return !(f & bit[n >> 1]) == !(n & 1);
}
static u16 add16(u16 x, u16 y)
{
  u32 v = x + y;
  f = (f & (SF | ZF | PF)) | (v >> 16) | ((x ^ y ^ v) >> 8 & HF);
  return v;
}

static void cb(void)
{
  u16 at = 0;
  u8 op, v;
  int x, y, z;
  if (idx) at = *idx + (int8_t)fetch();
  op = fetch();
  x = op >> 6, y = op >> 3 & 7, z = op & 7;
  if (idx || z == 6) {
    if (!idx) at = HL;
    t += idx ? 19 : x == 1 ? 8 : 11;
    v = rd(at);
  } else {
    t += 4;
    v = get(z, 0);
  }
  if (x == 1) {
    v &= 1 << y;
    f = (f & CF) | HF | (v & SF) | (v ? 0 : ZF | PF);
    return;
  }
  if (x == 0) v = rot(y, v);
  else if (x == 2) v &= ~(1 << y);
  else v |= 1 << y;
  if (idx || z == 6) wr(at, v);
  if (z != 6) put(z, v, 0);
}

static void ed(void)
{
  u8 op = fetch(), v;
  int y = op >> 3 & 7, z = op & 7;
  u16 w;
  t += 4;
  if (op >= 0xA0 && op < 0xC0 && z < 4 && y >= 4) {
    int dir = y & 1 ? -1 : 1;
    t += 8;
    switch (z) {
      case 0:
        wr(DE, rd(HL));
        SETHL(HL + dir); SETDE(DE + dir); SETBC(BC - 1);
        f = (f & (SF | ZF | CF)) | (BC ? PF : 0);
        break;
      case 1:
        v = rd(HL);
        w = a - v;
        f = (f & CF) | NF | (w & SF) | ((u8)w ? 0 : ZF) | ((a ^ v ^ w) & HF);
        SETHL(HL + dir); SETBC(BC - 1);
        if (BC) f |= PF;
        break;
      case 2: wr(HL, in(BC)); SETHL(HL + dir); b = dec8(b); break;
      case 3: v = rd(HL); b = dec8(b); out(BC, v); SETHL(HL + dir); break;
    }
    if (y >= 6 && (z == 0 ? BC != 0 : z == 1 ? BC && !(f & ZF) : b != 0)) {
      pc -= 2;
      t += 5;
    }
    return;
  }
  if (op < 0x40 || op >= 0x80) return;
  switch (z) {
    case 0: t += 4; v = in(BC); if (y != 6) put(y, v, 0); f = (f & CF) | szp(v); break;
    case 1: t += 4; out(BC, y == 6 ? 0 : get(y, 0)); break;
    case 2: {
      u16 q = (y >> 1) == 0 ? BC : (y >> 1) == 1 ? DE : (y >> 1) == 2 ? HL : sp;
      int32_t x = y & 1 ? HL + q + (f & CF) : HL - q - (f & CF);
      t += 7;
      f = (x >> 8 & SF) | ((u16)x ? 0 : ZF) | ((HL ^ q ^ x) >> 8 & HF)
        | (x >> 16 & 1) | (y & 1 ? 0 : NF)
        | ((y & 1 ? ~(HL ^ q) & (HL ^ x) : (HL ^ q) & (HL ^ x)) >> 13 & PF);
      SETHL(x);
      break;
    }
    case 3:
      t += 12;
      w = fetch16();
      if (y & 1) {
        u16 q = rd16(w);
        switch (y >> 1) {
          case 0: SETBC(q); break; case 1: SETDE(q); break;
          case 2: SETHL(q); break; default: sp = q;
        }
      } else {
        wr16(w, (y >> 1) == 0 ? BC : (y >> 1) == 1 ? DE : (y >> 1) == 2 ? HL : sp);
      }
      break;
    case 4: v = a; a = 0; alu(2, v); break;
    case 5: t += 6; pc = pop(); iff = 1; break;
    case 6: im = y & 3 ? (y & 3) - 1 : 0; break;
    case 7:
      t += 1;
      switch (y) {
        case 0: i_ = a; break;
        case 1: r_ = a; break;
        case 2: a = i_; f = (f & CF) | (a & SF) | (a ? 0 : ZF) | (iff ? PF : 0); break;
        case 3: a = r_; f = (f & CF) | (a & SF) | (a ? 0 : ZF) | (iff ? PF : 0); break;
        case 4: v = rd(HL); wr(HL, v >> 4 | a << 4); a = (a & 0xF0) | (v & 15);
          t += 9; f = (f & CF) | szp(a); break;
        case 5: v = rd(HL); wr(HL, v << 4 | (a & 15)); a = (a & 0xF0) | v >> 4;
          t += 9; f = (f & CF) | szp(a); break;
      }
  }
}

/* LD-BYTES: A flag, DE length, IX address, carry to load */
static void load(void)
{
  u32 len, k;
  u8 *p, check = 0;
  u16 n = DE;
  f &= ~CF;
  if (tapepos + 2 <= tapelen) {
    len = tape[tapepos] | tape[tapepos + 1] << 8;
    p = tape + tapepos + 2;
    tapepos += 2 + len;
    t += 1000;
    if (p[0] == a) {
      for (k = 0; k < len; k++) check ^= p[k];
      for (k = 0; k < n && k + 2 < len; k++) wr(ix + k, p[1 + k]);
      ix += k;
      SETDE(n - k);
      if (k == n && len == (u32)n + 2 && !check) f |= CF;
    }
  }
  iff = 1;
  pc = pop();
}

static void step(void)
{
  u8 op, v;
  int x, y, z;
  u16 w, *pre = 0;
  if (pc == 0x0556 && (is48 || port7ffd & 16) && tape) { load(); return; }
  if (pc == watch) watch_hits++;
  idx = 0;
  op = fetch();
  while (op == 0xDD || op == 0xFD) {
    idx = op == 0xDD ? &ix : &iy;
    t += 4;
    op = fetch();
  }
  pre = idx;
  t += 4;
  r_ = (r_ & 0x80) | ((r_ + 1) & 0x7F);
  if (op == 0xCB) { cb(); return; }
  if (op == 0xED) { idx = 0; ed(); return; }
  x = op >> 6, y = op >> 3 & 7, z = op & 7;
#define XHL (pre ? *pre : HL)
#define SETXHL(v) do { u16 w_ = (v); if (pre) *pre = w_; else SETHL(w_); } while (0)
  switch (x) {
    case 1:
      if (op == 0x76) { halted = 1; return; }
      if (y == 6) { w = where(); t += 3; wr(w, get(z, 0)); }
      else if (z == 6) { w = where(); t += 3; put(y, rd(w), 0); }
      else put(y, get(z, pre), pre);
      return;
    case 2:
      if (z == 6) { w = where(); t += 3; alu(y, rd(w)); }
      else alu(y, get(z, pre));
      return;
    case 0:
      switch (z) {
        case 0:
          if (y == 0) return;
          if (y == 1) { v = a; a = a2; a2 = v; v = f; f = f2; f2 = v; return; }
          {
            int8_t off = fetch();
            t += 3;
            if (y == 2) { t += 1; if (!--b) return; }
            else if (y > 3 && !cond(y - 4)) return;
            t += 5;
            pc += off;
          }
          return;
        case 1:
          if (y & 1) {
            t += 7;
            SETXHL(add16(XHL, (y >> 1) == 0 ? BC : (y >> 1) == 1 ? DE
                         : (y >> 1) == 2 ? XHL : sp));
          } else {
            t += 6;
            w = fetch16();
            switch (y >> 1) {
              case 0: SETBC(w); break; case 1: SETDE(w); break;
              case 2: SETXHL(w); break; default: sp = w;
            }
          }
          return;
        case 2:
          switch (y) {
            case 0: t += 3; wr(BC, a); return;
            case 1: t += 3; a = rd(BC); return;
            case 2: t += 3; wr(DE, a); return;
            case 3: t += 3; a = rd(DE); return;
            case 4: t += 12; wr16(fetch16(), XHL); return;
            case 5: t += 12; w = rd16(fetch16()); SETXHL(w); return;
            case 6: t += 9; wr(fetch16(), a); return;
            default: t += 9; a = rd(fetch16()); return;
          }
        case 3:
          t += 2;
          {
            int k = y & 1 ? -1 : 1;
            switch (y >> 1) {
              case 0: SETBC(BC + k); return; case 1: SETDE(DE + k); return;
              case 2: SETXHL(XHL + k); return; default: sp += k; return;
            }
          }
        case 4: case 5:
          if (y == 6) {
            w = where(); t += 7;
            v = rd(w);
            wr(w, z == 4 ? inc8(v) : dec8(v));
          } else {
            v = get(y, pre);
            put(y, z == 4 ? inc8(v) : dec8(v), pre);
          }
          return;
        case 6:
          t += 3;
          if (y == 6) { w = where(); if (pre) t -= 3; t += 3; wr(w, fetch()); }
          else put(y, fetch(), pre);
          return;
        default:
          switch (y) {
            case 0: f = (f & (SF | ZF | PF)) | a >> 7; a = a << 1 | a >> 7; return;
            case 1: f = (f & (SF | ZF | PF)) | (a & 1); a = a >> 1 | a << 7; return;
            case 2: v = a >> 7; a = a << 1 | (f & CF); f = (f & (SF | ZF | PF)) | v; return;
            case 3: v = a & 1; a = a >> 1 | (f & CF) << 7; f = (f & (SF | ZF | PF)) | v; return;
            case 4: {
              u8 k = 0, cy = f & CF;
              if ((f & HF) || (a & 15) > 9) k = 6;
              if (cy || a > 0x99) { k |= 0x60; cy = CF; }
              v = a;
              a = f & NF ? a - k : a + k;
              f = szp(a) | (f & NF) | cy | ((a ^ v) & HF);
              return;
            }
            case 5: a = ~a; f |= HF | NF; return;
            case 6: f = (f & (SF | ZF | PF)) | CF; return;
            default: f = (f & (SF | ZF | PF)) | (f & CF ? HF : CF); return;
          }
      }
    default:
      switch (z) {
        case 0: t += 1; if (cond(y)) { t += 6; pc = pop(); } return;
        case 1:
          if (!(y & 1)) {
            t += 6;
            w = pop();
            switch (y >> 1) {
              case 0: SETBC(w); return; case 1: SETDE(w); return;
              case 2: SETXHL(w); return; default: a = w >> 8; f = w; return;
            }
          }
          switch (y >> 1) {
            case 0: t += 6; pc = pop(); return;
            case 1:
#define SWAP(p, q) v = p; p = q; q = v
              SWAP(b, b2); SWAP(c, c2); SWAP(d, d2);
              SWAP(e, e2); SWAP(h, h2); SWAP(l, l2);
              return;
            case 2: pc = XHL; return;
            default: t += 2; sp = XHL; return;
          }
        case 2: t += 6; w = fetch16(); if (cond(y)) pc = w; return;
        case 3:
          switch (y) {
            case 0: t += 6; pc = fetch16(); return;
            case 2: t += 7; out(a << 8 | fetch(), a); return;
            case 3: t += 7; a = in(a << 8 | fetch()); return;
            case 4: t += 15; w = rd16(sp); wr16(sp, XHL); SETXHL(w); return;
            case 5: v = d; d = h; h = v; v = e; e = l; l = v; return;
            case 6: iff = 0; return;
            default: iff = 1; return;
          }
        case 4: t += 6; w = fetch16(); if (cond(y)) { t += 7; push(pc); pc = w; } return;
        case 5:
          if (!(y & 1)) {
            t += 7;
            push((y >> 1) == 0 ? BC : (y >> 1) == 1 ? DE
                 : (y >> 1) == 2 ? XHL : a << 8 | f);
            return;
          }
          t += 13; w = fetch16(); push(pc); pc = w;
          return;
        case 6: t += 3; alu(y, fetch()); return;
        default: t += 7; push(pc); pc = y << 3; return;
      }
  }
}

void reset(void)
{
  pc = sp = 0; t = 0; iff = im = halted = 0; port7ffd = 0; tape = 0;
  frames_run = halted_t = 0; watch = 0xFFFF; watch_hits = 0;
  memset(ram, 0, sizeof ram); memset(keys, 0, sizeof keys);
  kempston = 0xFF;
  memset(profile, 0, sizeof profile);
  for (int n = 0; n < 256; n++) {
    int k = n ^ n >> 4; k ^= k >> 2; k ^= k >> 1;
    par[n] = k & 1 ? 0 : PF;
  }
}
void state(u16 pc_, u16 sp_, u16 iy_, u8 i, int im_, int iff_)
{
  pc = pc_; sp = sp_; iy = iy_; i_ = i; im = im_; iff = iff_;
}
/* On to the end of so many frames */
void run(int n)
{
  while (n--) {
    int asked = 1;
    while (t < FRAME) {
      if (asked && iff && t < 60) {
        asked = 0;
        halted = 0;
        iff = 0;
        push(pc);
        if (im == 2) { pc = rd16(i_ << 8 | 0xFF); t += 19; }
        else { pc = 0x38; t += 13; }
      }
      if (halted) { t += 4; halted_t += 4; continue; }
      {
        u16 at = pc;
        u32 was = t;
        step();
        profile[at] += t - was;
      }
    }
    t -= FRAME;
    frames_run++;
  }
}
void insert(u8 *data, u32 len) { tape = data; tapelen = len; tapepos = 0; }
