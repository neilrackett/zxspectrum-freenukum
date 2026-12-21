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
        PUBLIC  _solid, _keys_read, _joy_read, _wait_frame, _solid_set
        PUBLIC  _bank, _frames, _cam_x, _cam_y, _spr_x, _spr_y, _spr_id
        PUBLIC  _snd_bank, _snd_table, _snd_play, _snd_off, _scan_end
        PUBLIC  _lz_bank, _lz_ptr, _set_x, _set_y, _set_v, _ay_silence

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
        or      $10
        ld      bc,$7FFD
        out     (c),a
        ret

; ----------------------------------------------------------------- unpacker
; The packed levels and the bank they unpack into share an address, so the
; packed side comes through a buffer, borrowed from NEXT and SHOWN.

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
        ld      de,$C000
        ld      a,(lzend+1)
        cp      $C0
        jr      nc,lz_lits
        ld      de,$4000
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

; ----------------------------------------------------------------- renderer

; void r_build(void): fill NEXT from the map at cam_x, cam_y (in cells), and
; forget last frame's composed cells. The level's bank must be in.
;
; Rows are built bottom to top and right to left, as PUSH goes.

        MACRO   FETCH
        ld      a,(de)
        dec     e
        ld      l,a
        ld      h,XLAT/256
        ld      c,(hl)
        inc     h
        ld      b,(hl)
        ENDM

        MACRO   PAIRTOP
        FETCH
        set     3,c
        push    bc
        res     3,c
        push    bc
        ENDM

        MACRO   PAIRBOT
        FETCH
        set     4,c
        set     3,c
        push    bc
        res     3,c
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
        ld      a,ixl
        rra                             ; carry: a tile's lower half
rb_half:
        ld      a,0
        jp      c,rb_bot

        or      a
        jr      z,rb_t16
        FETCH                           ; right edge: a tile's left half
        push    bc
        jr      rb_t15
rb_t16: PAIRTOP
rb_t15:
        REPT    15
        PAIRTOP
        ENDR
        ld      a,(rb_half+1)
        or      a
        jp      z,rb_done
        FETCH
        set     3,c
        push    bc
        jp      rb_done

rb_bot: or      a
        jr      z,rb_b16
        FETCH
        set     4,c
        push    bc
        jr      rb_b15
rb_b16: PAIRBOT
rb_b15:
        REPT    15
        PAIRBOT
        ENDR
        ld      a,(rb_half+1)
        or      a
        jr      z,rb_done
        FETCH
        set     4,c
        set     3,c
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

; void r_tile(void): static tile spr_id over the four cells at spr_x, spr_y
_r_tile:
        ld      hl,(_spr_id)
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      a,h
        or      $C0
        ld      d,a
        ld      e,l
        xor     a
rt_1:   push    af
        push    de
        call    cellpos
        pop     de
        jr      nc,rt_2
        ld      (hl),e
        inc     hl
        ld      (hl),d
rt_2:   ld      a,e
        add     a,8
        ld      e,a
        pop     af
        inc     a
        cp      4
        jr      nz,rt_1
        ret

; void r_sprite(void): sprite spr_id with its top left cell at spr_x, spr_y,
; which are signed and may hang off any edge
_r_sprite:
        ld      a,(_spr_x)
        inc     a
        cp      33
        ret     nc
        ld      a,(_spr_y)
        inc     a
        cp      21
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

        xor     a
rs_bg:  ld      (cellno),a
        ld      hl,cellatt
        add     a,l
        ld      l,a
        jr      nc,rs_n1
        inc     h
rs_n1:  ld      a,(hl)
        or      a
        jp      z,rs_skip
        ld      (thisatt),a
        ld      a,(cellno)
        call    cellpos
        jr      nc,rs_none
        inc     hl
        ld      a,(hl)
        dec     hl
        cp      $C0
        jr      nc,rs_new
        ld      e,(hl)                  ; already composed: draw on it again
        ld      d,a
        jr      rs_have
rs_new: ld      a,(dynused)
        cp      DYNMAX
        jr      nc,rs_none
        inc     a
        ld      (dynused),a
        dec     a
        push    hl
        ld      l,a
        ld      h,0
        add     hl,hl
        add     hl,hl
        add     hl,hl
        ld      de,DYN
        add     hl,de
        ex      de,hl                   ; DE = the fresh cell
        pop     hl
        ld      c,(hl)                  ; BC = the static one; swap them
        ld      (hl),e
        inc     hl
        ld      b,(hl)
        ld      (hl),d
        ld      h,b
        ld      l,c
        res     0,l                     ; see drawcell
        push    hl
        push    de
        ld      bc,8
        ldir
        pop     de
        pop     hl
        call    attaddr
        ld      a,h
        add     a,$D8
        ld      h,a
        ld      a,(hl)
        push    de
        ex      de,hl
        call    attaddr
        ld      b,a
        ld      a,h
        add     a,$59
        ld      h,a
        ld      (hl),b
        pop     de
rs_have:
        push    de                      ; the sprite's colour goes on
        ex      de,hl
        call    attaddr
        ld      a,h
        add     a,$59
        ld      h,a
        ld      a,(thisatt)
        bit     7,a
        jr      nz,rs_op
        ld      b,a
        ld      a,(hl)
        and     $38
        or      b
        ld      b,a                     ; the same INK as PAPER won't do
        rrca
        rrca
        rrca
        xor     b
        and     7
        ld      a,b
        jr      nz,rs_op
        and     7
        ld      a,b
        jr      z,rs_op                 ; but black is meant to vanish
        xor     4
