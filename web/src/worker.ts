// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later
//
// The conversion takes a while of Python, so it runs here rather than on the
// thread that draws the page.

/// <reference lib="webworker" />

import type { PyodideAPI, loadPyodide as LoadPyodide } from 'pyodide';
import { dependencies } from '../package.json';
import { convert, type InFile, type Result } from './core/convert';
// built by `zxcmd make build/engine.bin`: the program, without any game data
import engineUrl from '../../build/engine.bin?url';

declare const self: DedicatedWorkerGlobalScope;

// From the CDN, rather than bundled, and the version the tests use
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${dependencies.pyodide}/full/`;

export type ConvertResponse =
	| { type: 'stage'; stage: 'loading' | 'converting' }
	| { type: 'log'; line: string }
	| { type: 'done'; result: Result }
	| { type: 'error'; message: string };

const post = (response: ConvertResponse) => self.postMessage(response);

async function fetchEngine(): Promise<Uint8Array> {
	const response = await fetch(engineUrl);
	if (!response.ok) {
		throw new Error('the Spectrum program could not be fetched');
	}
	return new Uint8Array(await response.arrayBuffer());
}

/** The converter needs Python's standard library alone, so no package. */
async function startPython(): Promise<PyodideAPI> {
	const { loadPyodide } = (await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`)) as {
		loadPyodide: typeof LoadPyodide;
	};
	return loadPyodide({ indexURL: PYODIDE_URL });
}

self.onmessage = async (event: MessageEvent<InFile[]>) => {
	try {
		post({ type: 'stage', stage: 'loading' });
		const [engine, py] = await Promise.all([fetchEngine(), startPython()]);

		post({ type: 'stage', stage: 'converting' });
		const result = convert(py, engine, event.data, (line) => post({ type: 'log', line }));
		post({ type: 'done', result });
	} catch (e) {
		post({ type: 'error', message: (e as Error).message });
	}
};
