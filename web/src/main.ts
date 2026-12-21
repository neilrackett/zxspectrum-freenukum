// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later

import './main.css';
import { NAME, type Result } from './core/convert';
import { belowFolder, isGameFile, isJunk } from './core/files';
import { screenPixels } from './core/screen';
import type { ConvertRequest, ConvertResponse } from './worker';

type StepState = 'waiting' | 'working' | 'done' | 'failed';
type StepId = 'files' | 'loading' | 'converting';

const STEPS: { id: StepId; label: string }[] = [
	{ id: 'files', label: 'Your files' },
	{ id: 'loading', label: 'Python and the Spectrum program, in this browser' },
	{ id: 'converting', label: 'Converting them for the Spectrum' },
];

interface Given {
	path: string;
	data: ArrayBuffer;
}

let given: Given[] | null = null;
let state: Record<StepId, StepState> = blank();
let detail: Partial<Record<StepId, string>> = {};
let result: Result | null = null;
let worker: Worker | null = null;
let started = 0;
let ticker = 0;

const el = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;
const dropZone = el<HTMLElement>('drop');
const picker = el<HTMLInputElement>('picker');
const folderPicker = el<HTMLInputElement>('folder-picker');
const stepList = el<HTMLUListElement>('steps');
const messages = el<HTMLElement>('messages');
const canvas = el<HTMLCanvasElement>('screen');
const tapButton = el<HTMLButtonElement>('tap');
const z80Button = el<HTMLButtonElement>('z80');
const convertButton = el<HTMLButtonElement>('convert');
const resetButton = el<HTMLButtonElement>('reset');
const themeButton = el<HTMLButtonElement>('theme');

function blank(): Record<StepId, StepState> {
	return { files: 'waiting', loading: 'waiting', converting: 'waiting' };
}

// --- colour theme ----------------------------------------------------

type Theme = 'system' | 'light' | 'dark';

const THEME_KEY = 'freenukum-zx-theme';
const THEME_CYCLE: Theme[] = ['system', 'light', 'dark'];

/**
 * The page follows the machine unless a reader says otherwise, and the
 * choice is remembered in this browser only. Every localStorage call is
 * wrapped: with site data blocked the accessor throws, and a colour
 * preference is not worth a page that will not start.
 */
function storedTheme(): Theme {
	try {
		const value = localStorage.getItem(THEME_KEY);
		return value === 'light' || value === 'dark' ? value : 'system';
	} catch {
		return 'system';
	}
}

let theme: Theme = storedTheme();

function applyTheme(next: Theme): void {
	theme = next;
	if (next === 'system') {
		delete document.documentElement.dataset.theme;
	} else {
		document.documentElement.dataset.theme = next;
	}
	themeButton.textContent = next;
	themeButton.setAttribute('aria-label', `Colour theme: ${next}. Press to change it.`);
	try {
		if (next === 'system') {
			localStorage.removeItem(THEME_KEY);
		} else {
			localStorage.setItem(THEME_KEY, next);
		}
	} catch {
		// Nothing to do: the page still looks right for this visit.
	}
}

// --- the files -------------------------------------------------------

/** A file, and its path as the drop or the picker gave it. */
interface Picked {
	path: string;
	file: File;
}

/**
 * Every file under ENTRIES, a dropped folder's too. The entries are taken
 * from the drop event at once, as its items go when it returns.
 */
async function walkEntries(entries: FileSystemEntry[]): Promise<Picked[]> {
	const out: Picked[] = [];
	const walk = async (entry: FileSystemEntry): Promise<void> => {
		if (entry.isFile) {
			const file = await new Promise<File>((resolve, reject) =>
				(entry as FileSystemFileEntry).file(resolve, reject),
			);
			out.push({ path: entry.fullPath, file });
		} else if (entry.isDirectory) {
			const reader = (entry as FileSystemDirectoryEntry).createReader();
			// a folder's entries come a batch at a time, until a batch is empty
			for (;;) {
				const batch = await new Promise<FileSystemEntry[]>((resolve, reject) =>
					reader.readEntries(resolve, reject),
				);
				if (batch.length === 0) {
					break;
				}
				for (const e of batch) {
					await walk(e);
				}
			}
		}
	};
	for (const entry of entries) {
		await walk(entry);
	}
	return out;
}