rs_op:  and     $7F
        ld      (hl),a
        pop     de
        jr      rs_put
rs_none:
        xor     a
        ld      (thisatt),a
rs_skip:
        ld      de,0
rs_put: ld      a,(cellno)              ; note where each cell went
        add     a,a
        ld      c,a
        ld      b,0
        ld      hl,celldst
        add     hl,bc
        ld      (hl),e
        inc     hl
        ld      (hl),d
        ld      a,(cellno)
        inc     a
        cp      4
        jp      nz,rs_bg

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

attaddr:                                ; HL >> 3; keeps A, BC, DE
        srl     h
        rr      l
        srl     h
        rr      l
        srl     h
        rr      l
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
        inc     de
        jr      cnext
cdraw:  inc     e
cdraw1: call    drawcell
cnext:
        ENDM

_r_show:
        push    ix
        ld      (savesp),sp
        ld      a,(_bank)
        push    af
        ld      a,1
        call    page
        ld      (sh_sp+1),sp
        ld      de,SHOWN
        ld      ix,$4000                ; IX = this row's left edge
        ld      a,$58
        ld      (dc_att+1),a
        ld      sp,NEXT
        ld      c,20
sh_row: ld      b,8
sh_4:   CELL
        CELL
        CELL
        CELL
        dec     b
        jp      nz,sh_4
        ld      a,ixl
        add     a,32
        ld      ixl,a
        jr      nc,sh_same
        ld      a,ixh                   ; into the next third
        add     a,8
        ld      ixh,a
        ld      hl,dc_att+1
        inc     (hl)
sh_same:
        dec     c
        jp      nz,sh_row
sh_sp:  ld      sp,0
        pop     af
        call    page
        pop     ix
        ret

; HL = cell, DE = SHOWN's high byte; leaves DE on the next, and keeps BC.
; Bit 0 of a cell's address marks a flat tile, whose quarters are all alike:
; one will do for another, which when scrolling is most of the work saved.
drawcell:
        bit     0,l
        jr      z,dc_go
        ld      a,(de)
        cp      h
        jr      nz,dc_go
        dec     e
        ld      a,(de)
        inc     e
        xor     l
        and     $E7
        jr      nz,dc_go
        inc     de
        ret
dc_go:  ld      a,h
        cp      $C0
        jr      c,dc_dyn
        ld      (de),a
        dec     e
        ld      a,l
        ld      (de),a
        push    de
        res     0,l
        call    dc_copy
        and     7
        or      l
        rrca
        rrca
        rrca
        ld      l,a
        ld      a,h
        rrca
        rrca
        rrca
        and     $1F
        add     a,$D8
        ld      h,a
        ld      a,(hl)
dc_att: ld      d,$58
        ld      (de),a
        pop     de
        inc     de
        inc     de
        ret

dc_dyn: xor     a                       ; a composed cell never matches
        ld      (de),a
        dec     e
        push    de
        call    dc_copy
        call    attaddr
        ld      a,h
        add     a,$59
        ld      h,a
        ld      a,(dc_att+1)
        ld      d,a
        ld      a,(hl)
        ld      (de),a
        pop     de
        inc     de
        inc     de
        ret

dc_copy:                                ; HL to the screen; A = H after
        ld      a,e
        rrca
        and     31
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
        ld      a,l
        and     $F8
        ld      l,a
        ld      a,h
        ret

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
        call    _ay_silence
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
        or      $10
        ld      bc,$7FFD
        out     (c),a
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
        or      $10
        ld      bc,$7FFD
        out     (c),a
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

_ay_silence:
        ld      de,$0800
        call    ayout
        inc     d
        call    ayout
        inc     d
        jp      ayout

; void snd_play(uint8_t effect) __z88dk_fastcall: on a free channel, or
; taking them in turn when there is none
_snd_play:
        ld      a,(_snd_off)
        or      a
        ret     nz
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

; uint8_t keys_read(void): 1 right, 2 left, 4 down, 8 up/use, 16 fire,
; 32 jump, 64 quit, 128 help
;   O 5 left   P 8 right   Q 7 up   A 6 down   SPACE jump   M 0 fire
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
k2:     ld      b,$F7                   ; 1 2 3 4 5
        in      a,(c)
        bit     4,a
        jr      nz,k3
        set     1,l
k3:     ld      b,$EF                   ; 0 9 8 7 6
        in      a,(c)
        rra
        jr      c,k4
        set     4,l
k4:     rra
        rra
        jr      c,k5
        set     0,l
k5:     rra
        jr      c,k6
        set     3,l
k6:     rra
        jr      c,k7
        set     2,l
k7:     ld      b,$FB                   ; Q W E R T
        in      a,(c)
        rra
        jr      c,k8
        set     3,l
k8:     ld      b,$FD                   ; A S D F G
        in      a,(c)
        rra
        jr      c,k9
        set     2,l
k9:     ld      b,$7F                   ; SPACE SYM M N B
        in      a,(c)
        rra
        jr      c,k10
        set     5,l
k10:    rra
        rra
        jr      c,k11
        set     4,l
k11:    ld      b,$BF                   ; ENTER L K J H
        in      a,(c)
        bit     4,a
        jr      nz,k12
        set     7,l
k12:    ld      b,$FE                   ; SHIFT Z X C V
        in      a,(c)
        bit     2,a
        jr      nz,k13
        set     6,l
k13:    rra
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
_snd_off:       defb    0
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
cellno:         defb    0
thisatt:        defb    0
cellatt:        defs    4
sprdata:        defw    0
celldst:        defs    8
chans:          defs    6
turn:           defb    0
