# FreeNukum for ZX Spectrum

<img src="docs/title.png" alt="The title screen" width="512" height="384" /><img src="docs/level1.png" alt="Level 1" width="512" height="384" />

A demake of Duke Nukem, Episode 1 (the shareware episode) for the ZX Spectrum 128K by
[Neil Rackett](https://x.com/neilrackett)

## Introduction

FreeNukum ZX brings all twelve levels at full size, with every enemy, item, puzzle, score and sound effects, with scrolling in every direction to the ZX Spectrum 128K!

Download it from the [latest release](https://github.com/neilrackett/zxspectrum-freenukum/releases/latest), ready to play, with the shareware episode's data already in it:

- `freenukum.z80`, a snapshot for an emulator
- `freenukum.tap`, a tape for an emulator or a real machine: choose **Tape Loader** on the 128

Or make the same files yourself: just drop the [freely distributable shareware episode, `1duke.zip`](https://ftp.zx.net.nz/pub/archive/ftp.3drealms.com/share/1duke.zip), on the [web converter](https://labs.neilrackett.com/zxspectrum-freenukum/). It runs in your browser and nothing is uploaded.

## Controls

| Key                | Kempston | Action                                                         |
| ------------------ | -------- | -------------------------------------------------------------- |
| Q                  | ↑        | Jump; or use a lift, door, teleporter or panel, if there is one |
| W                  | Fire     | Fire                                                           |
| O / P              | ← / →    | Walk left / right                                              |
| X, or Shift+Space  |          | Quit to the title                                              |
| H                  |          | Help                                                           |

Fire or Space starts a game from the title, which is also when a Kempston joystick is looked for.

## Requirements

- A ZX Spectrum 128K, +2, +2A/B or +3.
- Sorry, it won't fit in 48K.

## Build

1. Install [zxspectrum-toolkit-docker](https://neilrackett.com/zxspectrum/zxspectrum-toolkit-docker)
1. Put `1duke.zip`, or the `.DN1` files, in a folder called `data`
1. Run `zxcmd make`
1. The tape and snapshot files are created in `dist`

| Command                    | Result                                                     |
| -------------------------- | ---------------------------------------------------------- |
| `zxcmd make`               | the game, or without any data just `build/engine.bin`      |
| `zxcmd make EFFORT=3000`   | the same, compiled in seconds but slightly bigger          |
| `make test`                | the tests, on the host                                     |

The tests play the built game in a small Spectrum emulator of their own (`tests/spectrum.c`): they open boxes and doors, ride lifts, beat Dr. Proton, go from the first level to the last and load the tape. They need `python3`, a C compiler and, for the text and the tape, the 128's ROMs, which they find in Fuse or in the folder `SPECTRUM_ROMS` names.

### The web converter

```sh
zxcmd make build/engine.bin
cd web
pnpm install
pnpm dev
```

The page runs the Makefile's own scripts, `tools/*.py`, through [Pyodide](https://pyodide.org), so it makes the same files. `.github/workflows/pages.yml` publishes it to the `gh-pages` branch on a push to `main`.

## Credits

- Ported from [FreeNukum ST](https://neilrackett.com/atarist/atarist-freenukum) by Neil Rackett
- [FreeNukum](https://gitlab.com/silwol/freenukum) by Wolfgang Silbermayr
- The shareware archive's decoder is a port of `blast` by Mark Adler

GPL-3.0-or-later: see [LICENSE](LICENSE). Duke Nukem is the copyright and trademark of its owners;
this is not affiliated with or endorsed by them.
