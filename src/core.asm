; Copyright (C) 2026 Neil Rackett
; SPDX-License-Identifier: GPL-3.0-or-later
;
; The parts that have to be quick or have to be exact: paging, the bank
; loader, the unpacker, the renderer, the interrupt and the keyboard.
;
; Memory, below the bank window at $C000:
;
;   $5B00  SPRTAB  sprite number to address, 516 words
;   $6000  DYN     160 cells of 8 bytes, composed afresh each frame
;   $6500  DYNATT  their attributes; both are found from a cell's address
;   $6600  XLAT    map byte to static tile address: low bytes, then high
;   $6800  NEXT    the frame wanted: 32x20 cell addresses
;   $6D00  SHOWN   the frame on the screen
;   $7200  VIS     the actors near enough to matter this tick, 127 pointers
;   $7300  the program
;   $BDBD  interrupt vector, its table at $BE00
;
; NEXT is written downwards and read upwards through SP. An interrupt pushes
; below SP, which in both directions is a part of NEXT not wanted any more,
; so interrupts stay on. At the very bottom it reaches the top of XLAT, whose
; last 32 entries are therefore never used (convert.py: MAX_LOCAL).

        SECTION code_user

        PUBLIC  _page_in, _lz_open, _lz_byte, _lz_unpack, _im2_start
        PUBLIC  _r_build, _r_show, _r_sprite, _r_tile, _a_scan, _r_forget
        PUBLIC  _solid_all, _s_next, _s_ptr, _s_left, _actors_at
        PUBLIC  _actors_act, _actors_draw
        EXTERN  _act, _actor_draw, _actor_touch, _cur, _nvis, _hero
        PUBLIC  _solid, _keys_read, _joy_read, _wait_frame, _solid_set
        PUBLIC  _bank, _frames, _cam_x, _cam_y, _spr_x, _spr_y, _spr_id
        PUBLIC  _snd_bank, _snd_table, _snd_play, _scan_end
        PUBLIC  _lz_bank, _lz_ptr, _set_x, _set_y, _set_v, pageout

        defc SPRTAB = $5B00
        defc DYN    = $6000
        defc DYNATT = $6500
        defc XLAT   = $6600
        defc NEXT   = $6800
        defc SHOWN  = $6D00
        defc VIS    = $7200
        defc DYNMAX = 160
        defc SOLIDMAP = $C000 + 11520

; ------------------------------------------------------------------- paging

; void page_in(uint8_t bank) __z88dk_fastcall
_page_in:
        ld      a,l
page:                                   ; A = bank; keeps DE, HL
        ld      (_bank),a               ; before the port, for the interrupt
pageout:
        or      $10
        ld      bc,$7FFD
        out     (c),a
        ret

; ----------------------------------------------------------------- unpacker
; The packed levels and the bank they unpack into share an address, so the
; packed side comes through a buffer, borrowed from NEXT.

        defc BUF    = NEXT
        defc BUFLEN = 1024

; void lz_open(void): from lz_bank, lz_ptr
_lz_open:
        ld      hl,BUF+BUFLEN
        ld      (bufpos),hl
        ret

; uint8_t lz_byte(void): the next byte, as it is
_lz_byte:
        call    getb
        ld      l,a
        ret

getb:                                   ; A = next byte; keeps BC, DE, HL
        push    hl
        ld      hl,(bufpos)
        ld      a,h
        cp      (BUF+BUFLEN)/256
        call    z,refill
        ld      a,(hl)
        inc     hl
        ld      (bufpos),hl
        pop     hl
        ret

refill:
        push    bc
        push    de
        ld      a,(_bank)
        push    af
        ld      a,(_lz_bank)
        call    page
        ld      hl,(_lz_ptr)
        ld      de,BUF
        ld      bc,BUFLEN
        ld      a,h                     ; the last read may run past $FFFF
        cp      $FC
        jr      c,rf_all
        xor     a
        sub     l
        ld      c,a
        ld      a,0
        sbc     a,h
        ld      b,a
        or      c
        jr      z,rf_none
rf_all: ldir
rf_none:
        ld      (_lz_ptr),hl
        pop     af
        call    page
        pop     de
        pop     bc
        ld      hl,BUF
        ret

