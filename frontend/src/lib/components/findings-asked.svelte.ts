/**
 * The line of a section whose findings the reader asked to see, while their
 * card is open: held by the section, which draws the card apart from its
 * lines, whose room left undrawn off screen would cut it.
 */

/** A line asked about: its number as the file stands, and the tag or words pressed, which the card stands by. */
export interface LineAsked {
	line: number;
	pressed: HTMLElement;
}

export class FindingsAsked {
	#asked = $state<LineAsked | null>(null);

	/** The line asked about, while its card is open. */
	get asked(): LineAsked | null {
		return this.#asked;
	}

	/** Open the card of what the rules found on a line, by what was pressed. */
	ask(line: number, pressed: HTMLElement): void {
		this.#asked = { line, pressed };
	}

	close(): void {
		this.#asked = null;
	}
}
