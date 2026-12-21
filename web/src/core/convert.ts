// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later
//
// The conversion, run by the project's own Python (tools/*.py) in Pyodide:
// the Makefile's data step, so the tape comes out byte for byte the same as
// a build on a Mac or Linux. Nothing here knows about the page; the worker
// drives it in a browser and test/convert.test.ts in Node.

import type { PyodideAPI } from 'pyodide';

/** Pinned, and the same as package.json's: the CDN serves its packages. */
export const PYODIDE_VERSION = '314.0.7';
export const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

/** The scripts the conversion runs, by file name, all in one folder. */
export const SCRIPTS = ['shareware.py', 'convert.py', 'pack.py'];

/** The game's name on the tape and on disk. */
export const NAME = 'freenukum';

/** A file given to the converter: its path below what was dropped. */
export interface InFile {
	path: string;
	bytes: Uint8Array;
}

export interface Result {
	tap: Uint8Array;
	z80: Uint8Array;
	/** the title picture, as a 6912 byte Spectrum screen */
	screen: Uint8Array | null;
	levels: number;
}

/**
 * Makes the tape and the snapshot from FILES (1duke.zip, DN1SW20.SHR or the
 * .DN1 files) and the built ENGINE. Each line the converter prints goes to
 * log; what is wrong with the files is what the error says.
 */
export function convert(
	py: PyodideAPI,
	scripts: Record<string, string>,
	engine: Uint8Array,
	files: InFile[],
	log: (line: string) => void,
): Result {
	py.FS.mkdirTree('/tools');
	for (const name of SCRIPTS) {
		py.FS.writeFile(`/tools/${name}`, scripts[name]);
	}
	py.setStdout({ batched: log });
	py.setStderr({ batched: log });

	const run = py.runPython(`
import sys, zipfile
if '/tools' not in sys.path:
    sys.path.insert(0, '/tools')
import convert, pack, shareware

def run(paths, contents, engine):
    """(why not, None), or (None, what was made)"""
    given = {p: bytes(b) for p, b in zip(paths, contents)}
    try:
        files = shareware.gather(given)
        if not files:
            return "none of these are the game's: 1duke.zip, DN1SW20.SHR or .DN1 files", None
        banks, report = convert.convert(files, print)
    except convert.DataError as e:
        return str(e), None
    except (shareware.BlastError, zipfile.BadZipFile, ValueError, IndexError) as e:
        return f"an archive is damaged, or not what it says it is ({e})", None
    screen = report["screen"]
    engine = bytes(engine)
    return None, (pack.make_tap(engine, banks, screen), pack.make_z80(engine, banks, screen),
                  screen, len(report["levels"]))
run
`);
	const answer = run(
		py.toPy(files.map((f) => f.path)),
		py.toPy(files.map((f) => f.bytes)),
		py.toPy(engine),
	);
	const [problem, made] = answer.toJs() as [
		string | undefined,
		[Uint8Array, Uint8Array, Uint8Array | undefined, number] | undefined,
	];
	answer.destroy();
	run.destroy();
	if (!made) {
		throw new Error(problem);
	}
	// copies: what toJs gives may be views of Python's memory
	return {
		tap: made[0].slice(),
		z80: made[1].slice(),
		screen: made[2]?.slice() ?? null,
		levels: made[3],
	};
}