; void lz_unpack(uint16_t end) __z88dk_fastcall: into $C000 of the bank that
; is paged in, or into $4000 when end is below $C000. See pack() in
; convert.py for the format.
_lz_unpack:
        ld      (lzend),hl
        ld      a,$80
        ld      (lzbits),a
        ld      hl,1
        ld      (lzoff),hl
        ld      a,(lzend+1)
        and     $C0
        ld      d,a
        ld      e,0
lz_lits:
        call    gamma
lz_lit: call    getb
        ld      (de),a
        inc     de
        dec     bc
        ld      a,b
        or      c
        jr      nz,lz_lit
        call    lz_more
        ret     nc
        call    getbit
        jr      c,lz_new
        call    gamma                   ; again, from the same offset
        jr      lz_copy
lz_new: call    gamma
        dec     bc
        ld      h,c
        call    getb
        ld      l,a
        inc     hl
        ld      (lzoff),hl
        call    gamma
        inc     bc
lz_copy:
        ld      hl,(lzoff)
        ld      a,e
        sub     l
        ld      l,a
        ld      a,d
        sbc     a,h
        ld      h,a
        ldir
        call    lz_more
        ret     nc
        call    getbit
        jr      c,lz_new
        jr      lz_lits

lz_more:                                ; carry while DE is short of the end
        ld      hl,(lzend)
        dec     hl
        ld      a,l
        sub     e
        ld      a,h
        sbc     a,d
        ccf
        ret

gamma:  ld      bc,1                    ; BC = the next number, 1 or more
gm_on:  call    getbit
        ret     c
        call    getbit
        rl      c
        rl      b
        jr      gm_on

getbit: push    hl                      ; carry = the next bit; keeps BC, DE
        ld      hl,lzbits
        sla     (hl)
        jr      nz,gb_ok
        call    getb
        scf
        rla
        ld      (hl),a
gb_ok:  pop     hl
        ret

; void solid_all(uint8_t first) __z88dk_fastcall: the solidity bitmap, from the
; map: solid is any tile from first on, the level's tiles being in order
_solid_all:
        ld      a,l
        dec     a                       ; tile 0 never is, so first is not 0
        ld      hl,$C000
        ld      de,SOLIDMAP
sa_byte:
        ld      b,8
sa_bit: cp      (hl)                    ; carry when it is
        rl      c
        inc     hl
        djnz    sa_bit
        ex      de,hl
        ld      (hl),c
        inc     hl
        ex      de,hl
        ld      c,a
        ld      a,h
        cp      SOLIDMAP/256
        ld      a,c
        jr      nz,sa_byte
        ret

; uint16_t s_next(void): the next of the sleepers from s_ptr, s_left of them,
; that lies within twelve cells of the window, or 0. A sleeper is type, x, y.
_s_next:
        ld      a,(_cam_x)
        sub     12
        ld      d,a
        ld      a,(_cam_y)
        sub     12
        ld      e,a
        ld      hl,(_s_ptr)
        ld      a,(_s_left)
        ld      b,a
        inc     b
        jr      sn_in
sn_loop:
        ld      a,(hl)
        inc     hl
        or      a
        jr      z,sn_2
        ld      a,(hl)
        sub     d
        cp      32+24
        jr      nc,sn_2
        inc     hl
        ld      a,(hl)
        inc     hl
        sub     e
        cp      20+24
        jr      nc,sn_in
        dec     b
        ld      a,b
        ld      (_s_left),a
        ld      (_s_ptr),hl
        dec     hl
        dec     hl
        dec     hl
        ret
sn_2:   inc     hl
        inc     hl
sn_in:  djnz    sn_loop
        xor     a
        ld      (_s_left),a
        ld      (_s_ptr),hl
        ld      h,a
        ld      l,a
        ret

; ------------------------------------------------------------------ the map

; uint8_t solid(uint16_t yx) __z88dk_fastcall: H row, L column, in cells.
; Outside the level is solid. The level's bank must be in.
_solid:
        ld      a,h
        cp      180
        jr      nc,sl_yes
        srl     h
        srl     l
        call    solidbit
        and     (hl)
        ld      l,a
        ret
