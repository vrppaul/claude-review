/**
 * Who changed a file's lines last, as its section shows it: read once its
 * lines are built, and the history of the run whose label the reader
 * pressed, in the one pane the section draws by that label. The pane stands
 * apart from the lines, whose undrawn room off screen would cut it.
 */

import type { BlameDrawn, LinesBlame, ReadOf } from '$lib/review/lines-blame.svelte';
import type { DiffFile } from '$lib/types';
import type { BlameStretch } from '$lib/utils/blame-stretches';
import { LineHistoryShown } from './line-history.svelte';

// A blame on its way draws its column with no run in it, so the code beside it stays where it is as the runs come
const NOTHING_READ_YET: BlameDrawn = { runs: new Map(), readAt: 0 };

/** The run whose history the pane shows: its stretch, the label pressed, which the pane stands by, and the history. */
export interface HistoryAsked {
	stretch: BlameStretch;
	label: HTMLElement;
	shown: LineHistoryShown;
}

export class FileBlame {
	readonly #lines: LinesBlame;
	readonly #file: () => DiffFile;
	#asked = $state.raw<HistoryAsked | null>(null);

	/**
	 * @param lines what the review read of who changed its files' lines
	 * @param file the file as the diff on screen has it
	 */
	constructor(lines: LinesBlame, file: () => DiffFile) {
		this.#lines = lines;
		this.#file = file;
	}

	/** Read who changed the file's lines last, unless it is read or on its way: again where its read failed. */
	read(): void {
		this.#lines.readBlameOf(this.#file());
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
		return this.#lines.blameOf(this.#file());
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
	toggleHistory(stretch: BlameStretch, label: HTMLElement): void {
		if (this.isOpen(stretch)) {
			this.closeHistory();
			return;
		}
		this.#lines.readHistoryOf(this.#file(), stretch);
		const shown = new LineHistoryShown(() => this.#lines.historyOf(this.#file(), stretch));
		this.#asked = { stretch, label, shown };
	}

	/** Read again the history whose read failed. */
	readHistoryAgain(): void {
		const asked = this.#asked;
		if (asked !== null) this.#lines.readHistoryOf(this.#file(), asked.stretch);
	}

	closeHistory(): void {
		this.#asked = null;
	}

	/** A label goes as its lines are drawn again or put away: the pane by it goes with it. */
	labelGone(label: HTMLElement): void {
		if (this.#asked?.label === label) this.#asked = null;
	}
}
