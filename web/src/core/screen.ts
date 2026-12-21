// Copyright (C) 2026 Neil Rackett
// SPDX-License-Identifier: GPL-3.0-or-later

/** A 6912 byte Spectrum screen as 256x192 RGBA pixels. */
export function screenPixels(screen: Uint8Array): Uint8ClampedArray<ArrayBuffer> {
	const out = new Uint8ClampedArray(256 * 192 * 4);
	for (let y = 0; y < 192; y++) {
		const row = ((y & 0xc0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2);
		for (let x = 0; x < 256; x++) {
			const attr = screen[6144 + (y >> 3) * 32 + (x >> 3)];
			const ink = (screen[row + (x >> 3)] >> (7 - (x & 7))) & 1;
			const colour = ink ? attr & 7 : (attr >> 3) & 7;
			const level = attr & 0x40 ? 255 : 205;
			const at = (y * 256 + x) * 4;
			out[at] = colour & 2 ? level : 0;
			out[at + 1] = colour & 4 ? level : 0;
			out[at + 2] = colour & 1 ? level : 0;
			out[at + 3] = 255;
		}
	}
	return out;
}