async function accept(picked: Picked[]): Promise<void> {
	if (picked.length === 0 || worker) {
		return;
	}
	reset();
	state.files = 'working';
	render();
	const paths = belowFolder(picked.map((p) => p.path));
	const chosen = picked
		.map((p, i) => ({ path: paths[i], file: p.file }))
		.filter((p) => !isJunk(p.path) && isGameFile(p.path));
	if (chosen.length === 0) {
		state.files = 'failed';
		detail.files = "none of these are the game's: 1duke.zip, DN1SW20.SHR or .DN1 files";
		render();
		return;
	}
	try {
		given = await Promise.all(chosen.map(async (p) => ({ path: p.path, data: await p.file.arrayBuffer() })));
	} catch (e) {
		state.files = 'failed';
		detail.files = escapeHtml(`could not be read: ${(e as Error).message}`);
		render();
		return;
	}
	const kb = Math.round(given.reduce((n, g) => n + g.data.byteLength, 0) / 1024);
	state.files = 'done';
	detail.files = `${given.length === 1 ? escapeHtml(given[0].path) : `${given.length} files`} &middot; ${kb}KB`;
	convert();
}

// --- converting ------------------------------------------------------

function convert(): void {
	if (!given || worker) {
		return;
	}
	result = null;
	state.loading = state.converting = 'waiting';
	detail.loading = detail.converting = '';
	// the worker takes its own copies, so that Try again has them still
	const request: ConvertRequest = { files: given.map((g) => ({ path: g.path, bytes: g.data.slice(0) })) };
	worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' });
	let current: 'loading' | 'converting' = 'loading';
	worker.onmessage = (event: MessageEvent<ConvertResponse>) => {
		const response = event.data;
		if (response.type === 'stage') {
			if (current !== response.stage) {
				state[current] = 'done';
			}
			current = response.stage;
			state[current] = 'working';
		} else if (response.type === 'log') {
			detail[current] = escapeHtml(response.line.trim());
		} else if (response.type === 'done') {
			state[current] = 'done';
			result = response.result;
			detail[current] = `${result.levels} levels`;
			finish();
		} else {
			state[current] = 'failed';
			detail[current] = escapeHtml(response.message);
			finish();
		}
		render();
	};
	worker.onerror = (event) => {
		state[current] = 'failed';
		detail[current] = escapeHtml(event.message || 'the converter stopped');
		finish();
		render();
	};
	started = Date.now();
	ticker = window.setInterval(render, 1000);
	worker.postMessage(
		request,
		request.files.map((f) => f.bytes),
	);
	render();
}

function finish(): void {
	worker?.terminate();
	worker = null;
	window.clearInterval(ticker);
	if (result?.screen) {
		canvas.getContext('2d')?.putImageData(new ImageData(screenPixels(result.screen), 256, 192), 0, 0);
	}
}

function download(name: string, bytes: Uint8Array): void {
	const url = URL.createObjectURL(new Blob([bytes as BlobPart], { type: 'application/octet-stream' }));
	const a = document.createElement('a');
	a.href = url;
	a.download = name;
	a.click();
	URL.revokeObjectURL(url);
}

function reset(): void {
	given = null;
	state = blank();
	detail = {};
	result = null;
	picker.value = '';
	folderPicker.value = '';
	render();
}

// --- rendering -------------------------------------------------------

const LABEL: Record<StepState, string> = { waiting: 'Waiting', working: 'Working', done: 'Done', failed: 'Failed' };
const CLASS: Record<StepState, string> = { waiting: '', working: 'busy', done: 'ok', failed: 'bad' };

