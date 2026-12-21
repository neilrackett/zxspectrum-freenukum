// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later

/**
 * Whether the converter could want it: tools/shareware.py's own test. Not
 * the "._" files a Mac leaves beside others, which share their names.
 */
export function isGameFile(path: string): boolean {
	return /(^|\/)(?!\._)[^/]*\.(dn1|shr|zip)$/i.test(path);
}
