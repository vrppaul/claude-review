/**
 * The history of a run of lines as its pane shows it: one change at a time
 * from the newest, its message folded to its first lines so what the change
 * did to the lines stays in sight. What reading it came to is the review's
 * (LinesBlame); the pane keeps only where in it the reader stands.
 */

import type { HistoryRead } from '$lib/review/lines-blame.svelte';
import type { ReadOf } from '$lib/utils/read-of';
import type { LinesChange } from '$lib/types';

// The change a history starts at: the newest, the one the run comes from
const NEWEST = 0;

export class LineHistoryShown {
	readonly #reading: () => ReadOf<HistoryRead>;
	// How many changes back from the newest the pane stands at: the step is the meaning, so it is counted
	#back = $state(NEWEST);
	#wholeMessage = $state(false);

	/** @param reading what reading the history came to, as it stands now */
	constructor(reading: () => ReadOf<HistoryRead>) {
		this.#reading = reading;
	}

	/** What reading the history came to. */
	get reading(): ReadOf<HistoryRead> {
		return this.#reading();
	}

	/** The changes read, newest first; none while they are not. */
	get #changes(): readonly LinesChange[] {
		const read = this.#reading();
		return read.kind === 'read' ? read.value.changes : [];
	}

	/** The change the pane shows; none while the history is not read, or no commit changed the lines. */
	get change(): LinesChange | null {
		return this.#changes[this.#back] ?? null;
	}

	/** Which change it is, counted from the oldest read, the newest being the last. */
	get position(): number {
		return this.#changes.length - this.#back;
	}

	get count(): number {
		return this.#changes.length;
	}

	get atOldest(): boolean {
		return this.#back >= this.#changes.length - 1;
	}

	get atNewest(): boolean {
		return this.#back === NEWEST;
	}

	/** Whether the message is read whole, rather than folded to its first lines. */
	get wholeMessage(): boolean {
		return this.#wholeMessage;
	}

	/** Step to the change before, its message folded as every change's is at first: its way is off at the oldest. */
	older(): void {
		this.#back += 1;
		this.#wholeMessage = false;
	}

	/** Step to the change after, its message folded: its way is off at the newest. */
	newer(): void {
		this.#back -= 1;
		this.#wholeMessage = false;
	}

	toggleMessage(): void {
		this.#wholeMessage = !this.#wholeMessage;
	}
}