function escapeHtml(s: string): string {
	return s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string);
}

function render(): void {
	stepList.innerHTML = STEPS.map(({ id, label }, i) => {
		// a step at work shows the time since the conversion began
		let shown = LABEL[state[id]];
		if (state[id] === 'working' && id !== 'files') {
			const s = Math.floor((Date.now() - started) / 1000);
			shown = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
		}
		const more = detail[id];
		return `<li class="slot ${CLASS[state[id]]}">
			<span class="no">${i + 1}</span>
			<span class="name">${label}${more ? `<span class="detail">${more}</span>` : ''}</span>
			<span class="state">${shown}</span>
		</li>`;
	}).join('');

	const busy = worker !== null;
	canvas.hidden = !result?.screen;
	tapButton.hidden = z80Button.hidden = !result;
	// after Python stopped loading, most likely for the network; files that
	// are not the game stay so
	convertButton.hidden = !given || busy || state.loading !== 'failed';
	resetButton.hidden = busy || state.files === 'waiting';
	dropZone.classList.toggle('disabled', busy);

	if (result) {
		messages.innerHTML =
			'<p><strong>Ready to play.</strong></p>' +
			`<p>Open <code>${NAME}.z80</code> in an emulator set to a Spectrum 128K, or load ` +
			`<code>${NAME}.tap</code> with the 128's Tape Loader.</p>`;
	} else if (state.loading === 'failed') {
		messages.innerHTML =
			'<p class="bad">The conversion stopped. Trying again may help if the network dropped while ' +
			'Python was loading.</p>';
	} else {
		messages.innerHTML = '';
	}
}

// --- wiring ----------------------------------------------------------

dropZone.addEventListener('click', () => picker.click());
dropZone.addEventListener('keydown', (e) => {
	if (e.key === 'Enter' || e.key === ' ') {
		e.preventDefault();
		picker.click();
	}
});
picker.addEventListener('change', () =>
	void accept(Array.from(picker.files ?? [], (file) => ({ path: file.name, file }))),
);
folderPicker.addEventListener('change', () =>
	void accept(Array.from(folderPicker.files ?? [], (file) => ({ path: file.webkitRelativePath || file.name, file }))),
);

for (const type of ['dragenter', 'dragover'] as const) {
	dropZone.addEventListener(type, (e) => {
		e.preventDefault();
		dropZone.classList.add('over');
	});
}
for (const type of ['dragleave', 'drop'] as const) {
	dropZone.addEventListener(type, () => dropZone.classList.remove('over'));
}
dropZone.addEventListener('drop', (e) => {
	e.preventDefault();
	const transfer = e.dataTransfer;
	if (!transfer || worker) {
		return;
	}
	const entries = Array.from(transfer.items, (item) => item.webkitGetAsEntry?.() ?? null).filter(
		(entry): entry is FileSystemEntry => entry !== null,
	);
	if (entries.length > 0) {
		void walkEntries(entries).then(accept);
	} else {
		void accept(Array.from(transfer.files, (file) => ({ path: file.name, file })));
	}
});
// Anywhere on the page, so a near miss still works.
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => e.preventDefault());

el<HTMLButtonElement>('choose').addEventListener('click', (e) => {
	e.stopPropagation();
	picker.click();
});
el<HTMLButtonElement>('choose-folder').addEventListener('click', (e) => {
	e.stopPropagation();
	folderPicker.click();
});
convertButton.addEventListener('click', convert);
tapButton.addEventListener('click', () => result && download(`${NAME}.tap`, result.tap));
z80Button.addEventListener('click', () => result && download(`${NAME}.z80`, result.z80));
resetButton.addEventListener('click', reset);
themeButton.addEventListener('click', () => {
	applyTheme(THEME_CYCLE[(THEME_CYCLE.indexOf(theme) + 1) % THEME_CYCLE.length]);
});

applyTheme(theme);
render();
