/**
 * Who changed each line of a file of the change last, as the review's base
 * holds it, read for the files the reader shows it on, and the history of a
 * run of those lines, read for the pane that steps through it.
 *
 * A file's blame is read once, when it is first shown: the base never moves,
 * so what it says holds for as long as the review. A history is read each
 * time its pane opens, which the server answers from what it kept.
 */

import { SvelteMap } from 'svelte/reactivity';
import { readBlame, readLineHistory } from '$lib/api/review-api';
import type { BlameRun, LineHistoryResponse } from '$lib/types';
import { messageOf } from '$lib/utils/errors';

/** Who changed a file's lines last as far as it is read: each line's run by its number in the base, none yet. */
export interface BlameDrawn {
	runs: ReadonlyMap<number, BlameRun>;
	/** When it was read: what each commit's age is said against, which a blame read an hour ago still says well. */
	readAt: number;
}

/** What reading a file's blame came to: on its way, read, or why it could not be. */
type BlameRead = { kind: 'reading' } | { kind: 'read'; drawn: BlameDrawn } | { kind: 'failed'; why: string };

/** What reading the history of some lines came to: on its way, read, or why it could not be. */
export type HistoryRead =
	| { kind: 'reading' }
	| { kind: 'read'; history: LineHistoryResponse; readAt: number }
	| { kind: 'failed'; why: string };

// A blame on its way draws its column with no run in it, so the code beside it stays where it is as the runs come
const NOTHING_READ_YET: BlameDrawn = { runs: new Map(), readAt: 0 };

/** Each line of a file's blame by its number in the base, to the run it stands in. */
function runsByLine(runs: readonly BlameRun[]): ReadonlyMap<number, BlameRun> {
	return new Map(
		runs.flatMap((run) => Array.from({ length: run.last - run.first + 1 }, (_, offset) => [run.first + offset, run]))
	);
}

export class LinesBlame {
	// What reading each file's blame came to, by the path the diff names it by
	readonly #reads = new SvelteMap<string, BlameRead>();

	/** Who changed a file's lines last, as far as it is read, to draw beside them; null where it could not be read. */
	drawnOf(path: string): BlameDrawn | null {
		const read = this.#reads.get(path);
		if (read === undefined || read.kind === 'reading') return NOTHING_READ_YET;
		return read.kind === 'read' ? read.drawn : null;
	}

	/** Why a file's blame could not be read; null while it is read or on its way. */
	failureOf(path: string): string | null {
		const read = this.#reads.get(path);
		return read?.kind === 'failed' ? read.why : null;
	}

	/** Read a file's blame, once: asked again while it is read or on its way, nothing is asked; after a failure, again. */
	async read(path: string): Promise<void> {
		if (this.#reads.has(path) && this.failureOf(path) === null) return;
		this.#reads.set(path, { kind: 'reading' });
		try {
			const blame = await readBlame(path);
			this.#reads.set(path, { kind: 'read', drawn: { runs: runsByLine(blame.runs), readAt: Date.now() } });
		} catch (error) {
			this.#reads.set(path, { kind: 'failed', why: messageOf(error) });
		}
	}

	/** Read how some lines of a file came to be, numbered as the base holds them, and say what came of it. */
	async history(path: string, first: number, last: number): Promise<HistoryRead> {
		try {
			return { kind: 'read', history: await readLineHistory(path, first, last), readAt: Date.now() };
		} catch (error) {
			return { kind: 'failed', why: messageOf(error) };
		}
	}
}
