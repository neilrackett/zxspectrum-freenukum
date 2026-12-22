# FreeNukum for ZX Spectrum

<img src="docs/title.png" alt="The title screen" width="512" height="384" /> <img src="docs/level1.png" alt="Level 1" width="512" height="384" />

A demake of Duke Nukem, Episode 1 (the shareware episode) for the ZX Spectrum 128K by
[Neil Rackett](https://x.com/neilrackett), from
[FreeNukum for Atari ST](https://github.com/neilrackett/atarist-freenukum).

All twelve levels are here at their full size, with their enemies, items, puzzles, scores and
sound effects, scrolling in every direction.

## Get it running

The game comes without its data. Give the freely distributable shareware episode,
[`1duke.zip`](https://ftp.zx.net.nz/pub/archive/ftp.3drealms.com/share/1duke.zip), to the
[web converter](https://neilrackett.github.io/zxspectrum-freenukum/), which hands back:

- `freenukum.z80`, a snapshot for an emulator
- `freenukum.tap`, a tape for an emulator or a real machine: choose **Tape Loader** on the 128

The converter runs in your browser and uploads nothing.

## Controls

| Key                | Kempston | Action                                                         |
| ------------------ | -------- | -------------------------------------------------------------- |
| O / P, or 5 / 8    | ← / →    | Walk left / right                                              |
| Q, or 7            | ↑        | Use a lift, door, teleporter or panel; jump if there is nothing to use |
| Space              |          | Jump                                                           |
| M, or 0            | Fire     | Fire                                                           |
| X, or Shift+Space  |          | Quit to the title                                              |
| H                  |          | Help                                                           |

Fire or Space starts a game from the title, which is also when a Kempston joystick is looked for.

## Requirements

A ZX Spectrum 128K, +2, +2A/B or +3, or an emulator of one. On a 48K machine the tape stops with a
message: a level's map, the tiles, the sprites and the program come to about 80K at once, before
the other levels, so a 48K version would need to be a much smaller game loaded a level at a time.

## Build

1. Install [zxspectrum-toolkit-docker](https://github.com/neilrackett/zxspectrum-toolkit-docker)
1. Put `1duke.zip`, or the `.DN1` files, in a folder called `data`
1. Run `zxcmd make`
1. The tape and the snapshot are created in `dist`

| Command                    | Result                                                     |
| -------------------------- | ---------------------------------------------------------- |
| `zxcmd make`               | the game, or without any data just `build/engine.bin`      |
| `zxcmd make EFFORT=3000`   | the same, compiled in seconds but slightly bigger          |
| `make test`                | the tests, on the host                                     |

The tests play the built game in a small Spectrum emulator of their own (`tests/spectrum.c`):
they open boxes and doors, ride lifts, beat Dr. Proton, go from the first level to the last and
load the tape. They need `python3`, a C compiler and, for the text and the tape, the 128's ROMs,
which they find in Fuse or in the folder `SPECTRUM_ROMS` names.

### The web converter

```sh
zxcmd make build/engine.bin
cd web
pnpm install
pnpm dev
```

The page runs the Makefile's own scripts, `tools/*.py`, through
[Pyodide](https://pyodide.org), so it makes the same files. `.github/workflows/pages.yml`
publishes it to the `gh-pages` branch on a push to `main`.

## How it differs from the Atari ST version

- The Spectrum shows two colours to each 8×8 cell. Every tile and sprite is reduced to that, and a
  sprite takes on the PAPER of what it is in front of
- Backdrops behind the levels are left out: the sky is black
- The window is 16×10 tiles
- The game runs at the ST's 12.5 steps a second. In the busiest scenes, when it cannot draw as
  often as that, it leaves out every other picture and then slows down
- Losing all your health starts the level again, with the score you brought to it
- Notes and screens show a hint, in this version's own words
- Explosions throw fewer sparks

## How it works

**Memory.** The program, buffers and stack live below `$C000`. Above it, bank 0 holds the level being
played, bank 1 the tiles, banks 3 and 4 the sprites and banks 6 and 7 the packed levels, title and
sounds.

**Drawing.** Every frame builds a list of the 640 cells it wants on the screen, as addresses of 8×8
pictures, compares it with the list of what is there, and copies the ones that differ. Sprites are
composed with the background in cells of their own, so nothing flickers and nothing needs erasing.
Everything moves in half tiles, as it does in the original, so sprites never need shifting.

**Objects.** The biggest level has 612 of them. Most wait in three-byte records until the window
comes near and only then become ten-byte actors, going back to sleep if room runs short. Walls that
break when shot are tiles, not objects.

**Levels** are packed with an LZ77 in the style of Einar Saukas's ZX0. Which tiles are solid is not
stored: it is worked out from the tile numbers, with a list of the exceptions.

## Credits

- [FreeNukum](https://gitlab.com/silwol/freenukum) by Wolfgang Silbermayr
- The shareware archive's decoder is a port of `blast` by Mark Adler

GPL-3.0-or-later: see [LICENSE](LICENSE). Duke Nukem is the copyright and trademark of its owners;
this is not affiliated with or endorsed by them.
