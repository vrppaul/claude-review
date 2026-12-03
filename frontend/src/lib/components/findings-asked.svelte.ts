/**
 * The line of a section whose findings the reader asked to see, while their
 * card is open: held by the section, which draws the card apart from its
 * lines, whose room left undrawn off screen would cut it.
 */

/** A line asked about: its number as the file stands, and its tag, which the card stands by. */
export interface LineAsked {
	line: number;
	tag: HTMLElement;
}

export class FindingsAsked {
	#asked = $state<LineAsked | null>(null);

	/** The line asked about, while its card is open. */
	get asked(): LineAsked | null {
		return this.#asked;
	}

	/** Open the card of what the rules found on a line, by its tag. */
	ask(line: number, tag: HTMLElement): void {
		this.#asked = { line, tag };
	}

	close(): void {
		this.#asked = null;
	}
}
