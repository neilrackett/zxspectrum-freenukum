// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later
//
// The conversion takes a while of Python, so it runs here rather than on the
// thread that draws the page.

/// <reference lib="webworker" />

import type { loadPyodide as LoadPyodide } from 'pyodide';
import { PYODIDE_URL, SCRIPTS, convert, type Result } from './core/convert';
// built by `zxcmd make build/engine.bin`: the program, without any game data
import engineUrl from '../../build/engine.bin?url';

declare const self: DedicatedWorkerGlobalScope;

export interface ConvertRequest {
	files: { path: string; bytes: ArrayBuffer }[];
}

export type ConvertResponse =
	| { type: 'stage'; stage: 'loading' | 'converting' }
	| { type: 'log'; line: string }
	| { type: 'done'; result: Result }
	| { type: 'error'; message: string };

// The project's own scripts, bundled with the page: one converter for the
// web and for the Makefile.
const sources = import.meta.glob<string>('../../tools/*.py', { query: '?raw', import: 'default', eager: true });
const scripts = Object.fromEntries(
	Object.entries(sources).map(([path, text]) => [path.slice(path.lastIndexOf('/') + 1), text]),
);

const post = (response: ConvertResponse) => self.postMessage(response);

self.onmessage = async (event: MessageEvent<ConvertRequest>) => {
	try {
		for (const name of SCRIPTS) {
			if (!(name in scripts)) {
				throw new Error(`${name} is missing from this page`);
			}
		}
		post({ type: 'stage', stage: 'loading' });
		const response = await fetch(engineUrl);
		if (!response.ok) {
			throw new Error('the Spectrum program could not be fetched');
		}
		const engine = new Uint8Array(await response.arrayBuffer());
		// From the CDN, rather than bundled. The converter needs Python's
		// standard library alone, so no package is loaded.
		const { loadPyodide } = (await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`)) as {
			loadPyodide: typeof LoadPyodide;
		};
		const py = await loadPyodide({ indexURL: PYODIDE_URL });

		post({ type: 'stage', stage: 'converting' });
		const result = convert(
			py,
			scripts,
			engine,
			event.data.files.map((f) => ({ path: f.path, bytes: new Uint8Array(f.bytes) })),
			(line) => post({ type: 'log', line }),
		);
		post({ type: 'done', result });
	} catch (e) {
		post({ type: 'error', message: (e as Error).message });
	}
};