sl_yes: ld      l,1
        ret

solidbit:                               ; HL = byte, A = bit
        ld      a,l
        ld      c,a
        rrca
        rrca
        rrca
        and     15
        ld      l,h
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        or      l
        ld      l,a
        ld      de,SOLIDMAP
        add     hl,de
        ld      a,c
        and     7
        ld      b,a
        ld      a,$80
        ret     z
sb_1:   rrca
        djnz    sb_1
        ret

; void solid_set(void): set_x, set_y (in cells), set_v
_solid_set:
        ld      a,(_set_x)
        srl     a
        ld      l,a
        ld      a,(_set_y)
        srl     a
        cp      90
        ret     nc
        ld      h,a
        call    solidbit
        ld      c,a
        ld      a,(_set_v)
        or      a
        ld      a,c
        jr      z,ss_off
        or      (hl)
        ld      (hl),a
        ret
ss_off: cpl
        and     (hl)
        ld      (hl),a
        ret

; ------------------------------------------------------------------- actors

; uint8_t a_scan(void): fill VIS with the actors within six cells of the
; window, and those that act wherever they are. Up to 127.
;
; Actor: type, flags, x, y, w, h, f, s, c, d; ten bytes, in cells. Bit 6 of
; the flags is "always".
_a_scan:
        push    ix
        ld      a,(_cam_x)
        sub     6
        ld      (sc_x+1),a
        ld      a,(_cam_y)
        sub     6
        ld      (sc_y+1),a
        ld      ix,(_scan_end)
        ld      de,VIS
        ld      hl,(_actors_at)
        ld      bc,10                   ; B counts what is found
sc_loop:
        ld      a,l
        cp      ixl
        jr      nz,sc_more
        ld      a,h
        cp      ixh
        jr      z,sc_done
sc_more:
        ld      a,(hl)
        or      a
        jr      z,sc_next
        inc     hl
        bit     6,(hl)
        jr      nz,sc_take
        inc     hl
        ld      a,(hl)
sc_x:   sub     0
        cp      44
        jr      nc,sc_out2
        inc     hl
        ld      a,(hl)
        dec     hl
sc_y:   sub     0
        cp      32
        jr      nc,sc_out2
        dec     hl
sc_take:
        dec     hl
        ld      a,l
        ld      (de),a
        inc     e
        ld      a,h
        ld      (de),a
        inc     e
        inc     b
        ld      a,b
        cp      127
        jr      z,sc_done
sc_next:
        ld      a,c                     ; HL += 10
        add     a,l
        ld      l,a
        jr      nc,sc_loop
        inc     h
        jr      sc_loop
sc_out2:
        dec     hl
        dec     hl
        jr      sc_next
sc_done:
        ld      l,b
        pop     ix
        ret

; void actors_act(void): a tick of each in VIS, by way of cur
_actors_act:
        xor     a
        ld      (_hero+14),a            ; hurt
        ld      a,(_nvis)
        or      a
        ret     z
        ld      b,a
        ld      hl,VIS
aa_next:
        ld      e,(hl)
        inc     l
        ld      d,(hl)
        inc     l
        ld      a,(de)
        or      a
        jr      z,aa_skip
        push    bc
        push    hl
        push    de
        ex      de,hl
        ld      de,_cur
        call    copy10
        ld      a,(_cur+1)
        and     $11                     ; F_HURT, F_ITEM
        jr      z,aa_act
        call    _actor_touch
        ld      a,l
        or      a
        jr      nz,aa_gone
aa_act: call    _act
aa_gone:
        pop     de
        ld      hl,_cur
        call    copy10
        pop     hl
        pop     bc
aa_skip:
        djnz    aa_next
        ret

; void actors_draw(uint8_t front) __z88dk_fastcall: those in VIS whose F_FRONT
; is as front is
_actors_draw:
        ld      a,(_nvis)
        or      a
        ret     z
        ld      b,a
        ld      c,l
        ld      hl,VIS
