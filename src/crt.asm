; Copyright (C) 2026 Neil Rackett
; SPDX-License-Identifier: GPL-3.0-or-later
;
; Entry, at $7300. On a tape the engine arrives first and fetches its own
; banks; a snapshot comes with them in place and says so.

        SECTION CODE
        org     $7300
        EXTERN  _main
        PUBLIC  _start

_start: jp      begin
loaded: defb    0                       ; pack.py sets this in snapshots

begin:  di
        ld      a,(loaded)
        or      a
        jr      nz,ready

        ; is there anything to page?
        ld      hl,$FFFF
        ld      a,$11
        call    port
        ld      (hl),$55
        ld      a,$10
        call    port
        ld      (hl),$AA
        ld      a,$11
        call    port
        ld      a,(hl)
        cp      $55
        jr      nz,no128

        ld      hl,banks
nextbank:
        ld      a,(hl)
        or      a
        jr      z,ready
        push    hl
        or      $10
        call    port
        ld      ix,size                 ; its length, then the bank itself
        ld      de,2
        ld      a,254
        scf
        call    $0556
        jr      nc,failed
        ld      de,(size)
        ld      ix,$C000
        ld      a,255
        scf
        call    $0556
        jr      nc,failed
        pop     hl
        inc     hl
        jr      nextbank

ready:  di
        ld      sp,$BDB0
        jp      _main

port:   push    bc
        ld      bc,$7FFD
        out     (c),a
        pop     bc
        ret

failed: ld      a,2                     ; a red border: rewind and try again
        out     ($FE),a
        jr      failed

no128:  ld      iy,$5C3A
        ei
        ld      a,2
        call    $1601
        ld      hl,msg
say:    ld      a,(hl)
        or      a
        jr      z,stop
        rst     $10
        inc     hl
        jr      say
stop:   jr      stop

banks:  defb    1,3,4,6,7,0
size:   defw    0
msg:    defb    22,11,3,16,7,17,0,"NEEDS A 128K SPECTRUM",0

        SECTION code_user
        SECTION rodata_user
        SECTION code_compiler
        SECTION rodata_compiler
        SECTION code_l_sdcc
        SECTION code_l
        SECTION code_math
        SECTION smc_user
        SECTION data_user
        SECTION data_compiler
        SECTION bss_user
        SECTION bss_compiler
        SECTION BSS_END
        PUBLIC  _program_end
_program_end:
