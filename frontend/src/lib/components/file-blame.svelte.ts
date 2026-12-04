/**
 * Who changed a file's lines last, as its section shows it: read once its
 * lines are built, and the history of the run whose label the reader
 * pressed, in the one pane the section draws by that label. The pane stands
 * apart from the lines, whose undrawn room off screen would cut it.
 *
 * Its labels and the toggle on its bar announce themselves as they are
 * drawn: a pane goes with the label it stands by, and the keyboard goes to
 * the first label, or the toggle, once a failed read is read again.
 */

import { SvelteSet } from 'svelte/reactivity';
import { focusWhatRemains } from '$lib/dom/keyboard';
import type { BlameDrawn, LinesBlame } from '$lib/review/lines-blame.svelte';
import type { Spot } from '$lib/ui/pane';
import type { ReadOf } from '$lib/utils/read-of';
import type { BlameStretch } from '$lib/utils/blame-stretches';
import { LineHistoryShown } from './line-history.svelte';

// A blame on its way draws its column with no run in it, so the code beside it stays where it is as the runs come
const NOTHING_READ_YET: BlameDrawn = { runs: new Map(), readAt: 0 };

/**
 * The run whose history the pane shows: its stretch, the label pressed, the spot of it pressed, which the pane stands
 * by, and the history.
 */
export interface HistoryAsked {
	stretch: BlameStretch;
	label: HTMLElement;
	pressedAt: Spot;
	shown: LineHistoryShown;
}

/** Whether one element stands before another in the page. */
function standsBefore(element: HTMLElement, other: HTMLElement): boolean {
	return (element.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
}

export class FileBlame {
	readonly #lines: LinesBlame;
	readonly #path: () => string;
	#asked = $state.raw<HistoryAsked | null>(null);
	// The labels drawn, and the toggle on the bar while it is: what takes the keyboard once a failed read is read again
	readonly #labels = new SvelteSet<HTMLElement>();
	#toggle: HTMLElement | null = null;

	/**
	 * @param lines what the review read of who changed its files' lines
	 * @param path the file's path as the diff on screen names it
	 */
	constructor(lines: LinesBlame, path: () => string) {
		this.#lines = lines;
		this.#path = path;
	}

	/** Read who changed the file's lines last, unless it is read or on its way: again where its read failed. */
	async read(): Promise<void> {
		await this.#lines.readBlameOf(this.#path());
	}

	/**
	 * Read it again after a read that failed, at its Try again, which goes as it is pressed: the keyboard goes to the
	 * first label once they are drawn, or to the toggle on the bar where the read failed again.
	 */
	async readAgain(): Promise<void> {
		await this.read();
		focusWhatRemains(() => this.#firstLabel() ?? this.#toggle);
	}

	/** Who changed its lines last, as far as it is read, to draw beside them; none where its read failed. */
	get drawn(): BlameDrawn | null {
		const read = this.outcome;
		switch (read.kind) {
			case 'read':
				return read.value;
			case 'reading':
				return NOTHING_READ_YET;
			case 'failed':
				return null;
		}
	}

	/** What reading it came to: on its way, read, or why it could not be. */
	get outcome(): ReadOf<BlameDrawn> {
		return this.#lines.blameOf(this.#path());
	}

	/** The run whose history the pane shows; none while it is closed. */
	get asked(): HistoryAsked | null {
		return this.#asked;
	}

	/** Whether the pane shows the history of this stretch. */
	isOpen(stretch: BlameStretch): boolean {
		return this.#asked?.stretch.first === stretch.first && this.#asked.stretch.last === stretch.last;
	}

	/** Open the history of a stretch by its label, read unless it is read; a press while it is open closes it. */
	toggleHistory(stretch: BlameStretch, label: HTMLElement, pressedAt: Spot): void {
		if (this.isOpen(stretch)) {
			this.closeHistory();
			return;
		}
		this.#lines.readHistoryOf(this.#path(), stretch);
		const shown = new LineHistoryShown(() => this.#lines.historyOf(this.#path(), stretch));
		this.#asked = { stretch, label, pressedAt, shown };
	}

	/** Read again the history whose read failed. */
	readHistoryAgain(): void {
		const asked = this.#asked;
		if (asked !== null) this.#lines.readHistoryOf(this.#path(), asked.stretch);
	}

	closeHistory(): void {
		this.#asked = null;
	}

	/** A label is drawn: what it returns lets it go, as its lines are drawn again or put away. */
	labelDrawn(label: HTMLElement): () => void {
		this.#labels.add(label);
		return () => this.#labelGone(label);
	}

	/** The toggle on the bar is drawn: what it returns lets it go, as the bar no longer offers it. */
	toggleDrawn(toggle: HTMLElement): () => void {
		this.#toggle = toggle;
		return () => this.#toggleGone(toggle);
	}

	/** A label goes, and the pane by it with it. */
	#labelGone(label: HTMLElement): void {
		this.#labels.delete(label);
		if (this.#asked?.label === label) this.#asked = null;
	}

	#toggleGone(toggle: HTMLElement): void {
		if (this.#toggle === toggle) this.#toggle = null;
	}

	/** The first label in the page; none while none is drawn. */
	#firstLabel(): HTMLElement | null {
		return [...this.#labels].reduce<HTMLElement | null>(
			(first, label) => (first === null || standsBefore(label, first) ? label : first),
			null
		);
	}
}
