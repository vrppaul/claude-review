/**
 * Each side of the files the review draws, highlighted whole from the file's first line, so a hunk that starts
 * inside a docstring, a block comment or a template literal is coloured as the file is.
 *
 * A side is read as the first section drawing its file comes near the screen, by the id of what the file holds
 * there, and kept for as long as the page: an id names the same lines in every diff, base and round, so nothing kept
 * goes stale, and a file drawn again — against another base, as a story's piece of it — reads nothing again.
 */

import { SvelteMap } from 'svelte/reactivity';
import { readBlobLines } from '$lib/api/review-api';
import type { FileToDraw, LineSide } from '$lib/types';
import { type HighlightedSide, highlightSide, type WholeSides } from '$lib/utils/highlight';
import { placeOf } from '$lib/utils/line-places';

// The longest side highlighted whole. Highlighting takes some 13 ms for every thousand lines of Python, so a section
// coming near pauses the page no longer than 130 ms; a longer side, as one that cannot be read, is highlighted hunk
// by hunk
const LONGEST_SIDE_HIGHLIGHTED_WHOLE = 10_000;

/** What reading a side came to: on its way, highlighted whole, or not to be, its hunks highlighted each on its own. */
type SideRead = { kind: 'reading' } | { kind: 'whole'; side: HighlightedSide } | { kind: 'hunk-by-hunk' };

// A read on its way
const READING: SideRead = { kind: 'reading' };
// A side not highlighted whole: too long, or one the server could not read — not text, too large, gone
const HUNK_BY_HUNK: SideRead = { kind: 'hunk-by-hunk' };

/** What a side highlighted as a language is known by: the id of its content, and the language. */
function sideKey(blob: string, language: string): string {
	return JSON.stringify([blob, language]);
}

/** The id of what a file holds on one side: none on a side it is not on, or in a review of no repository. */
function blobOn(file: FileToDraw, side: LineSide): string | null {
	return side === 'old' ? file.old_blob : file.new_blob;
}

/**
 * The sides a file's lines are drawn on, and its new side, where lines read in around its hunks are drawn: a side
 * none of them is on — the old side of a file only added to — is never read.
 */
function sidesDrawn(file: FileToDraw): Set<LineSide> {
	return new Set<LineSide>(['new', ...file.hunks.flatMap((hunk) => hunk.lines.map((line) => placeOf(line).side))]);
}

/** Read a side and highlight it whole, and say what that came to. */
async function sideRead(blob: string, language: string): Promise<SideRead> {
	try {
		const { lines } = await readBlobLines(blob);
		return lines.length > LONGEST_SIDE_HIGHLIGHTED_WHOLE
			? HUNK_BY_HUNK
			: { kind: 'whole', side: highlightSide(lines, language) };
	} catch {
		// Nothing is said of it: the hunks are drawn either way, only coloured as they are on their own
		return HUNK_BY_HUNK;
	}
}

export class HighlightedSides {
	// What reading each side came to, by its content and the language it is highlighted as
	readonly #sides = new SvelteMap<string, SideRead>();

	/** Each side of a file highlighted whole as a language, where it is by now. */
	of(file: FileToDraw, language: string | null): WholeSides {
		return { old: this.#whole(file.old_blob, language), new: this.#whole(file.new_blob, language) };
	}

	/** Read and highlight each side a file's lines are drawn on, unless it is read or on its way. */
	read(file: FileToDraw, language: string | null): void {
		if (language === null) return;
		for (const side of sidesDrawn(file)) {
			const blob = blobOn(file, side);
			if (blob !== null && !this.#sides.has(sideKey(blob, language))) void this.#read(blob, language);
		}
	}

	/** A side highlighted whole, if it is by now. */
	#whole(blob: string | null, language: string | null): HighlightedSide | null {
		if (blob === null || language === null) return null;
		const read = this.#sides.get(sideKey(blob, language));
		return read?.kind === 'whole' ? read.side : null;
	}

	/** Read a side, holding that it is on its way until its read comes. */
	async #read(blob: string, language: string): Promise<void> {
		const key = sideKey(blob, language);
		this.#sides.set(key, READING);
		this.#sides.set(key, await sideRead(blob, language));
	}
}
