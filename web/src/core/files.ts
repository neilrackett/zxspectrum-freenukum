// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later
//
// What was dropped or chosen, as the paths the converter is given.

/**
 * PATHS (as a dropped folder's entries give them, "/data/BACK0.DN1",
 * or a chosen folder's, "data/BACK0.DN1") with the folder they all
 * share at the top taken off. Files dropped on their own keep their names.
 */
export function belowFolder(paths: string[]): string[] {
	const parts = paths.map((p) => p.split('/').filter((s) => s !== ''));
	const top = parts[0]?.[0];
	const shared = parts.length > 0 && parts.every((p) => p.length > 1 && p[0] === top);
	return parts.map((p) => (shared ? p.slice(1) : p).join('/'));
}

/** Files nobody needs, which a Mac or Windows leaves in folders. */
export function isJunk(path: string): boolean {
	const name = path.slice(path.lastIndexOf('/') + 1).toLowerCase();
	return name === '.ds_store' || name === 'thumbs.db' || name === 'desktop.ini' || name.startsWith('._');
}

/** Whether the converter could want it: tools/shareware.py's own test. */
export function isGameFile(path: string): boolean {
	return /\.(dn1|shr|zip)$/i.test(path);
}