ad_next:
        ld      e,(hl)
        inc     l
        ld      d,(hl)
        inc     l
        ld      a,(de)
        or      a
        jr      z,ad_skip
        inc     de
        ld      a,(de)
        dec     de
        and     $08                     ; F_FRONT
        cp      c
        jr      nz,ad_skip
        push    bc
        push    hl
        ex      de,hl
        ld      de,_cur
        call    copy10
        call    _actor_draw
        pop     hl
        pop     bc
ad_skip:
        djnz    ad_next
        ret

copy10:
        REPT    10
        ldi
        ENDR
        ret

; ----------------------------------------------------------------- renderer

; void r_build(void): fill NEXT from the map at cam_x, cam_y (in cells), and
; forget last frame's composed cells. The level's bank must be in.
;
; Rows are built bottom to top and right to left, as PUSH goes.

        MACRO   FETCHU                  ; H on the low bytes, then the high
        ld      a,(de)
        dec     e
        ld      l,a
        ld      c,(hl)
        inc     h
        ld      b,(hl)
        ENDM

        MACRO   FETCHD                  ; and back again
        ld      a,(de)
        dec     e
        ld      l,a
        ld      b,(hl)
        dec     h
        ld      c,(hl)
        ENDM

        MACRO   PUTTOP                  ; XLAT has the right half's address
        push    bc
        dec     c
        push    bc
        ENDM

        MACRO   PUTBOT
        set     1,c
        push    bc
        dec     c
        push    bc
        ENDM

_r_build:
        push    ix
        ld      (savesp),sp
        xor     a
        ld      (dynused),a
        ld      a,(_cam_x)
        add     a,31
        srl     a
        ld      (rb_col+1),a
        ld      a,(_cam_x)
        and     1
        ld      (rb_half+1),a
        ld      a,(_cam_y)
        add     a,19
        ld      ixl,a
        ld      ixh,20
        ld      sp,NEXT+1280
rb_row: ld      a,ixl
        srl     a
        ld      d,a
        ld      e,0
        srl     d
        rr      e
        ld      a,d
        or      $C0
        ld      d,a
rb_col: ld      a,0
        or      e
        ld      e,a
        ld      h,XLAT/256
        ld      a,ixl
        rra                             ; carry: a tile's lower half
rb_half:
        ld      a,0
        jp      c,rb_bot

        or      a
        jr      z,rb_t16
        FETCHU                          ; right edge: a tile's left half
        dec     c
        push    bc
        jr      rb_t15
rb_t16: FETCHU
        PUTTOP
rb_t15:
        REPT    7
        FETCHD
        PUTTOP
        FETCHU
        PUTTOP
        ENDR
        FETCHD
        PUTTOP
        ld      a,(rb_half+1)
        or      a
        jp      z,rb_done
        FETCHU
        push    bc
        jp      rb_done

rb_bot: or      a
        jr      z,rb_b16
        FETCHU
        inc     c
        push    bc
        jr      rb_b15
rb_b16: FETCHU
        PUTBOT
rb_b15:
        REPT    7
        FETCHD
        PUTBOT
        FETCHU
        PUTBOT
        ENDR
        FETCHD
        PUTBOT
        ld      a,(rb_half+1)
        or      a
        jr      z,rb_done
        FETCHU
        set     1,c
        push    bc
rb_done:
        dec     ixl
        dec     ixh
        jp      nz,rb_row
        ld      sp,(savesp)
        pop     ix
        ret

; void r_forget(void): the screen no longer shows what SHOWN says
_r_forget:
        ld      hl,SHOWN
        ld      de,SHOWN+1
        ld      bc,1279
        ld      (hl),0
        ldir
        ret

; Point HL at the cell of NEXT for sprite cell A (0-3) at spr_x, spr_y.
; Carry clear when it is off the window.
cellpos:
        ld      c,a
        rrca                            ; bit 1 is the row
        and     1
        ld      hl,_spr_y
        add     a,(hl)
        cp      20
        ret     nc
        ld      b,a
        ld      a,c
        and     1
        ld      hl,_spr_x
        add     a,(hl)
        cp      32
        ret     nc
        add     a,a
        ld      l,a
        ld      a,b                     ; row * 64
        rrca
        rrca
        ld      h,a
        and     $C0
        or      l
        ld      l,a
        ld      a,h
        and     $07
        add     a,NEXT/256
        ld      h,a
        scf
        ret

