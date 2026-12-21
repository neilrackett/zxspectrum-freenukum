#
# Copyright (C) 2026 Neil Rackett
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Makefile for FreeNukum on the ZX Spectrum 128K, for zxspectrum-toolkit-docker
#
#   zxcmd make           the engine; and with data in place, the game too:
#                        dist/freenukum.tap and dist/freenukum.z80
#   make test            the tests, on the host: needs python3 and a C compiler
#
# The game's data is not here: put the shareware episode, as 1duke.zip or its
# .DN1 files, in data/ or say where it is with DATA=path/to/folder (inside
# this folder, as that is all the container can see).

NAME := freenukum
DATA := data
BUILD := build
DIST := dist

# crt.asm first: it has the start-up, and sets the order of the sections
OBJS := $(addprefix $(BUILD)/,crt.o main.o screen.o hero.o actors.o core.o)

# The engine brings its own start-up (crt.asm), and everything is assembled
# into one block from $7300. zsdcc's best effort is worth the wait.
EFFORT := 100000
CFLAGS := +zx -vn -SO3 -clib=sdcc_iy --no-crt --opt-code-size \
	--max-allocs-per-node$(EFFORT) -Isrc

MAKEFLAGS += -j4
.PHONY: all test clean

ifneq ($(wildcard $(DATA)/WORLDAL1.DN1 $(DATA)/*.zip $(DATA)/*.SHR),)
all: $(DIST)/$(NAME).tap
else
all: $(BUILD)/engine.bin
	@echo "No game data in $(DATA), so only the engine was built: see README.md"
endif

$(BUILD) $(DIST):
	mkdir -p $@

$(BUILD)/%.o: src/%.c src/game.h Makefile | $(BUILD)
	zcc $(CFLAGS) -c $< -o $@

$(BUILD)/%.o: src/%.asm Makefile | $(BUILD)
	zcc $(CFLAGS) -c $< -o $@

$(BUILD)/engine.bin: $(OBJS) tools/checkfit.py tools/pack.py
	zcc $(CFLAGS) -m $(OBJS) -o $(BUILD)/engine
	python3 tools/checkfit.py $(BUILD) $@

$(BUILD)/banks/bank1.bin: $(wildcard $(DATA)/*) tools/convert.py tools/shareware.py | $(BUILD)
	python3 tools/convert.py $(DATA) $(BUILD)/banks

$(DIST)/$(NAME).tap: $(BUILD)/engine.bin $(BUILD)/banks/bank1.bin tools/pack.py | $(DIST)
	python3 tools/pack.py $(BUILD)/engine.bin $(BUILD)/banks $(DIST)/$(NAME)

clean:
	rm -rf $(BUILD) $(DIST)

# On the host, not in the container: it has no ROMs or data to test with
test:
	cd tests && python3 -m unittest -v
