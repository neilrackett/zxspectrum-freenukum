// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later
//
// The page's converter against the Makefile's: the same tape and snapshot,
// byte for byte. Skipped without the shareware episode in ../data and a
// build of it in ../dist, neither of which is in the repository.

import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { loadPyodide, type PyodideAPI } from 'pyodide';
import { beforeAll, describe, expect, it } from 'vitest';
import { SCRIPTS, convert, type InFile } from '../src/core/convert';
import { belowFolder, isGameFile } from '../src/core/files';
import { screenPixels } from '../src/core/screen';

const ROOT = join(import.meta.dirname, '../..');
const DATA = join(ROOT, 'data');
const ENGINE = join(ROOT, 'build/engine.bin');
const TAP = join(ROOT, 'dist/freenukum.tap');
const have = [DATA, ENGINE, TAP].every(existsSync);

const scripts = Object.fromEntries(SCRIPTS.map((n) => [n, readFileSync(join(ROOT, 'tools', n), 'utf8')]));
const bytes = (path: string) => new Uint8Array(readFileSync(path));
let py: PyodideAPI;
beforeAll(async () => {
	py = await loadPyodide();
}, 120_000);

describe('what is not the game', () => {
	it('says so', () => {
		const run = (files: InFile[]) => convert(py, scripts, new Uint8Array(9), files, () => {});
		expect(() => run([{ path: 'a.txt', bytes: new Uint8Array(3) }])).toThrow(/none of these/);
		expect(() => run([{ path: '1duke.zip', bytes: new Uint8Array(30) }])).toThrow(/damaged/);
		expect(() => run([{ path: 'BACK0.DN1', bytes: new Uint8Array(3) }])).toThrow(/BACK0|missing/);
	});
});

describe.skipIf(!have)('the shareware episode', () => {
	it('makes the files the Makefile makes', { timeout: 300_000 }, () => {
		const files = readdirSync(DATA)
			.filter(isGameFile)
			.map((n) => ({ path: n, bytes: bytes(join(DATA, n)) }));
		const made = convert(py, scripts, bytes(ENGINE), files, () => {});
		expect(made.levels).toBe(12);
		expect(Buffer.compare(made.tap, bytes(TAP))).toBe(0);
		expect(Buffer.compare(made.z80, bytes(TAP.replace('.tap', '.z80')))).toBe(0);
		expect(made.screen?.length).toBe(6912);
	});
});

describe('files', () => {
	it('takes a shared folder off paths', () => {
		expect(belowFolder(['/d/A.DN1', '/d/B.DN1'])).toEqual(['A.DN1', 'B.DN1']);
		expect(belowFolder(['A.DN1'])).toEqual(['A.DN1']);
	});
	it('knows the game by its extensions', () => {
		expect(['1duke.zip', 'x/DN1SW20.SHR', 'back0.dn1', 'DN1.EXE'].map(isGameFile)).toEqual([true, true, true, false]);
	});
	it('draws a screen', () => {
		const screen = new Uint8Array(6912);
		screen[0] = 0x80;
		screen[6144] = 0x42;
		expect([...screenPixels(screen).slice(0, 8)]).toEqual([255, 0, 0, 255, 0, 0, 0, 255]);
	});
});