; Carry when some of what goes at spr_x, spr_y shows in the window
onwindow:
        ld      a,(_spr_x)
        inc     a
        cp      33
        ret     nc
        ld      a,(_spr_y)
        inc     a
        cp      21
        ret

; void r_tile(void): static tile spr_id over the four cells at spr_x, spr_y
_r_tile:
        call    onwindow
        ret     nc
        ld      hl,(_spr_id)
        add     hl,hl
        add     hl,hl
        ld      e,l
        ld      a,h                     ; nine pages to every 64 tiles
        add     a,a
        add     a,a
        add     a,a
        add     a,h
        add     a,$C0
        ld      d,a
        xor     a
rt_1:   push    af
        push    de
        call    cellpos
        pop     de
        jr      nc,rt_2
        ld      (hl),e
        inc     hl
        ld      (hl),d
rt_2:   inc     e
        pop     af
        inc     a
        cp      4
        jr      nz,rt_1
        ret

; void r_sprite(void): sprite spr_id with its top left cell at spr_x, spr_y,
; which are signed and may hang off any edge
_r_sprite:
        call    onwindow
        ret     nc
        ld      hl,(_spr_id)
        add     hl,hl
        ld      de,SPRTAB
        add     hl,de
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d
        or      e
        ret     z
        ld      a,(_bank)
        ld      (rs_back+1),a
        ld      a,3
        bit     6,d                     ; clear for the second bank
        jr      nz,rs_b
        ld      a,4
rs_b:   set     6,d
        ld      (rs_bank+1),a
        call    page
        ex      de,hl
        ld      de,cellatt
        ldi
        ldi
        ldi
        ldi
        ld      (sprdata),hl
        ld      a,1                     ; the backgrounds, from the tiles
        call    page

        ld      hl,(_spr_x)             ; L = x, H = y: cells off the window
        xor     a                       ; are as good as empty
        inc     l
        jr      nz,rs_e1
        ld      (cellatt),a
        ld      (cellatt+2),a
rs_e1:  bit     5,l
        jr      z,rs_e2
        ld      (cellatt+1),a
        ld      (cellatt+3),a
rs_e2:  dec     l
        inc     h
        jr      nz,rs_e3
        ld      (cellatt),a
        ld      (cellatt+1),a
rs_e3:  dec     h
        ld      a,h
        cp      19
        jr      nz,rs_e4
        xor     a
        ld      (cellatt+2),a
        ld      (cellatt+3),a
rs_e4:  sla     l                       ; HL = NEXT + y * 64 + x * 2
        ld      a,l
        ld      l,0
        sra     h
        rr      l
        sra     h
        rr      l
        ld      c,a                     ; x is -1 to 31
        rla
        sbc     a,a
        ld      b,a
        add     hl,bc
        ld      bc,NEXT
        add     hl,bc
        push    hl
        ld      a,(cellatt)
        call    rs_cell
        ld      (celldst),de
        pop     hl
        inc     hl
        inc     hl
        push    hl
        ld      a,(cellatt+1)
        call    rs_cell
        ld      (celldst+2),de
        pop     hl
        ld      bc,62
        add     hl,bc
        push    hl
        ld      a,(cellatt+2)
        call    rs_cell
        ld      (celldst+4),de
        pop     hl
        inc     hl
        inc     hl
        ld      a,(cellatt+3)
        call    rs_cell
        ld      (celldst+6),de

rs_bank:
        ld      a,3
        call    page
        ld      hl,(sprdata)
        ld      de,(celldst)
        call    overlay
        ld      de,(celldst+2)
        call    overlay
        ld      de,(celldst+4)
        call    overlay
        ld      de,(celldst+6)
        call    overlay
rs_back:
        ld      a,0
        jp      page

; Make the cell of NEXT at HL ready for a sprite cell whose attribute is A:
; DE = the composed cell to draw it on, with its colour done, or 0 for none
rs_none:
        ld      de,0
        ret
