/**
 * Each side of the files the review draws, highlighted whole from the file's first line, so a hunk that starts
 * inside a docstring, a block comment or a template literal is coloured as the file is.
 *
 * A side is read as the first section drawing its file comes near the screen, by the id of what the file holds
 * there: an id names the same lines in every diff, base and round, so a file drawn again — read whole, as a story's
 * piece of it — reads nothing again. The sides kept are those the diff on screen names, and live as long as it does:
 * a diff put in its place drops every side none of its files holds, and a section still drawing one reads it again.
 */

import { SvelteMap } from 'svelte/reactivity';
import { readBlobLines } from '$lib/api/review-api';
import type { FileToDraw, LineSide } from '$lib/types';
import { type HighlightedSide, highlightSide, type WholeSides } from '$lib/utils/highlight';
import { placeOf } from '$lib/utils/line-places';

/** What reading a side came to: on its way, highlighted whole, or not to be, its hunks highlighted each on its own. */
type SideRead = { kind: 'reading' } | { kind: 'whole'; side: HighlightedSide } | { kind: 'hunk-by-hunk' };

/** A side kept: the id of its content, and what reading it came to. */
interface HeldSide {
	blob: string;
	read: SideRead;
}

// A side not highlighted whole: one the server would not read whole — too long to highlight at once, not text, gone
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
 * none of them is on — the old side of a file only added to — is never read nor asked for.
 */
function sidesDrawn(file: FileToDraw): Set<LineSide> {
	return new Set<LineSide>(['new', ...file.hunks.flatMap((hunk) => hunk.lines.map((line) => placeOf(line).side))]);
}

/** The id of every side these files hold. */
function blobsHeld(files: readonly FileToDraw[]): ReadonlySet<string | null> {
	return new Set(files.flatMap((file) => [file.old_blob, file.new_blob]));
}

/** Read a side and highlight it whole, and say what that came to. */
async function sideRead(blob: string, language: string): Promise<SideRead> {
	try {
		const { lines } = await readBlobLines(blob);
		return { kind: 'whole', side: highlightSide(lines, language) };
	} catch {
		// Nothing is said of it: the hunks are drawn either way, only coloured as they are on their own
		return HUNK_BY_HUNK;
	}
}

export class HighlightedSides {
	// Each side kept, by its content and the language it is highlighted as
	readonly #sides = new SvelteMap<string, HeldSide>();

	/** Each side a file's lines are drawn on, highlighted whole as a language, where it is by now. */
	of(file: FileToDraw, language: string | null): WholeSides {
		const drawn = sidesDrawn(file);
		return { old: this.#whole(file, 'old', drawn, language), new: this.#whole(file, 'new', drawn, language) };
	}

	/**
	 * Read and highlight each side a file's lines are drawn on, unless it is kept: read, or on its way. Whoever
	 * calls it in an effect calls it again once a side it found kept is dropped.
	 */
	read(file: FileToDraw, language: string | null): void {
		if (language === null) return;
		for (const side of sidesDrawn(file)) {
			const blob = blobOn(file, side);
			if (blob !== null && !this.#sides.has(sideKey(blob, language))) void this.#read(blob, language);
		}
	}

	/** Keep only the sides these files hold, those of the diff put on screen: every other is dropped. */
	keepOnly(files: readonly FileToDraw[]): void {
		const held = blobsHeld(files);
		for (const [key, side] of this.#sides) {
			if (!held.has(side.blob)) this.#sides.delete(key);
		}
	}

	/** One side of a file highlighted whole, if its lines are drawn on it and it is by now. */
	#whole(file: FileToDraw, side: LineSide, drawn: Set<LineSide>, language: string | null): HighlightedSide | null {
		const blob = blobOn(file, side);
		if (!drawn.has(side) || blob === null || language === null) return null;
		const held = this.#sides.get(sideKey(blob, language));
		return held?.read.kind === 'whole' ? held.read.side : null;
	}

	/** Read a side, holding that it is on its way until its read comes: unless it was dropped meanwhile. */
	async #read(blob: string, language: string): Promise<void> {
		const key = sideKey(blob, language);
		const reading: HeldSide = { blob, read: { kind: 'reading' } };
		this.#sides.set(key, reading);
		const read = await sideRead(blob, language);
		if (this.#sides.get(key) === reading) this.#sides.set(key, { blob, read });
	}
}
