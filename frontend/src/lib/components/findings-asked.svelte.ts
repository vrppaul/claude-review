/**
 * The line of a section whose findings the reader asked to see, while their
 * card is open: held by the section, which draws the card apart from its
 * lines, whose room left undrawn off screen would cut it. The line holds on
 * to what its card opened with, so a finding the reader calls not useful
 * stays in the card, and on the line, until the card closes.
 */

import { HOLDING_NONE } from '$lib/review/findings.svelte';

/** A line asked about: its number as the file stands, its tag, which the card stands by, and what it holds on to. */
export interface LineAsked {
	line: number;
	tag: HTMLElement;
	holding: readonly string[];
}

/** What a section tells of its lines: whether the rules found anything left on one, and its number, drawn. */
export interface AskedLines {
	foundOn: (line: number) => boolean;
	numberOf: (line: number) => HTMLElement | null;
}

export class FindingsAsked {
	#asked = $state<LineAsked | null>(null);
	readonly #lines: AskedLines;

	constructor(lines: AskedLines) {
		this.#lines = lines;
	}

	/** The line asked about, while its card is open. */
	get asked(): LineAsked | null {
		return this.#asked;
	}

	/** What the line asked about holds on to by fingerprint: what its card opened with; nothing while none is open. */
	get holding(): readonly string[] {
		return this.#asked?.holding ?? HOLDING_NONE;
	}

	/** Open the card of what the rules found on a line, by its tag, with the findings it shows now. */
	ask(line: number, tag: HTMLElement, holding: readonly string[]): void {
		this.#asked = { line, tag, holding };
	}

	/**
	 * Close the card, however it is closed. It gives the keyboard back to the line's tag, unless the reader called all
	 * it held not useful, so the tag goes with it: then the line's number takes the keyboard first, and the card,
	 * finding it there, leaves it.
	 */
	close(): void {
		const asked = this.#asked;
		if (asked !== null && !this.#lines.foundOn(asked.line)) this.#lines.numberOf(asked.line)?.focus();
		this.#asked = null;
	}
}