rs_cell:
        or      a
        jr      z,rs_none
        ld      c,a
        inc     l
        ld      d,(hl)
        dec     l
        bit     7,d
        jr      nz,rs_new
        ld      e,(hl)                  ; already composed: draw on it again
        ld      a,e                     ; its attribute is DE >> 3, in DYNATT
        xor     d
        and     $F8
        xor     d
        rrca
        rrca
        rrca
        ld      l,a
        ld      h,DYNATT/256
        ld      b,(hl)
        jr      rs_mix
rs_new: ld      a,(dynused)
        cp      DYNMAX
        jr      nc,rs_none
        ld      b,a
        inc     a
        ld      (dynused),a
        ld      a,b                     ; DE = DYN + 8 * the fresh cell's number
        rlca
        rlca
        rlca
        ld      d,a
        and     $F8
        ld      e,a
        xor     d
        or      DYN/256
        ld      d,a
        ld      a,(hl)                  ; HL = the static one; swap them
        ld      (hl),e
        inc     l
        ld      b,(hl)
        ld      (hl),d
        ld      h,b
        ld      l,a
        bit     7,c                     ; all of it will be covered?
        jr      nz,rs_opq
        set     6,h                     ; see drawcell
        push    de
        ld      a,c
        and     7
        jr      z,rs_cut
        xor     a                       ; none of the wall's INK stays, as it
        REPT    8                       ; would be in the sprite's colour
        ld      (de),a
        inc     e
        ENDR
        ld      a,h
        add     a,8
        ld      h,a
        jr      rs_att
rs_cut:                                 ; a cell of outline is cut out of it
        REPT    8
        ld      a,(hl)
        ld      (de),a
        inc     h
        inc     e
        ENDR
rs_att: ld      b,(hl)                  ; its attribute
        pop     de
rs_opq: ld      a,(dynused)
        dec     a
        ld      l,a
        ld      h,DYNATT/256
rs_mix: ld      a,c                     ; the sprite's colour goes on
        bit     7,a
        jr      nz,rs_op
        and     7
        ld      a,b
        jr      z,rs_op                 ; outline alone has none
        and     $38
        ld      a,c
        jr      z,rs_op                 ; on black, its own BRIGHT too
        and     7
        ld      c,a
        ld      a,b                     ; else PAPER keeps the one it has
        and     $78
        ld      b,a
        rrca
        rrca
        rrca
        and     7
        cp      c                       ; the same INK as PAPER won't do:
        jr      nz,rs_ink
        cp      4                       ; white on the dark ones, or black
        sbc     a,a
        and     7
        ld      c,a
rs_ink: ld      a,b
        or      c
rs_op:  and     $7F
        ld      (hl),a
        ret

overlay:                                ; HL = mask, data x 8; DE = cell or 0
        ld      a,d
        or      a
        jr      nz,ov_go
        ld      bc,16
        add     hl,bc
        ret
ov_go:
        REPT    8
        ld      a,(de)
        and     (hl)
        inc     hl
        or      (hl)
        inc     hl
        ld      (de),a
        inc     e
        ENDR
        ret

; void r_show(void): bring the screen from SHOWN to NEXT, one cell at a time
        MACRO   CELL
        LOCAL   cdraw, cdraw1, cnext
        pop     hl
        ld      a,(de)
        cp      l
        jr      nz,cdraw
        inc     e
        ld      a,(de)
        cp      h
        jr      nz,cdraw1
        inc     e
        jr      cnext
cdraw:  inc     e
cdraw1: call    drawcell
cnext:
        ENDM

_r_show:
        push    ix
        ld      a,(_bank)
        push    af
        ld      a,1
        call    page
        ld      (sh_sp+1),sp
        ld      de,SHOWN
        ld      ix,$4000                ; the third; and $80 in its lower half
        ld      a,$58
        ld      (dc_att+1),a
        ld      sp,NEXT
        ld      b,d                     ; B = D, for drawcell to put it back
sh_4:   CELL
        CELL
        CELL
        CELL
        ld      a,e                     ; four rows are 256 bytes
        or      a
        jp      nz,sh_4
        inc     d
        ld      b,d
        ld      a,ixl
        xor     $80
        ld      ixl,a
        jr      nz,sh_same
        ld      a,ixh                   ; into the next third
        add     a,8
        ld      ixh,a
        ld      hl,dc_att+1
        inc     (hl)
sh_same:
        ld      a,d
        cp      (SHOWN+1280)/256
        jp      nz,sh_4
sh_sp:  ld      sp,0
        pop     af
        call    page
        pop     ix
        ret

; HL = cell, DE = SHOWN's high byte; B = D; leaves DE on the next, and spoils C.
; Bit 6 of a static cell's address is clear for a flat tile, whose quarters are
; all alike: one will do for another, which when scrolling is most of the work
; saved.
drawcell:
        bit     6,h
        jr      z,dc_flat
        ld      a,h
        ld      (de),a
        rla
        jr      nc,dc_dyn
dc_go:  dec     e
        ld      a,l
        ld      (de),a
        ld      c,e
        ld      a,e                     ; bits 6 to 0 are right as they are
        rrca
        or      ixl
        ld      e,a
        ld      d,ixh
        REPT    7
        ld      a,(hl)
        ld      (de),a
        inc     h
        inc     d
        ENDR
        ld      a,(hl)
        ld      (de),a
        inc     h
dc_attr:
        ld      a,(hl)
dc_att: ld      d,$58
        ld      (de),a
        ld      e,c
        ld      d,b
        inc     e
        inc     e
        ret

dc_flat:
        ld      a,(de)
        cp      h
        jr      nz,dc_new
        dec     e
        ld      a,(de)
        inc     e
        xor     l
        and     $FC
        jr      nz,dc_new
        inc     e
        ret
dc_new: ld      a,h
        ld      (de),a
        set     6,h
        jr      dc_go

dc_dyn: xor     a                       ; a composed cell never matches
        ld      (de),a
        dec     e
        ld      c,e
        ld      a,e
        rrca
        or      ixl
        ld      e,a
        ld      d,ixh
        REPT    7
        ld      a,(hl)
        ld      (de),a
        inc     l
        inc     d
        ENDR
        ld      a,(hl)
        ld      (de),a
        ld      a,l                     ; HL >> 3, in DYNATT
        xor     h
        and     $F8
        xor     h
        rrca
        rrca
        rrca
        ld      l,a
        ld      h,DYNATT/256
        jr      dc_attr

; --------------------------------------------------------------- interrupts

; void im2_start(void)
_im2_start:
        di
        ld      hl,$BE00
        ld      de,$BE01
        ld      bc,256
        ld      (hl),$BD
        ldir
        ld      a,$C3
        ld      ($BDBD),a
        ld      hl,isr
        ld      ($BDBE),hl
        ld      a,$BE
        ld      i,a
        im      2
        ld      d,7                     ; three tones, no noise
        ld      e,$38
        call    ayout
        ld      de,$0800                ; and those silent
        call    ayout
        inc     d
        call    ayout
        inc     d
        call    ayout
        ei
        ret

; void wait_frame(void)
_wait_frame:
        halt
        ret

isr:    push    af
        push    bc
        push    de
        push    hl
        ld      hl,_frames
        inc     (hl)
        ld      hl,(chans)              ; anything playing?
        ld      a,(chans+4)
        ld      de,(chans+2)
        or      h
        or      d
        ld      hl,chans+5
        or      (hl)
        jr      z,is_out
        ld      a,(_snd_bank)
        call    pageout
        ld      hl,chans
        ld      b,0                     ; channel
is_ch:  ld      e,(hl)
        inc     hl
        ld      d,(hl)
        ld      a,d
        or      a
        jr      z,is_nx
        push    hl
        ex      de,hl
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        inc     hl
        ld      a,d
        inc     a
        jr      z,is_end
        push    hl
        ld      a,d                     ; period 0 is a rest
        or      e
        ld      l,0
        jr      z,is_vol
        ld      l,12
is_vol: ld      h,d
        ld      a,b
        add     a,a
        ld      d,a
        call    ayout
        inc     d
        ld      e,h
        call    ayout
        ld      a,b
        add     a,8
        ld      d,a
        ld      e,l
        call    ayout
        pop     de
        pop     hl
        ld      (hl),d
        dec     hl
        ld      (hl),e
        inc     hl
is_nx:  inc     hl
        inc     b
        ld      a,b
        cp      3
        jr      nz,is_ch
        ld      a,(_bank)
        call    pageout
is_out: pop     hl
        pop     de
        pop     bc
        pop     af
        ei
        ret
is_end: ld      a,b
        add     a,8
        ld      d,a
        ld      e,0
        call    ayout
        pop     hl
        ld      (hl),0
        jr      is_nx

ayout:                                  ; AY register D = E; keeps B, HL
        push    bc
        ld      bc,$FFFD
        out     (c),d
        ld      b,$BF
        out     (c),e
        pop     bc
        ret

; void snd_play(uint8_t effect) __z88dk_fastcall: on a free channel, or
; taking them in turn when there is none
_snd_play:
        ld      h,0
        add     hl,hl
        ld      de,(_snd_table)
        add     hl,de
        ld      a,(_bank)
        push    af
        ld      a,(_snd_bank)
        call    page
        ld      e,(hl)
        inc     hl
        ld      d,(hl)
        pop     af
        call    page
        ld      a,d
        or      e
        ret     z
        ld      hl,(_snd_table)
        add     hl,de
        ex      de,hl
        ld      hl,chans+1
        ld      b,3
sp_1:   ld      a,(hl)
        or      a
        jr      z,sp_use
        inc     hl
        inc     hl
        djnz    sp_1
        ld      a,(turn)
        inc     a
        cp      3
        jr      c,sp_t
        xor     a
sp_t:   ld      (turn),a
        add     a,a
        ld      c,a
        ld      b,0
        ld      hl,chans+1
        add     hl,bc
sp_use: di
        ld      (hl),d
        dec     hl
        ld      (hl),e
        ei
        ret

; ------------------------------------------------------------------ control

; uint8_t keys_read(void): 1 right, 2 left, 8 up, 16 fire, 32 start, 64 quit,
; 128 help
;   O left   P right   Q up   W fire   SPACE start
;   BREAK (shift and space) or X quit   H help
_keys_read:
        ld      l,0
        ld      bc,$DFFE                ; P O I U Y
        in      a,(c)
        rra
        jr      c,k1
        set     0,l
k1:     rra
        jr      c,k2
        set     1,l
k2:     ld      b,$FB                   ; Q W E R T
        in      a,(c)
        rra
        jr      c,k3
        set     3,l
k3:     rra
        jr      c,k4
        set     4,l
k4:     ld      b,$7F                   ; SPACE SYM M N B
        in      a,(c)
        rra
        jr      c,k5
        set     5,l
k5:     ld      b,$BF                   ; ENTER L K J H
        in      a,(c)
        bit     4,a
        jr      nz,k6
        set     7,l
k6:     ld      b,$FE                   ; SHIFT Z X C V
        in      a,(c)
        bit     2,a
        jr      nz,k7
        set     6,l
k7:     rra
        ret     c
        bit     5,l                     ; shift and space
        ret     z
        res     5,l
        set     6,l
        ret

; uint8_t joy_read(void): Kempston, in the same bits: 000FUDLR
_joy_read:
        in      a,($1F)
        ld      l,a
        ret

; -------------------------------------------------------------------- data

        SECTION data_user

_bank:          defb    0
_frames:        defb    0
_snd_bank:      defb    0
_snd_table:     defw    0
_cam_x:         defb    0
_cam_y:         defb    0
_spr_x:         defb    0
_spr_y:         defb    0
_spr_id:        defw    0
_scan_end:      defw    0
_lz_bank:       defb    0
_lz_ptr:        defw    0
_set_x:         defb    0
_set_y:         defb    0
_set_v:         defb    0
bufpos:         defw    0
lzend:          defw    0
lzoff:          defw    0
lzbits:         defb    0
_actors_at:     defw    0
_s_ptr:         defw    0
_s_left:        defb    0
savesp:         defw    0
dynused:        defb    0
cellatt:        defs    4
sprdata:        defw    0
celldst:        defs    8
chans:          defs    6
turn:           defb    0
